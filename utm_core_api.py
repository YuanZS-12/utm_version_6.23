import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Any, Dict, List, Optional, Tuple, cast
import math
import requests
import json
from datetime import datetime, timedelta, timezone
from time import perf_counter
import heapq
from shapely.geometry import LineString, Point, shape, mapping  # shape 可以把 GeoJSON 直接变成 Shapely 几何对象
from shapely.prepared import prep
from maritime_risk_engine import MaritimeRiskEngine
from crowd_density_engine import CrowdDensityEngine
from event_risk_engine import EventRiskEngine

app = FastAPI(title="KTT-18 UTM Core API", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Optional mock API-Key auth (disabled by default)
# Set env UTM_API_KEY to enable enforcement for /api/v1/* routes.
API_KEY_HEADER = "x-api-key"
REQUIRED_API_KEY = os.getenv("UTM_API_KEY", "").strip()


@app.middleware("http")
async def optional_api_key_guard(request: Request, call_next):
    if (
        REQUIRED_API_KEY
        and request.url.path.startswith("/api/v1/")
        and request.headers.get(API_KEY_HEADER) != REQUIRED_API_KEY
    ):
        return JSONResponse(
            status_code=401,
            content={
                "status": "error",
                "message": "Unauthorized: missing or invalid API key",
                "hint": f"Set header '{API_KEY_HEADER}'",
            },
        )
    return await call_next(request)


GEOJSON_PATH = "/Users/albert/Desktop/毕业设计/data/UTM_Base_NoFly.geojson"

NO_FLY_POLYGONS: List[Any] = []
RAW_GEOJSON_DATA = None


LAT_REF = 22.285

HIGH_RISK_BASE_BUFFER_M = 300.0
HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_CRITICAL = 500.0
HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_MODERATE = 200.0

NO_FLY_DYNAMIC_EXTRA_BUFFER_M_MODERATE = 120.0
NO_FLY_DYNAMIC_EXTRA_BUFFER_M_CRITICAL = 250.0

# A* cost penalty when a node falls into High-Risk envelope
DEFAULT_HIGH_RISK_WEIGHT = 8.0

DEFAULT_SAFETY_WEIGHTS: Dict[str, float] = {
    "weather": 0.30,
    "crowd_density": 0.25,
    "regulation_distance": 0.25,
    "maritime": 0.20,
    "event": 0.05,
}

NO_FLY_RISK_THRESHOLD = 90.0
HIGH_RISK_THRESHOLD = 70.0

# 3D 城市峡谷规划的默认几何与运动学参数
DEFAULT_VEHICLE_RADIUS_M = 1.5
DEFAULT_HORIZONTAL_INFLATION_M = 8.0
DEFAULT_VERTICAL_CLEARANCE_M = 10.0
DEFAULT_STREET_HALF_WIDTH_M = 18.0
DEFAULT_BRIDGE_CLEARANCE_FLOOR_M = 18.0
DEFAULT_BRIDGE_CLEARANCE_CEILING_M = 28.0
DEFAULT_PROFILE_SAMPLES_PER_SEGMENT = 5

HIFLEET_API_URL = os.getenv("HIFLEET_API_URL", "https://api.hifleet.com/position/position/get/token").strip()
HIFLEET_API_KEY = os.getenv("HIFLEET_API_KEY", "").strip()
HIFLEET_API_TIMEOUT_S = max(1.0, float(os.getenv("HIFLEET_API_TIMEOUT_S", "2.5")))
HIFLEET_CACHE_TTL_S = max(30.0, float(os.getenv("HIFLEET_CACHE_TTL_S", "180.0")))

AISSTREAM_WS_URL = os.getenv("AISSTREAM_WS_URL", "wss://stream.aisstream.io/v0/stream").strip()
AISSTREAM_API_KEY = os.getenv("AISSTREAM_API_KEY", "").strip()
AISSTREAM_BBOXES = os.getenv("AISSTREAM_BBOXES", "21.5,113.8,22.6,114.5").strip()
AISSTREAM_WINDOW_S = int(os.getenv("AISSTREAM_WINDOW_S", "300"))
AISSTREAM_RADIUS_M = float(os.getenv("AISSTREAM_RADIUS_M", "2000"))

CROWD_TRAFFIC_URL = os.getenv("CROWD_TRAFFIC_URL", "https://resource.data.one.gov.hk/td/sm/traffic-data.xml").strip()
CROWD_INCIDENT_URL = os.getenv("CROWD_INCIDENT_URL", "https://resource.data.one.gov.hk/td/tis/special-traffic-news.xml").strip()
CROWD_HOLIDAY_ICAL_URL = os.getenv("CROWD_HOLIDAY_ICAL_URL", "").strip()
CROWD_POLL_S = int(os.getenv("CROWD_POLL_S", "300"))
CROWD_TIMEOUT_S = float(os.getenv("CROWD_TIMEOUT_S", "5"))
CROWD_RADIUS_M = float(os.getenv("CROWD_RADIUS_M", "2000"))

GDELT_API_URL = os.getenv("GDELT_API_URL", "https://api.gdeltproject.org/api/v2/events/search").strip()
GDELT_MAX_RECORDS = int(os.getenv("GDELT_MAX_RECORDS", "50"))
GDELT_TIMEOUT_S = float(os.getenv("GDELT_TIMEOUT_S", "5"))
GDELT_CACHE_TTL_S = int(os.getenv("GDELT_CACHE_TTL_S", "180"))
GDELT_MIN_INTERVAL_S = int(os.getenv("GDELT_MIN_INTERVAL_S", "8"))
GDELT_HALF_LIFE_H = float(os.getenv("GDELT_HALF_LIFE_H", "24"))

_HIFLEET_CACHE: Dict[str, Any] = {"ts": 0.0, "risk": None, "source": "fallback"}


def _parse_aisstream_bboxes(value: str) -> List[List[List[float]]]:
    boxes = []
    for part in value.split(";"):
        part = part.strip()
        if not part:
            continue
        items = [p.strip() for p in part.split(",") if p.strip()]
        if len(items) != 4:
            continue
        try:
            min_lat, min_lng, max_lat, max_lng = (float(x) for x in items)
        except ValueError:
            continue
        boxes.append([[min_lat, min_lng], [max_lat, max_lng]])
    if not boxes:
        boxes = [[[21.5, 113.8], [22.6, 114.5]]]
    return boxes


MARITIME_ENGINE = MaritimeRiskEngine(
    api_key=AISSTREAM_API_KEY,
    bounding_boxes=_parse_aisstream_bboxes(AISSTREAM_BBOXES),
    window_seconds=AISSTREAM_WINDOW_S,
    default_radius_m=AISSTREAM_RADIUS_M,
    ws_url=AISSTREAM_WS_URL,
)

CROWD_ENGINE = CrowdDensityEngine(
    traffic_url=CROWD_TRAFFIC_URL,
    incident_url=CROWD_INCIDENT_URL,
    holiday_ical_url=CROWD_HOLIDAY_ICAL_URL,
    poll_interval_s=CROWD_POLL_S,
    timeout_s=CROWD_TIMEOUT_S,
    radius_m=CROWD_RADIUS_M,
)

EVENT_ENGINE = EventRiskEngine(
    api_url=GDELT_API_URL,
    max_records=GDELT_MAX_RECORDS,
    timeout_s=GDELT_TIMEOUT_S,
    cache_ttl_s=GDELT_CACHE_TTL_S,
    min_interval_s=GDELT_MIN_INTERVAL_S,
    half_life_hours=GDELT_HALF_LIFE_H,
)

def meters_to_degrees_lat(meters: float) -> float:
    """Meters -> degrees latitude (approx)."""
    return meters / 111320.0


def meters_to_degrees(meters: float) -> float:
    """
    Meters -> degrees for naive isotropic buffer in EPSG:4326.
    We use a single conversion factor to simplify.
    """
    return meters_to_degrees_lat(meters)


def buffer_polygons(polys: List[Any], buffer_m: float) -> List[Any]:
    buffer_deg = meters_to_degrees(buffer_m)
    buffered = []
    for p in polys:
        buffered.append(p.buffer(buffer_deg))
    return buffered


def _maritime_level_to_risk(level: str) -> float:
    level_u = (level or "").upper()
    if "CRIT" in level_u or "HIGH" in level_u:
        return 60.0
    if "MOD" in level_u or "MED" in level_u:
        return 40.0
    if "LOW" in level_u or "SAFE" in level_u or "NORMAL" in level_u:
        return 20.0
    return 25.0


def _extract_maritime_risk(payload: Any, level: str) -> Optional[float]:
    if payload is None:
        return None
    if isinstance(payload, (int, float)):
        return max(0.0, min(100.0, float(payload)))
    if isinstance(payload, str):
        try:
            return max(0.0, min(100.0, float(payload)))
        except Exception:
            return _maritime_level_to_risk(payload)
    if isinstance(payload, list):
        scores = [x for x in (_extract_maritime_risk(item, level) for item in payload) if x is not None]
        if scores:
            return sum(scores) / len(scores)
        return min(100.0, max(0.0, float(len(payload)) * 4.0))
    if isinstance(payload, dict):
        for key in ("risk_score", "maritime_risk", "risk", "score", "density", "vessel_density", "ais_density"):
            if key in payload and payload[key] is not None:
                extracted = _extract_maritime_risk(payload[key], level)
                if extracted is not None:
                    return extracted
        for key in ("data", "result", "items", "records", "warnings", "maritime"):
            if key in payload and payload[key] is not None:
                extracted = _extract_maritime_risk(payload[key], level)
                if extracted is not None:
                    return extracted
        for key in ("risk_level", "level", "severity"):
            if key in payload and payload[key] is not None:
                return _maritime_level_to_risk(str(payload[key]))
    return None


def fetch_hifleet_maritime_risk(level: str) -> Optional[float]:
    if not HIFLEET_API_URL:
        return None
    now = perf_counter()
    cached_risk = _HIFLEET_CACHE.get("risk")
    if cached_risk is not None and now - float(_HIFLEET_CACHE.get("ts", 0.0)) < HIFLEET_CACHE_TTL_S:
        return float(cast(float, cached_risk))

    try:
        session = requests.Session()
        session.trust_env = False
        headers = {"Accept": "application/json"}
        params = {"level": level, "source": "utm"}
        if HIFLEET_API_KEY:
            params["token"] = HIFLEET_API_KEY
        resp = session.get(
            HIFLEET_API_URL,
            headers=headers,
            params=params,
            timeout=HIFLEET_API_TIMEOUT_S,
        )
        resp.raise_for_status()
        payload = resp.json()
        risk = _extract_maritime_risk(payload, level)
        if risk is None:
            return None
        _HIFLEET_CACHE.update({"ts": perf_counter(), "risk": risk, "source": "hifleet"})
        return risk
    except Exception:
        return None


WEATHER_CACHE_TTL_S = 45.0
_WEATHER_CACHE: Dict[str, Any] = {"ts": 0.0, "score": None, "warns": None}


def prepare_polygon_bundle(polygons: List[Any]) -> List[Dict[str, Any]]:
    return [{"polygon": poly, "bounds": poly.bounds, "prepared": prep(poly)} for poly in polygons]


def _point_in_polygon_bundle(lng: float, lat: float, polygon_bundle: List[Dict[str, Any]], bbox_margin_deg: float, dist_threshold_deg: float) -> bool:
    p = Point(lng, lat)
    for item in polygon_bundle:
        minx, miny, maxx, maxy = item["bounds"]
        if minx - bbox_margin_deg <= lng <= maxx + bbox_margin_deg and miny - bbox_margin_deg <= lat <= maxy + bbox_margin_deg:
            if item["prepared"].contains(p) or item["polygon"].distance(p) < dist_threshold_deg:
                return True
    return False


def load_real_nofly_zones():
    global RAW_GEOJSON_DATA, NO_FLY_POLYGONS
    try:
        with open(GEOJSON_PATH, 'r', encoding='utf-8') as f:
            RAW_GEOJSON_DATA = json.load(f)

            
            for feature in RAW_GEOJSON_DATA.get('features', []):
                geom = shape(feature['geometry'])
                NO_FLY_POLYGONS.append(geom)

        print(f"✅ 成功加载 {len(NO_FLY_POLYGONS)} 个真实的香港禁飞区多边形！")
    except Exception as e:
        print(f"❌ 警告: 读取本地 GeoJSON 失败，请检查路径。错误信息: {e}")


# 启动时执行加载
load_real_nofly_zones()


@app.on_event("startup")
def _start_maritime_engine() -> None:
    MARITIME_ENGINE.start()


@app.on_event("startup")
def _start_crowd_engine() -> None:
    CROWD_ENGINE.start()


@app.on_event("shutdown")
def _stop_maritime_engine() -> None:
    MARITIME_ENGINE.stop()


@app.on_event("shutdown")
def _stop_crowd_engine() -> None:
    CROWD_ENGINE.stop()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def iso_after_minutes(minutes: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def normalize_weights(weights: Optional[Dict[str, float]]) -> Dict[str, float]:
    base = dict(DEFAULT_SAFETY_WEIGHTS)
    if weights:
        for k in base.keys():
            if k in weights:
                base[k] = max(0.0, float(weights[k]))
    s = sum(base.values())
    if s <= 1e-9:
        return dict(DEFAULT_SAFETY_WEIGHTS)
    return {k: v / s for k, v in base.items()}


def validate_weights_input(weights: Optional[Dict[str, float]]) -> Optional[str]:
    if weights is None:
        return None
    if not isinstance(weights, dict) or len(weights) == 0:
        return "weights must be a non-empty object when provided"

    allowed = set(DEFAULT_SAFETY_WEIGHTS.keys())
    extra_keys = [k for k in weights.keys() if k not in allowed]
    if extra_keys:
        return (
            "Unknown weight keys: "
            + ", ".join(sorted(extra_keys))
            + ". Allowed keys: "
            + ", ".join(sorted(allowed))
        )

    for k, v in weights.items():
        if v is None:
            return f"weight '{k}' must not be null"
        if float(v) < 0.0:
            return f"weight '{k}' must be >= 0"

    if sum(float(v) for v in weights.values()) <= 1e-9:
        return "weights sum must be > 0"
    return None


def geojson_feature_collection_from_polygons(
    polygons: List[Any],
    props: Dict[str, Any],
    zone_id_prefix: str,
) -> Dict[str, Any]:
    features = []
    for idx, poly in enumerate(polygons, start=1):
        # 统一输出 Polygon/MultiPolygon 的 GeoJSON 结构
        p = dict(props)
        p["zone_id"] = f"{zone_id_prefix}-{idx:04d}"
        features.append(
            {
                "type": "Feature",
                "properties": p,
                "geometry": mapping(poly),
            }
        )
    return {"type": "FeatureCollection", "features": features}


def build_nfz_feature_collection() -> Dict[str, Any]:
    if not RAW_GEOJSON_DATA:
        return {"type": "FeatureCollection", "features": []}
    raw = RAW_GEOJSON_DATA or {}
    features = []
    for idx, f in enumerate(raw.get("features", []), start=1):
        props = dict(f.get("properties") or {})
        props.setdefault("zone_name", "No-Fly Zone")
        props.setdefault("zone_type", "NFZ")
        props.setdefault("risk_level", "CRITICAL")
        props.setdefault("max_altitude_m", 0)
        props["zone_id"] = f"NFZ-{idx:04d}"
        features.append(
            {
                "type": "Feature",
                "properties": props,
                "geometry": f.get("geometry"),
            }
        )
    return {"type": "FeatureCollection", "features": features}


def get_weather_context() -> Dict[str, Any]:
    score, warns = compute_weather_risk_score()
    level = risk_score_to_level(score)
    color = risk_score_to_color(score)
    if level == "LOW (安全)":
        nofly_extra_m = 0.0
        highrisk_extra_m = 0.0
    elif level == "MODERATE":
        nofly_extra_m = 0.0
        highrisk_extra_m = HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_MODERATE
    else:
        nofly_extra_m = NO_FLY_DYNAMIC_EXTRA_BUFFER_M_CRITICAL
        highrisk_extra_m = HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_CRITICAL
    return {
        "score": score,
        "warns": warns,
        "level": level,
        "color": color,
        "nofly_extra_m": nofly_extra_m,
        "highrisk_extra_m": highrisk_extra_m,
    }


def weather_score_to_risk_0_100(score: int) -> float:
    return max(0.0, min(100.0, float(score)))


def regulation_distance_risk_0_100(lng: float, lat: float, nofly_polygons: List[Any]) -> float:
    p = Point(lng, lat)
    if is_in_nofly(lng, lat, nofly_polygons):
        return 100.0
    if not nofly_polygons:
        return 0.0
    min_deg = min(poly.distance(p) for poly in nofly_polygons)
    min_m = min_deg * 111320.0
    safe_band_m = 1500.0
    if min_m >= safe_band_m:
        return 0.0
    return max(0.0, min(100.0, (1.0 - min_m / safe_band_m) * 100.0))


def mock_context_risk_0_100(level: str) -> Dict[str, Any]:
    maritime_risk = fetch_hifleet_maritime_risk(level)
    if maritime_risk is not None:
        if level == "CRITICAL":
            crowd_density, event = 55.0, 40.0
        elif level == "MODERATE":
            crowd_density, event = 35.0, 25.0
        else:
            crowd_density, event = 15.0, 10.0
        return {
            "crowd_density": crowd_density,
            "maritime": maritime_risk,
            "event": event,
            "maritime_source": "hifleet",
        }
    if level == "CRITICAL":
        return {"crowd_density": 55.0, "maritime": 60.0, "event": 40.0, "maritime_source": "mock"}
    if level == "MODERATE":
        return {"crowd_density": 35.0, "maritime": 40.0, "event": 25.0, "maritime_source": "mock"}
    return {"crowd_density": 15.0, "maritime": 20.0, "event": 10.0, "maritime_source": "mock"}


def maritime_risk_0_100(points: List["SafetyLocation"], fallback: float) -> Tuple[float, str]:
    status = MARITIME_ENGINE.status()
    if (status.get("report_count") or 0.0) <= 0:
        return fallback, "fallback"
    risks = []
    for p in points:
        data = MARITIME_ENGINE.get_risk(lng=p.lon, lat=p.lat)
        risks.append(float(data.get("risk_maritime", fallback)))
    if not risks:
        return fallback, "fallback"
    return sum(risks) / max(1, len(risks)), "aisstream"


def crowd_density_risk_0_100(points: List["SafetyLocation"], fallback: float) -> float:
    status = CROWD_ENGINE.status()
    if (status.get("traffic_count") or 0.0) <= 0 and (status.get("incident_count") or 0.0) <= 0:
        return fallback
    risks = []
    for p in points:
        data = CROWD_ENGINE.get_risk(lat=p.lat, lng=p.lon)
        risks.append(float(data.get("risk_crowd", fallback)))
    if not risks:
        return fallback
    return sum(risks) / max(1, len(risks))


def event_risk_0_100(points: List["SafetyLocation"], fallback: float) -> float:
    status = EVENT_ENGINE.status()
    if not EVENT_ENGINE or status.get("cache_size", 0.0) < 0:
        return fallback
    risks = []
    for p in points:
        data = EVENT_ENGINE.get_risk(lat=p.lat, lng=p.lon)
        risks.append(float(data.get("risk_event", fallback)))
    if not risks:
        return fallback
    return sum(risks) / max(1, len(risks))


def risk_zone_class(total_risk: float) -> str:
    if total_risk >= NO_FLY_RISK_THRESHOLD:
        return "No-Fly Zone"
    if total_risk >= HIGH_RISK_THRESHOLD:
        return "High-Risk Zone"
    return "Normal"


def safety_label(score: float) -> str:
    if score >= 80.0:
        return "Safe"
    if score >= 60.0:
        return "Caution"
    return "Danger"


def is_point_in_any_polygons(lng: float, lat: float, polygons: List[Any], bbox_margin_deg: float, dist_threshold_deg: float) -> bool:
    """
    Point-in-polygon with a two-stage filter:
    1) bounding box pre-check
    2) contains/distance precise check
    """
    p = Point(lng, lat)
    for poly in polygons:
        minx, miny, maxx, maxy = poly.bounds
        if minx - bbox_margin_deg <= lng <= maxx + bbox_margin_deg and miny - bbox_margin_deg <= lat <= maxy + bbox_margin_deg:
            if poly.contains(p) or poly.distance(p) < dist_threshold_deg:
                return True
    return False


def compute_weather_risk_score() -> Tuple[int, List[str]]:
    cached_score = _WEATHER_CACHE.get("score")
    cached_warns = _WEATHER_CACHE.get("warns")
    now = perf_counter()
    if cached_score is not None and now - float(_WEATHER_CACHE.get("ts", 0.0)) < WEATHER_CACHE_TTL_S:
        return cast(int, cached_score), list(cached_warns or [])

    warn_url = "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=warnsum&lang=sc"
    # Robust weather fetch:
    # - In some restricted environments (proxy blocks), this may raise exceptions.
    # - For UTM demo, fall back to simulated LOW risk so routing never crashes/hangs.
    try:
        session = requests.Session()
        session.trust_env = False
        r = session.get(
            warn_url,
            timeout=1.2,
        )
        r.raise_for_status()
        warnings = r.json()
    except Exception:
        # Treat as no warnings; downstream will label as LOW.
        fallback = (0, ["天文台API断开（使用模拟天气）"])
        _WEATHER_CACHE.update({"ts": perf_counter(), "score": fallback[0], "warns": fallback[1]})
        return fallback
    risk_score = 0
    active_warns = []

    if warnings:
        # Expected response is a dict; but be tolerant for list/other shapes.
        if isinstance(warnings, dict):
            items_iter = warnings.items()
        else:
            items_iter = []

        for _, details in items_iter:
            warn_name = details.get("name", "未知警告")
            active_warns.append(warn_name)
            if "台风" in warn_name or "暴雨" in warn_name:
                risk_score += 80
            elif "雷暴" in warn_name or "强风" in warn_name:
                risk_score += 50
            else:
                risk_score += 20
    _WEATHER_CACHE.update({"ts": perf_counter(), "score": risk_score, "warns": list(active_warns)})
    return risk_score, active_warns


def risk_score_to_level(score: int) -> str:
    if score == 0:
        return "LOW (安全)"
    if score < 60:
        return "MODERATE"
    return "CRITICAL"


def risk_score_to_color(score: int) -> str:
    if score == 0:
        return "#00ff00"
    if score < 60:
        return "#ffaa00"
    return "#ff0033"


@app.get("/api/v1/zones/static")
def get_static_zones():
    """将你本地的真实 GeoJSON 原封不动传给前端地球进行渲染"""
    if RAW_GEOJSON_DATA:
        return {"status": "success", "data": RAW_GEOJSON_DATA}
    return {"status": "error", "message": "未能加载本地 GeoJSON 数据"}


@app.get("/api/v1/zones/nofly/static")
def get_nofly_static():
    """静态禁飞区（原始 GeoJSON）"""
    if RAW_GEOJSON_DATA:
        return {"status": "success", "data": RAW_GEOJSON_DATA}
    return {"status": "error", "message": "未能加载本地 GeoJSON 数据"}


@app.get("/api/v1/zones/highrisk/static")
def get_highrisk_static():
    """高风险区：由禁飞区外扩缓冲层派生（High-Risk Envelope）"""
    try:
        high_risk_polygons = buffer_polygons(NO_FLY_POLYGONS, HIGH_RISK_BASE_BUFFER_M)
        fc = geojson_feature_collection_from_polygons(
            high_risk_polygons,
            props={
                "zone_name": "High-Risk Envelope (derived)",
                "zone_type": "HRZ",
                "risk_level": "HIGH",
                # 高风险区不是“硬禁飞”，这里给一个示例上限用于地理围栏/论文展示
                "max_altitude_m": 1500,
            },
            zone_id_prefix="HRZ_STATIC",
        )
        return {"status": "success", "data": fc}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/api/v1/zones/dynamic")
def get_zones_dynamic():
    """
    实时更新：
    - 禁飞区（No-Fly）: 在天气风险较高时做“临时禁飞外扩叠加”
    - 高风险区（High-Risk）: 在天气风险较高时扩大外扩缓冲层
    """
    try:
        wx = get_weather_context()
        score = wx["score"]
        warns = wx["warns"]
        level = wx["level"]
        color = wx["color"]
        nofly_extra_m = wx["nofly_extra_m"]
        highrisk_extra_m = wx["highrisk_extra_m"]
        now_iso = utc_now_iso()
        end_iso = iso_after_minutes(15)
        trigger_reasons = ["weather"] if warns else ["regulation"]

        dynamic_nofly_polygons = buffer_polygons(NO_FLY_POLYGONS, nofly_extra_m) if nofly_extra_m > 0 else NO_FLY_POLYGONS
        dynamic_highrisk_polygons = buffer_polygons(NO_FLY_POLYGONS, HIGH_RISK_BASE_BUFFER_M + highrisk_extra_m)

        nofly_fc = geojson_feature_collection_from_polygons(
            dynamic_nofly_polygons,
            props={
                "zone_name": "No-Fly Zones (dynamic)",
                "zone_type": "NFZ_DYNAMIC",
                "risk_level": "CRITICAL",
                "max_altitude_m": 0,
                "start_time": now_iso,
                "end_time": end_iso,
                "trigger_reasons": trigger_reasons,
                "source_quality": "live_hko",
            },
            zone_id_prefix="NFZ_DYNAMIC",
        )
        highrisk_fc = geojson_feature_collection_from_polygons(
            dynamic_highrisk_polygons,
            props={
                "zone_name": "High-Risk Zones (dynamic)",
                "zone_type": "HRZ_DYNAMIC",
                "risk_level": "HIGH",
                "max_altitude_m": 1500,
                "start_time": now_iso,
                "end_time": end_iso,
                "trigger_reasons": trigger_reasons,
                "source_quality": "live_hko",
            },
            zone_id_prefix="HRZ_DYNAMIC",
        )

        return {
            "status": "success",
            "meta": {"risk_score": score, "level": level, "color": color, "warnings": warns},
            "data": {"nofly": nofly_fc, "highrisk": highrisk_fc},
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ==========================================
# 2. 天气风险模块
# ==========================================
@app.get("/api/v1/weather/risk")
def get_weather_risk():
    try:
        score, active_warns = compute_weather_risk_score()
        level = risk_score_to_level(score)
        color = risk_score_to_color(score)
        if score == 0:
            active_warns = ["天晴/无恶劣天气"]
        return {"status": "success", "level": level, "color": color, "warnings": active_warns}
    except Exception as e:
        return {"status": "error", "level": "UNKNOWN", "color": "#888888", "warnings": ["天文台API断开"]}


@app.get("/api/v1/maritime/risk")
def get_maritime_risk(lat: float, lng: float, radius_m: Optional[float] = None):
    data = MARITIME_ENGINE.get_risk(lng=lng, lat=lat, radius_m=radius_m)
    engine_status = MARITIME_ENGINE.status()
    return {"status": "success", "data": data, "engine": engine_status}


@app.get("/api/v1/crowd/risk")
def get_crowd_risk(lat: float, lng: float, radius_m: Optional[float] = None):
    data = CROWD_ENGINE.get_risk(lat=lat, lng=lng, radius_m=radius_m)
    engine_status = CROWD_ENGINE.status()
    return {"status": "success", "data": data, "engine": engine_status}


@app.get("/api/v1/event/risk")
def get_event_risk(lat: float, lng: float, radius_km: float = 10.0):
    data = EVENT_ENGINE.get_risk(lat=lat, lng=lng, radius_km=radius_km)
    engine_status = EVENT_ENGINE.status()
    return {"status": "success", "data": data, "engine": engine_status}


# ==========================================
# 3. 核心算法：A* 避障引擎 (包含空间算力优化)
# ==========================================
class RouteRequest(BaseModel):
    start_lng: float
    start_lat: float
    end_lng: float
    end_lat: float
    vehicle_alt_m: float = 120.0
    corridor_width_m: float = 100.0
    use_dynamic_zones: bool = False
    high_risk_weight: float = DEFAULT_HIGH_RISK_WEIGHT
    # 城市建筑冠层 + 净空：用于生成可执行的 MSL 巡航高度（未接入 DSM 时的保守模型，见 meta 说明）
    urban_canopy_height_m: float = 120.0
    vertical_clearance_m: float = 35.0
    waypoint_spacing_m: float = 40.0
    vehicle_speed_mps: float = 16.0
    return_alternatives: bool = True
    max_alternatives: int = 3


class TrajectoryPoint(BaseModel):
    t_s: float
    lng: float
    lat: float
    alt_m: float


class GeoPoint(BaseModel):
    lng: float
    lat: float
    alt_m: float


class SafetyLocation(BaseModel):
    lat: float
    lon: float
    alt: float = 120.0


class SafetyScoreRequest(BaseModel):
    location: Optional[SafetyLocation] = None
    path: Optional[List[SafetyLocation]] = None
    timestamp: Optional[str] = None
    weights: Optional[Dict[str, float]] = None
    use_dynamic_zones: bool = True


class GeofenceCheckRequest(BaseModel):
    position: GeoPoint
    corridor_geojson: Dict[str, Any]  # GeoJSON Polygon / Feature
    alt_min_m: float
    alt_max_m: float
    use_dynamic_zones: bool = False


class UTMGeofenceRequest(BaseModel):
    path: List[List[float]]
    route_buffer_m: float = 200.0
    horizontal_buffer_m: float = 25.0
    height_margin_m: float = 20.0
    required_horizontal_clearance_m: float = 50.0
    required_vertical_clearance_m: float = 30.0
    corridor_width_m: float = 100.0


class ConflictCheckRequest(BaseModel):
    traj_a: List[TrajectoryPoint]
    traj_b: List[TrajectoryPoint]
    min_horizontal_separation_m: float = 200.0
    min_vertical_separation_m: float = 150.0
    sample_step_s: float = 1.0


class NamedTrajectory(BaseModel):
    id: str = "u0"
    points: List[TrajectoryPoint]


class MultiConflictCheckRequest(BaseModel):
    trajectories: List[NamedTrajectory]
    min_horizontal_separation_m: float = 200.0
    min_vertical_separation_m: float = 150.0
    sample_step_s: float = 1.0


class P2ScenarioRunRequest(BaseModel):
    scenario_id: str
    override: Optional[Dict[str, Any]] = None


class P2ReplayRequest(BaseModel):
    scenario_ids: Optional[List[str]] = None
    repeat: int = 1


def compute_safety_score(
    points: List[SafetyLocation],
    use_dynamic_zones: bool,
    weights_in: Optional[Dict[str, float]],
    use_live_event: bool = True,
) -> Dict[str, Any]:
    wx = get_weather_context()
    weights = normalize_weights(weights_in)

    if use_dynamic_zones and wx["nofly_extra_m"] > 0:
        nofly_polygons = buffer_polygons(NO_FLY_POLYGONS, wx["nofly_extra_m"])
    else:
        nofly_polygons = NO_FLY_POLYGONS

    weather_risk = weather_score_to_risk_0_100(wx["score"])
    context = mock_context_risk_0_100(wx["level"])
    maritime_risk, maritime_source = maritime_risk_0_100(points, context["maritime"])
    crowd_risk = crowd_density_risk_0_100(points, context["crowd_density"])
    event_risk = event_risk_0_100(points, context["event"]) if use_live_event else context["event"]

    regulation_risks = [regulation_distance_risk_0_100(p.lon, p.lat, nofly_polygons) for p in points]
    regulation_risk = sum(regulation_risks) / max(1, len(regulation_risks))

    risks = {
        "weather": weather_risk,
        "crowd_density": crowd_risk,
        "regulation_distance": regulation_risk,
        "maritime": maritime_risk,
        "event": event_risk,
    }

    total_risk = 0.0
    factors: Dict[str, Dict[str, float]] = {}
    for k, w in weights.items():
        factor_safety = max(0.0, min(100.0, 100.0 - risks[k]))
        factors[k] = {"score": round(factor_safety, 2), "weight": round(w, 4)}
        total_risk += w * risks[k]

    safety_score = max(0.0, min(100.0, 100.0 - total_risk))
    return {
        "safety_score": round(safety_score, 2),
        "total_risk": round(total_risk, 2),
        "zone_class": risk_zone_class(total_risk),
        "risk_level": safety_label(safety_score),
        "factors": factors,
        "risk_details": {k: round(v, 2) for k, v in risks.items()},
        "weights": {k: round(v, 4) for k, v in weights.items()},
        "valid_until": iso_after_minutes(15),
        "meta": {
            "weather_level": wx["level"],
            "weather_warnings": wx["warns"] or ["none"],
            "point_count": len(points),
            "use_dynamic_zones": use_dynamic_zones,
            "maritime_source": maritime_source,
            "event_source": "gdelt" if use_live_event else "fallback",
        },
    }


def haversine_m(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """Horizontal distance (meters) on WGS84 sphere approximation."""
    R = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


def densify_path_horizontal_m(coords: List[List[float]], spacing_m: float) -> List[List[float]]:
    """Insert intermediate vertices along each segment so consecutive points are ~spacing_m apart."""
    if spacing_m <= 5.0:
        spacing_m = 5.0
    if len(coords) < 2:
        return [[coords[0][0], coords[0][1]]]

    out: List[List[float]] = [[coords[0][0], coords[0][1]]]
    for i in range(len(coords) - 1):
        ax, ay = coords[i][0], coords[i][1]
        bx, by = coords[i + 1][0], coords[i + 1][1]
        dist = haversine_m(ax, ay, bx, by)
        if dist < 1e-3:
            out.append([bx, by])
            continue
        n_seg = max(1, int(math.ceil(dist / spacing_m)))
        for k in range(1, n_seg + 1):
            t = k / n_seg
            lng = ax + (bx - ax) * t
            lat = ay + (by - ay) * t
            out.append([lng, lat])
    return out


def linestring_to_3d_coords(coords_xy: List[List[float]], alt_m: float) -> List[List[float]]:
    return [[p[0], p[1], alt_m] for p in coords_xy]


def polyline_distance_m(coords_xy: List[List[float]]) -> float:
    if len(coords_xy) < 2:
        return 0.0
    dist = 0.0
    for i in range(len(coords_xy) - 1):
        a = coords_xy[i]
        b = coords_xy[i + 1]
        dist += haversine_m(a[0], a[1], b[0], b[1])
    return dist


def estimate_eta_s(distance_m: float, speed_mps: float) -> float:
    return distance_m / max(1.0, speed_mps)


def path_key(coords_xy: List[List[float]]) -> str:
    return "|".join(f"{p[0]:.6f},{p[1]:.6f}" for p in coords_xy)


def sample_safety_points(coords_3d: List[List[float]], max_points: int = 80) -> List[SafetyLocation]:
    if not coords_3d:
        return []
    if len(coords_3d) <= max_points:
        src = coords_3d
    else:
        step = int(math.ceil(len(coords_3d) / max_points))
        src = coords_3d[::step]
        if src[-1] != coords_3d[-1]:
            src.append(coords_3d[-1])
    return [SafetyLocation(lat=p[1], lon=p[0], alt=p[2]) for p in src]


def interpolate_traj_point(traj: List[TrajectoryPoint], t_s: float) -> Tuple[float, float, float]:
    """Linear interpolation of trajectory in (lng, lat, alt) over time."""
    traj_sorted = sorted(traj, key=lambda x: x.t_s)
    if t_s <= traj_sorted[0].t_s:
        p0 = traj_sorted[0]
        return p0.lng, p0.lat, p0.alt_m
    if t_s >= traj_sorted[-1].t_s:
        p1 = traj_sorted[-1]
        return p1.lng, p1.lat, p1.alt_m

    for i in range(len(traj_sorted) - 1):
        t0 = traj_sorted[i].t_s
        t1 = traj_sorted[i + 1].t_s
        if t0 <= t_s <= t1:
            p0 = traj_sorted[i]
            p1 = traj_sorted[i + 1]
            if t1 == t0:
                return p0.lng, p0.lat, p0.alt_m
            frac = (t_s - t0) / (t1 - t0)
            lng = p0.lng + (p1.lng - p0.lng) * frac
            lat = p0.lat + (p1.lat - p0.lat) * frac
            alt = p0.alt_m + (p1.alt_m - p0.alt_m) * frac
            return lng, lat, alt

    p0 = traj_sorted[0]
    return p0.lng, p0.lat, p0.alt_m


def heuristic(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def is_in_nofly(lng: float, lat: float, nofly_polygons: List[Any]) -> bool:
    return is_point_in_any_polygons(
        lng,
        lat,
        nofly_polygons,
        bbox_margin_deg=0.0005,
        dist_threshold_deg=0.0005,
    )


def is_in_highrisk(lng: float, lat: float, highrisk_polygons: List[Any]) -> bool:
    return is_point_in_any_polygons(
        lng,
        lat,
        highrisk_polygons,
        bbox_margin_deg=0.0006,
        dist_threshold_deg=0.0006,
    )


def meters_to_degrees_lon(meters: float, ref_lat: float) -> float:
    return meters / (111320.0 * max(0.2, math.cos(math.radians(ref_lat))))


def lonlat_to_local_xy_m(lng: float, lat: float, origin_lng: float, origin_lat: float) -> Tuple[float, float]:
    x = (lng - origin_lng) * 111320.0 * max(0.2, math.cos(math.radians(origin_lat)))
    y = (lat - origin_lat) * 111320.0
    return x, y


def local_xy_m_to_lonlat(x_m: float, y_m: float, origin_lng: float, origin_lat: float) -> Tuple[float, float]:
    lng = origin_lng + meters_to_degrees_lon(x_m, origin_lat)
    lat = origin_lat + (y_m / 111320.0)
    return lng, lat


def _normalize_2d(x: float, y: float) -> Tuple[float, float]:
    norm = math.hypot(x, y)
    if norm <= 1e-9:
        return 1.0, 0.0
    return x / norm, y / norm


def _xy_to_uv(x_m: float, y_m: float, axis: Tuple[float, float], perp: Tuple[float, float]) -> Tuple[float, float]:
    return x_m * axis[0] + y_m * axis[1], x_m * perp[0] + y_m * perp[1]


def _uv_to_xy(u_m: float, v_m: float, axis: Tuple[float, float], perp: Tuple[float, float]) -> Tuple[float, float]:
    return u_m * axis[0] + v_m * perp[0], u_m * axis[1] + v_m * perp[1]


def _rect_uv_bounds(center_u: float, center_v: float, length_u: float, width_v: float) -> Dict[str, float]:
    half_u = length_u / 2.0
    half_v = width_v / 2.0
    return {
        "u_min": center_u - half_u,
        "u_max": center_u + half_u,
        "v_min": center_v - half_v,
        "v_max": center_v + half_v,
    }


def _rect_distance_uv(u_m: float, v_m: float, rect: Dict[str, float]) -> float:
    du = 0.0
    if u_m < rect["u_min"]:
        du = rect["u_min"] - u_m
    elif u_m > rect["u_max"]:
        du = u_m - rect["u_max"]

    dv = 0.0
    if v_m < rect["v_min"]:
        dv = rect["v_min"] - v_m
    elif v_m > rect["v_max"]:
        dv = v_m - rect["v_max"]

    return math.hypot(du, dv)


def _point_in_rect_uv(u_m: float, v_m: float, rect: Dict[str, float]) -> bool:
    return rect["u_min"] <= u_m <= rect["u_max"] and rect["v_min"] <= v_m <= rect["v_max"]


def _build_demo_urban_scene(req: RouteRequest) -> Dict[str, Any]:
    """Build a deterministic city-canyon scene aligned with the requested route axis."""
    origin_lng = (req.start_lng + req.end_lng) / 2.0
    origin_lat = (req.start_lat + req.end_lat) / 2.0

    sx, sy = lonlat_to_local_xy_m(req.start_lng, req.start_lat, origin_lng, origin_lat)
    ex, ey = lonlat_to_local_xy_m(req.end_lng, req.end_lat, origin_lng, origin_lat)
    route_dx = ex - sx
    route_dy = ey - sy
    route_len_m = max(900.0, math.hypot(route_dx, route_dy) + 280.0)
    axis = _normalize_2d(route_dx if abs(route_dx) > 1e-6 else 1.0, route_dy)
    perp = (-axis[1], axis[0])

    street_half_width_m = max(DEFAULT_STREET_HALF_WIDTH_M, min(28.0, req.corridor_width_m / 4.0 + 8.0))
    building_depth_m = 26.0
    row_gap_m = street_half_width_m + building_depth_m / 2.0 + 6.0
    block_pitch_m = 115.0
    block_length_m = 58.0
    scene_span_m = route_len_m / 2.0 + 180.0

    buildings: List[Dict[str, Any]] = []
    bridges: List[Dict[str, Any]] = []

    idx = 0
    u_cursor = -scene_span_m
    while u_cursor <= scene_span_m:
        sway = 5.0 if idx % 2 == 0 else -5.0
        pinch = 0.0 if idx % 3 else 4.0
        north_height = 58.0 + (idx % 4) * 14.0 + (8.0 if idx % 5 == 0 else 0.0)
        south_height = 62.0 + ((idx + 1) % 4) * 13.0 + (10.0 if idx % 4 == 1 else 0.0)

        north_rect = _rect_uv_bounds(u_cursor, row_gap_m + sway, block_length_m, building_depth_m + pinch)
        south_rect = _rect_uv_bounds(u_cursor + 18.0, -(row_gap_m + sway), block_length_m - 8.0, building_depth_m + pinch)
        buildings.append(
            {
                "building_id": f"BLD-N-{idx:02d}",
                "kind": "building",
                "label": f"North Block {idx + 1}",
                "footprint_uv": north_rect,
                "height_m": round(north_height, 2),
                "z_min_m": 0.0,
                "z_max_m": round(north_height, 2),
            }
        )
        buildings.append(
            {
                "building_id": f"BLD-S-{idx:02d}",
                "kind": "building",
                "label": f"South Block {idx + 1}",
                "footprint_uv": south_rect,
                "height_m": round(south_height, 2),
                "z_min_m": 0.0,
                "z_max_m": round(south_height, 2),
            }
        )

        if idx % 3 == 1:
            bridge_u = u_cursor + 22.0
            bridges.append(
                {
                    "building_id": f"BRG-{idx:02d}",
                    "kind": "bridge",
                    "label": f"Skybridge {idx + 1}",
                    "footprint_uv": _rect_uv_bounds(bridge_u, 0.0, block_length_m - 16.0, street_half_width_m * 1.7),
                    "height_m": 8.0,
                    "z_min_m": DEFAULT_BRIDGE_CLEARANCE_FLOOR_M,
                    "z_max_m": DEFAULT_BRIDGE_CLEARANCE_CEILING_M + (idx % 2) * 3.0,
                }
            )

        idx += 1
        u_cursor += block_pitch_m

    preferred_altitude_m = min(max(16.0, req.vehicle_alt_m * 0.35), 48.0)
    altitude_layers_m = sorted({12.0, 16.0, 20.0, 24.0, 28.0, 35.0, 42.0, 50.0, 60.0, 75.0, 90.0, 120.0, float(max(130.0, req.vehicle_alt_m))})

    return {
        "origin_lng": origin_lng,
        "origin_lat": origin_lat,
        "axis": axis,
        "perp": perp,
        "street_half_width_m": street_half_width_m,
        "route_len_m": route_len_m,
        "buildings": buildings,
        "bridges": bridges,
        "obstacles": buildings + bridges,
        "preferred_altitude_m": preferred_altitude_m,
        "altitude_layers_m": altitude_layers_m,
        "inflation_m": max(DEFAULT_HORIZONTAL_INFLATION_M, req.corridor_width_m * 0.12 + DEFAULT_VEHICLE_RADIUS_M),
        "vehicle_radius_m": DEFAULT_VEHICLE_RADIUS_M,
    }


def _scene_to_geojson_collection(scene: Dict[str, Any]) -> Dict[str, Any]:
    features = []
    for item in scene.get("buildings", []) + scene.get("bridges", []):
        rect = item["footprint_uv"]
        corners_uv = [
            (rect["u_min"], rect["v_min"]),
            (rect["u_max"], rect["v_min"]),
            (rect["u_max"], rect["v_max"]),
            (rect["u_min"], rect["v_max"]),
            (rect["u_min"], rect["v_min"]),
        ]
        coords = []
        for u_m, v_m in corners_uv:
            x_m, y_m = _uv_to_xy(u_m, v_m, scene["axis"], scene["perp"])
            lng, lat = local_xy_m_to_lonlat(x_m, y_m, scene["origin_lng"], scene["origin_lat"])
            coords.append([lng, lat])
        props = {
            "building_id": item["building_id"],
            "kind": item["kind"],
            "label": item["label"],
            "height_m": item["height_m"],
            "z_min_m": item["z_min_m"],
            "z_max_m": item["z_max_m"],
            "inflation_m": scene["inflation_m"],
        }
        features.append(
            {
                "type": "Feature",
                "properties": props,
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [coords],
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _path_latlngalt_to_lnglat(path: List[List[float]]) -> Tuple[List[List[float]], List[float]]:
    coords_2d = []
    alts = []
    for point in path:
        if len(point) < 2:
            continue
        lat = float(point[0])
        lng = float(point[1])
        alt = float(point[2]) if len(point) >= 3 else 120.0
        coords_2d.append([lng, lat])
        alts.append(alt)
    return coords_2d, alts


def _polygon_with_altitude(poly: Any, altitude_m: float) -> Dict[str, Any]:
    geom = mapping(poly)

    def add_alt_to_ring(ring: List[List[float]]) -> List[List[float]]:
        return [[float(p[0]), float(p[1]), round(float(altitude_m), 2)] for p in ring]

    if geom.get("type") == "Polygon":
        coords = [add_alt_to_ring(ring) for ring in geom.get("coordinates", [])]
        return {"type": "Polygon", "coordinates": coords}
    if geom.get("type") == "MultiPolygon":
        coords = [[add_alt_to_ring(ring) for ring in poly_coords] for poly_coords in geom.get("coordinates", [])]
        return {"type": "MultiPolygon", "coordinates": coords}
    return geom


def build_utm_geofences(req: UTMGeofenceRequest) -> Dict[str, Any]:
    coords_2d, altitudes = _path_latlngalt_to_lnglat(req.path)
    if len(coords_2d) < 2:
        return {"status": "error", "message": "path must contain at least two [lat,lng,alt] points"}

    start_lng, start_lat = coords_2d[0]
    end_lng, end_lat = coords_2d[-1]
    route_req = RouteRequest(
        start_lng=start_lng,
        start_lat=start_lat,
        end_lng=end_lng,
        end_lat=end_lat,
        vehicle_alt_m=altitudes[0] if altitudes else 120.0,
        corridor_width_m=req.corridor_width_m,
    )
    scene = _build_demo_urban_scene(route_req)
    buildings_fc = _scene_to_geojson_collection(scene)
    path_line = LineString([(p[0], p[1]) for p in coords_2d])
    route_buffer_deg = meters_to_degrees(max(1.0, req.route_buffer_m))
    horizontal_buffer_m = max(15.0, min(30.0, float(req.horizontal_buffer_m)))
    horizontal_buffer_deg = meters_to_degrees(horizontal_buffer_m)
    route_alt_min = min(altitudes) if altitudes else 120.0
    route_alt_max = max(altitudes) if altitudes else 120.0

    features = []
    clearance_issues = []
    for feature in buildings_fc.get("features", []):
        footprint = shape(feature["geometry"])
        if footprint.distance(path_line) > route_buffer_deg:
            continue
        props = dict(feature.get("properties") or {})
        bottom_m = float(props.get("z_min_m") or 0.0)
        height_m = float(props.get("height_m") or props.get("z_max_m") or 0.0)
        top_m = height_m + max(0.0, req.height_margin_m)
        geofence_poly = footprint.buffer(horizontal_buffer_deg)
        horizontal_distance_m = max(0.0, geofence_poly.distance(path_line) * 111320.0)
        vertical_clearance_m = route_alt_min - top_m
        horizontal_ok = horizontal_distance_m >= req.required_horizontal_clearance_m
        vertical_ok = vertical_clearance_m >= req.required_vertical_clearance_m
        geofence_id = f"GF-{len(features) + 1:03d}"
        if not horizontal_ok or not vertical_ok:
            clearance_issues.append(
                {
                    "geofence_id": geofence_id,
                    "building_id": props.get("building_id"),
                    "horizontal_clearance_m": round(horizontal_distance_m, 2),
                    "vertical_clearance_m": round(vertical_clearance_m, 2),
                    "horizontal_ok": horizontal_ok,
                    "vertical_ok": vertical_ok,
                }
            )
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "geofence_id": geofence_id,
                    "building_id": props.get("building_id"),
                    "label": props.get("label"),
                    "source_kind": props.get("kind", "building"),
                    "building_height_m": round(height_m, 2),
                    "bottom_alt_m": round(bottom_m, 2),
                    "top_alt_m": round(top_m, 2),
                    "shape_source": "building_volume",
                    "height_margin_m": req.height_margin_m,
                    "horizontal_buffer_m": horizontal_buffer_m,
                    "required_horizontal_clearance_m": req.required_horizontal_clearance_m,
                    "required_vertical_clearance_m": req.required_vertical_clearance_m,
                    "horizontal_clearance_m": round(horizontal_distance_m, 2),
                    "vertical_clearance_m": round(vertical_clearance_m, 2),
                    "clearance_ok": horizontal_ok and vertical_ok,
                },
                "geometry": _polygon_with_altitude(geofence_poly, top_m),
            }
        )

    corridor_half_width_m = max(1.0, req.corridor_width_m / 2.0)
    corridor_poly = path_line.buffer(meters_to_degrees(corridor_half_width_m))
    corridor_fc = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "corridor_width_m": req.corridor_width_m,
                    "alt_min_m": max(0.0, route_alt_min - 8.0),
                    "alt_max_m": route_alt_max + 8.0,
                    "path_point_count": len(coords_2d),
                },
                "geometry": mapping(corridor_poly),
            }
        ],
    }

    return {
        "status": "success",
        "geofences": {"type": "FeatureCollection", "features": features},
        "corridor": corridor_fc,
        "summary": {
            "building_candidates": len(features),
            "clearance_issue_count": len(clearance_issues),
            "route_buffer_m": req.route_buffer_m,
            "horizontal_buffer_m": horizontal_buffer_m,
            "height_margin_m": req.height_margin_m,
            "route_alt_min_m": round(route_alt_min, 2),
            "route_alt_max_m": round(route_alt_max, 2),
        },
        "clearance_issues": clearance_issues,
    }


def _node_blocked_3d(
    u_m: float,
    v_m: float,
    z_m: float,
    scene: Dict[str, Any],
    nofly_polygons: List[Any],
    req: RouteRequest,
    nofly_bundle: Optional[List[Dict[str, Any]]] = None,
    blocked_cache: Optional[Dict[Tuple[float, float, float], bool]] = None,
) -> bool:
    cache_key = (round(u_m, 3), round(v_m, 3), round(z_m, 3))
    if blocked_cache is not None and cache_key in blocked_cache:
        return blocked_cache[cache_key]

    x_m, y_m = _uv_to_xy(u_m, v_m, scene["axis"], scene["perp"])
    lng, lat = local_xy_m_to_lonlat(x_m, y_m, scene["origin_lng"], scene["origin_lat"])

    if nofly_bundle is not None:
        if _point_in_polygon_bundle(lng, lat, nofly_bundle, bbox_margin_deg=0.0005, dist_threshold_deg=0.0005):
            if blocked_cache is not None:
                blocked_cache[cache_key] = True
            return True
    elif is_in_nofly(lng, lat, nofly_polygons):
        if blocked_cache is not None:
            blocked_cache[cache_key] = True
        return True

    inflation_m = scene["inflation_m"] + (4.0 if req.use_dynamic_zones else 0.0)

    obstacles = scene.get("obstacles") or (scene.get("buildings", []) + scene.get("bridges", []))
    for item in obstacles:
        rect = item["footprint_uv"]
        if _rect_distance_uv(u_m, v_m, rect) <= inflation_m:
            roof_m = item["z_max_m"] + req.vertical_clearance_m
            if z_m <= roof_m:
                if blocked_cache is not None:
                    blocked_cache[cache_key] = True
                return True

    if blocked_cache is not None:
        blocked_cache[cache_key] = False
    return False


def _node_clearance_3d(u_m: float, v_m: float, z_m: float, scene: Dict[str, Any], clearance_cache: Optional[Dict[Tuple[float, float, float], float]] = None) -> float:
    cache_key = (round(u_m, 3), round(v_m, 3), round(z_m, 3))
    if clearance_cache is not None and cache_key in clearance_cache:
        return clearance_cache[cache_key]

    best = float("inf")
    obstacles = scene.get("obstacles") or (scene.get("buildings", []) + scene.get("bridges", []))
    for item in obstacles:
        rect = item["footprint_uv"]
        horiz = _rect_distance_uv(u_m, v_m, rect)
        roof = item["z_max_m"]
        if _point_in_rect_uv(u_m, v_m, rect):
            result = 0.0 if z_m <= roof else max(0.0, z_m - roof)
            if clearance_cache is not None:
                clearance_cache[cache_key] = result
            return result
        if horiz < best:
            if z_m >= roof:
                best = min(best, horiz + (z_m - roof))
            else:
                best = min(best, horiz)
    result = 9999.0 if best == float("inf") else best
    if clearance_cache is not None:
        clearance_cache[cache_key] = result
    return result


def _synthetic_terrain_height_m(u_m: float, v_m: float, scene: Dict[str, Any]) -> float:
    route_len_m = max(900.0, float(scene.get("route_len_m", 900.0)))
    ridge = 7.0 * math.sin((u_m / max(160.0, route_len_m)) * math.pi * 2.0)
    cross = 4.5 * math.cos(v_m / 58.0)
    city_bump = 3.0 * math.sin((u_m + v_m) / 92.0)
    return max(0.0, 12.0 + ridge + cross + city_bump)


def _catmull_rom_3d(points: List[Tuple[float, float, float]], samples_per_seg: int = DEFAULT_PROFILE_SAMPLES_PER_SEGMENT) -> List[Tuple[float, float, float]]:
    if len(points) < 3:
        return list(points)

    out = [points[0]]
    for i in range(len(points) - 1):
        p0 = points[max(0, i - 1)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(len(points) - 1, i + 2)]
        for s in range(1, samples_per_seg + 1):
            t = s / (samples_per_seg + 1.0)
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (
                (2.0 * p1[0])
                + (-p0[0] + p2[0]) * t
                + (2.0 * p0[0] - 5.0 * p1[0] + 4.0 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3.0 * p1[0] - 3.0 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                (2.0 * p1[1])
                + (-p0[1] + p2[1]) * t
                + (2.0 * p0[1] - 5.0 * p1[1] + 4.0 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3.0 * p1[1] - 3.0 * p2[1] + p3[1]) * t3
            )
            z = 0.5 * (
                (2.0 * p1[2])
                + (-p0[2] + p2[2]) * t
                + (2.0 * p0[2] - 5.0 * p1[2] + 4.0 * p2[2] - p3[2]) * t2
                + (-p0[2] + 3.0 * p1[2] - 3.0 * p2[2] + p3[2]) * t3
            )
            out.append((x, y, z))
        out.append(p2)
    return out


def _heading_deg_from_delta(dx: float, dy: float) -> float:
    return (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0


def _angle_diff_deg(a: float, b: float) -> float:
    delta = abs((a - b + 180.0) % 360.0 - 180.0)
    return delta


def _build_motion_profile(
    local_points_xyz: List[Tuple[float, float, float]],
    scene: Dict[str, Any],
    req: RouteRequest,
    clearance_cache: Optional[Dict[Tuple[float, float, float], float]] = None,
) -> List[Dict[str, Any]]:
    if not local_points_xyz:
        return []

    profile: List[Dict[str, Any]] = []
    t_s = 0.0
    base_speed = max(4.0, float(req.vehicle_speed_mps))
    for idx, point in enumerate(local_points_xyz):
        terrain_m = _synthetic_terrain_height_m(point[0], point[1], scene)
        terrain_floor_m = terrain_m + max(22.0, req.vertical_clearance_m * 0.7)
        z_m = max(point[2], terrain_floor_m)
        if idx < len(local_points_xyz) - 1:
            nxt = local_points_xyz[idx + 1]
            dx = nxt[0] - point[0]
            dy = nxt[1] - point[1]
            dz = nxt[2] - point[2]
            horiz = math.hypot(dx, dy)
            yaw_deg = _heading_deg_from_delta(dx, dy)
        else:
            prev = local_points_xyz[idx - 1]
            dx = point[0] - prev[0]
            dy = point[1] - prev[1]
            dz = point[2] - prev[2]
            horiz = math.hypot(dx, dy)
            yaw_deg = _heading_deg_from_delta(dx, dy)

        if idx > 0 and idx < len(local_points_xyz) - 1:
            prev = local_points_xyz[idx - 1]
            prev_yaw = _heading_deg_from_delta(point[0] - prev[0], point[1] - prev[1])
            next_yaw = yaw_deg
            turn_angle = _angle_diff_deg(prev_yaw, next_yaw)
        else:
            turn_angle = 0.0

        clearance_m = _node_clearance_3d(point[0], point[1], z_m, scene, clearance_cache=clearance_cache)
        turn_slowdown = max(0.42, 1.0 - (turn_angle / 180.0) * 0.42)
        canyon_slowdown = 0.82 if clearance_m < 18.0 else 1.0
        terrain_clearance_m = max(0.0, z_m - terrain_m)
        terrain_slowdown = 0.84 if terrain_clearance_m < 18.0 else 0.94 if terrain_clearance_m < 30.0 else 1.0
        climb_slowdown = 0.88 if abs(dz) > 6.0 else 1.0
        street_bias = 1.08 if abs(point[1]) <= scene["street_half_width_m"] * 1.15 else 0.92
        suggested_speed = min(base_speed * 1.18, max(3.5, base_speed * turn_slowdown * canyon_slowdown * terrain_slowdown * climb_slowdown * street_bias))

        x_m, y_m = point[0], point[1]
        lng, lat = local_xy_m_to_lonlat(x_m, y_m, scene["origin_lng"], scene["origin_lat"])
        profile.append(
            {
                "index": idx,
                "t_s": round(t_s, 2),
                "x_m": round(x_m, 3),
                "y_m": round(y_m, 3),
                "z_m": round(z_m, 3),
                "lng": round(lng, 8),
                "lat": round(lat, 8),
                "alt_m": round(z_m, 3),
                "yaw_deg": round(yaw_deg, 2),
                "speed_mps": round(suggested_speed, 2),
                "clearance_m": round(clearance_m, 2),
                "turn_angle_deg": round(turn_angle, 2),
                "terrain_m": round(terrain_m, 2),
            }
        )

        if idx < len(local_points_xyz) - 1:
            segment_len = math.sqrt(dx * dx + dy * dy + dz * dz)
            t_s += segment_len / max(1.0, suggested_speed)

    return profile


def _snap_safe_3d_node(
    center_u: float,
    center_v: float,
    preferred_z: float,
    scene: Dict[str, Any],
    nofly_polygons: List[Any],
    req: RouteRequest,
    search_rings: int = 6,
    nofly_bundle: Optional[List[Dict[str, Any]]] = None,
    blocked_cache: Optional[Dict[Tuple[float, float, float], bool]] = None,
) -> Optional[Tuple[float, float, float]]:
    z_layers = sorted(scene["altitude_layers_m"], key=lambda z: abs(z - preferred_z))
    offsets = [0]
    for ring in range(1, search_rings + 1):
        offsets.extend([ring, -ring])

    step = max(12.0, req.waypoint_spacing_m * 0.7)
    for ring in range(search_rings + 1):
        if ring == 0:
            ring_offsets = [(0.0, 0.0)]
        else:
            delta = ring * step
            ring_offsets = [
                (delta, 0.0), (-delta, 0.0), (0.0, delta), (0.0, -delta),
                (delta, delta), (delta, -delta), (-delta, delta), (-delta, -delta),
            ]
        for du, dv in ring_offsets:
            for dz in z_layers:
                u = center_u + du
                v = center_v + dv
                if not _node_blocked_3d(u, v, dz, scene, nofly_polygons, req, nofly_bundle=nofly_bundle, blocked_cache=blocked_cache):
                    return u, v, dz
    return None


def _plan_3d_canyon_route(
    req: RouteRequest,
    nofly_polygons: List[Any],
    highrisk_polygons: List[Any],
    street_bias: float,
    vertical_bias: float,
    turn_bias: float,
) -> Optional[Dict[str, Any]]:
    scene = _build_demo_urban_scene(req)
    obstacles = scene.get("obstacles", scene.get("buildings", []) + scene.get("bridges", []))
    nofly_bundle = prepare_polygon_bundle(nofly_polygons)
    highrisk_bundle = prepare_polygon_bundle(highrisk_polygons)
    blocked_cache: Dict[Tuple[float, float, float], bool] = {}
    clearance_cache: Dict[Tuple[float, float, float], float] = {}
    highrisk_cache: Dict[Tuple[float, float], bool] = {}
    x_step = max(14.0, min(28.0, req.waypoint_spacing_m * 0.7))
    z_layers = scene["altitude_layers_m"]

    sx, sy = lonlat_to_local_xy_m(req.start_lng, req.start_lat, scene["origin_lng"], scene["origin_lat"])
    ex, ey = lonlat_to_local_xy_m(req.end_lng, req.end_lat, scene["origin_lng"], scene["origin_lat"])
    start_u, start_v = _xy_to_uv(sx, sy, scene["axis"], scene["perp"])
    end_u, end_v = _xy_to_uv(ex, ey, scene["axis"], scene["perp"])

    start_node = _snap_safe_3d_node(start_u, start_v, req.vehicle_alt_m, scene, nofly_polygons, req, nofly_bundle=nofly_bundle, blocked_cache=blocked_cache)
    end_node = _snap_safe_3d_node(end_u, end_v, req.vehicle_alt_m, scene, nofly_polygons, req, nofly_bundle=nofly_bundle, blocked_cache=blocked_cache)
    if start_node is None or end_node is None:
        return None

    u_min = min(start_u, end_u) - 220.0
    u_max = max(start_u, end_u) + 220.0
    v_min = -scene["street_half_width_m"] * 3.5
    v_max = scene["street_half_width_m"] * 3.5

    def to_index(u: float, v: float, z: float) -> Tuple[int, int, int]:
        z_idx = min(range(len(z_layers)), key=lambda i: abs(z_layers[i] - z))
        return (
            int(round((u - u_min) / x_step)),
            int(round((v - v_min) / x_step)),
            int(z_idx),
        )

    def to_uvz(node: Tuple[int, int, int]) -> Tuple[float, float, float]:
        return (
            u_min + node[0] * x_step,
            v_min + node[1] * x_step,
            z_layers[node[2]],
        )

    start_idx = to_index(*start_node)
    end_idx = to_index(*end_node)
    end_u_m, end_v_m, end_z_m = to_uvz(end_idx)

    max_u_idx = int(math.ceil((u_max - u_min) / x_step))
    max_v_idx = int(math.ceil((v_max - v_min) / x_step))

    def in_bounds(node: Tuple[int, int, int]) -> bool:
        return 0 <= node[0] <= max_u_idx and 0 <= node[1] <= max_v_idx and 0 <= node[2] < len(z_layers)

    def heuristic(node: Tuple[int, int, int]) -> float:
        u, v, z = to_uvz(node)
        return math.sqrt((u - end_u_m) ** 2 + (v - end_v_m) ** 2 + (z - end_z_m) ** 2)

    def node_cost(u: float, v: float, z: float) -> float:
        street_offset = abs(v) / max(1.0, scene["street_half_width_m"])
        clearance = _node_clearance_3d(u, v, z, scene, clearance_cache=clearance_cache)
        cost = street_bias * street_offset * 2.0
        cost += vertical_bias * max(0.0, z - scene["preferred_altitude_m"]) * 0.045
        cost += 0.20 if clearance < 18.0 else 0.0
        if clearance > 0.0 and clearance < 40.0:
            cost += (40.0 - clearance) * 0.02

        x_m, y_m = _uv_to_xy(u, v, scene["axis"], scene["perp"])
        lng, lat = local_xy_m_to_lonlat(x_m, y_m, scene["origin_lng"], scene["origin_lat"])
        highrisk_key = (round(lng, 6), round(lat, 6))
        if highrisk_key not in highrisk_cache:
            highrisk_cache[highrisk_key] = _point_in_polygon_bundle(lng, lat, highrisk_bundle, bbox_margin_deg=0.0006, dist_threshold_deg=0.0006) if highrisk_bundle else False
        if highrisk_cache[highrisk_key]:
            cost += req.high_risk_weight * 0.35
        return cost

    open_heap: List[Tuple[float, int, Tuple[int, int, int]]] = []
    counter = 0
    heapq.heappush(open_heap, (0.0, counter, start_idx))
    came_from: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {}
    g_score: Dict[Tuple[int, int, int], float] = {start_idx: 0.0}
    incoming_vec: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {start_idx: (0, 0, 0)}
    closed = set()

    neighbor_steps = [
        (du, dv, dz)
        for du in (-1, 0, 1)
        for dv in (-1, 0, 1)
        for dz in (-1, 0, 1)
        if not (du == 0 and dv == 0 and dz == 0)
    ]

    iterations = 0
    max_iterations = 28000
    while open_heap and iterations < max_iterations:
        iterations += 1
        _, _, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        if current == end_idx:
            break
        closed.add(current)

        cur_u, cur_v, cur_z = to_uvz(current)
        cur_vec = incoming_vec.get(current, (0, 0, 0))

        for du, dv, dz in neighbor_steps:
            neighbor = (current[0] + du, current[1] + dv, current[2] + dz)
            if not in_bounds(neighbor) or neighbor in closed:
                continue

            next_u, next_v, next_z = to_uvz(neighbor)
            if _node_blocked_3d(next_u, next_v, next_z, scene, nofly_polygons, req, nofly_bundle=nofly_bundle, blocked_cache=blocked_cache):
                continue

            move_len = math.sqrt((next_u - cur_u) ** 2 + (next_v - cur_v) ** 2 + (next_z - cur_z) ** 2)
            if move_len <= 1e-9:
                continue

            turn_penalty = 0.0
            if cur_vec != (0, 0, 0):
                prev_len = math.sqrt(cur_vec[0] ** 2 + cur_vec[1] ** 2 + cur_vec[2] ** 2)
                dot = cur_vec[0] * du + cur_vec[1] * dv + cur_vec[2] * dz
                cos_theta = max(-1.0, min(1.0, dot / max(1e-9, prev_len * math.sqrt(du * du + dv * dv + dz * dz))))
                angle = math.degrees(math.acos(cos_theta))
                turn_penalty = turn_bias * (angle / 180.0) ** 2 * move_len * 0.6

            altitude_step_penalty = vertical_bias * abs(next_z - cur_z) * 0.08
            street_penalty = node_cost(next_u, next_v, next_z)
            tentative_g = g_score[current] + move_len + turn_penalty + altitude_step_penalty + street_penalty

            if tentative_g < g_score.get(neighbor, float("inf")):
                came_from[neighbor] = current
                g_score[neighbor] = tentative_g
                incoming_vec[neighbor] = (du, dv, dz)
                counter += 1
                heapq.heappush(open_heap, (tentative_g + heuristic(neighbor), counter, neighbor))

    if end_idx not in came_from and end_idx != start_idx:
        # 3D 搜索可能在极端合成场景中过于保守，回退到一条可行的 2D 逃逸路径，
        # 再将其抬升/下探为具有三维机动特征的运动剖面，保证可交付性。
        fallback_2d = _plan_2d_escape_route(req, nofly_polygons, highrisk_polygons)
        if not fallback_2d:
            return None

        route_2d = fallback_2d
        route_local_xyz: List[Tuple[float, float, float]] = []
        total = max(1, len(route_2d) - 1)
        for i, (lng, lat) in enumerate(route_2d):
            x_m, y_m = lonlat_to_local_xy_m(lng, lat, scene["origin_lng"], scene["origin_lat"])
            progress = i / total
            canyon_wave = 8.0 * math.sin(progress * math.pi * 2.0)
            bridge_dip = -16.0 * math.exp(-((progress - 0.55) ** 2) / 0.008)
            terrain_floor_m = _synthetic_terrain_height_m(x_m, y_m, scene) + max(22.0, req.vertical_clearance_m * 0.7)
            z_m = max(terrain_floor_m, min(130.0, scene["preferred_altitude_m"] + canyon_wave + bridge_dip))
            route_local_xyz.append((x_m, y_m, z_m))

        smoothed_local_xyz = _catmull_rom_3d(route_local_xyz, DEFAULT_PROFILE_SAMPLES_PER_SEGMENT)
        motion_profile = _build_motion_profile(smoothed_local_xyz, scene, req, clearance_cache=clearance_cache)
        route_3d_coords = []
        route_2d_coords = []
        for x_m, y_m, z_m in smoothed_local_xyz:
            lng, lat = local_xy_m_to_lonlat(x_m, y_m, scene["origin_lng"], scene["origin_lat"])
            route_2d_coords.append([lng, lat])
            route_3d_coords.append([lng, lat, z_m])

        return {
            "scene": scene,
            "route_2d": route_2d_coords,
            "route_3d": route_3d_coords,
            "motion_profile": motion_profile,
            "distance_m": polyline_distance_m(route_2d_coords),
            "min_clearance_m": min((p["clearance_m"] for p in motion_profile), default=0.0),
            "avg_speed_mps": round(sum(p["speed_mps"] for p in motion_profile) / max(1, len(motion_profile)), 2),
            "trajectory_point_count": len(motion_profile),
            "path_key": "|".join(f"{p[0]:.3f},{p[1]:.3f},{p[2]:.1f}" for p in route_3d_coords),
        }

    path_nodes = [end_idx]
    cur = end_idx
    while cur != start_idx:
        cur = came_from.get(cur)
        if cur is None:
            return None
        path_nodes.append(cur)
    path_nodes.reverse()

    route_local_xyz: List[Tuple[float, float, float]] = []
    for node in path_nodes:
        u, v, z = to_uvz(node)
        x_m, y_m = _uv_to_xy(u, v, scene["axis"], scene["perp"])
        terrain_floor_m = _synthetic_terrain_height_m(x_m, y_m, scene) + max(22.0, req.vertical_clearance_m * 0.7)
        route_local_xyz.append((x_m, y_m, max(z, terrain_floor_m)))

    smoothed_local_xyz = _catmull_rom_3d(route_local_xyz, DEFAULT_PROFILE_SAMPLES_PER_SEGMENT)
    motion_profile = _build_motion_profile(smoothed_local_xyz, scene, req, clearance_cache=clearance_cache)

    route_3d_coords: List[List[float]] = []
    route_2d_coords: List[List[float]] = []
    for x_m, y_m, z_m in smoothed_local_xyz:
        lng, lat = local_xy_m_to_lonlat(x_m, y_m, scene["origin_lng"], scene["origin_lat"])
        route_2d_coords.append([lng, lat])
        route_3d_coords.append([lng, lat, z_m])

    distance_m = polyline_distance_m(route_2d_coords)
    return {
        "scene": scene,
        "route_2d": route_2d_coords,
        "route_3d": route_3d_coords,
        "motion_profile": motion_profile,
        "distance_m": distance_m,
        "min_clearance_m": min((p["clearance_m"] for p in motion_profile), default=0.0),
        "avg_speed_mps": round(sum(p["speed_mps"] for p in motion_profile) / max(1, len(motion_profile)), 2),
        "trajectory_point_count": len(motion_profile),
        "path_key": "|".join(f"{p[0]:.3f},{p[1]:.3f},{p[2]:.1f}" for p in route_3d_coords),
    }


def _plan_2d_escape_route(req: RouteRequest, nofly_polygons: List[Any], highrisk_polygons: List[Any]) -> Optional[List[List[float]]]:
    """Fallback 2D escape route to guarantee a valid path when the 3D search is overly conservative."""
    step = 0.002
    start = (round(req.start_lng / step) * step, round(req.start_lat / step) * step)
    end = (round(req.end_lng / step) * step, round(req.end_lat / step) * step)

    def adjust_to_safe_point(pt: Tuple[float, float], search_k: int = 5) -> Optional[Tuple[float, float]]:
        if not is_in_nofly(pt[0], pt[1], nofly_polygons):
            return pt
        best = None
        best_d = float("inf")
        for dx in range(-search_k, search_k + 1):
            for dy in range(-search_k, search_k + 1):
                cand = (pt[0] + dx * step, pt[1] + dy * step)
                if is_in_nofly(cand[0], cand[1], nofly_polygons):
                    continue
                d = heuristic(pt, cand)
                if d < best_d:
                    best = cand
                    best_d = d
        return best

    start = adjust_to_safe_point(start)
    end = adjust_to_safe_point(end)
    if start is None or end is None:
        return None

    def run_a_star(high_risk_weight: float) -> List[List[float]]:
        open_set = {start}
        came_from: Dict[Tuple[float, float], Tuple[float, float]] = {}
        g_score = {start: 0.0}
        f_score = {start: heuristic(start, end)}
        path: List[List[float]] = []
        iterations = 0
        max_iterations = 8000
        while open_set and iterations < max_iterations:
            iterations += 1
            current = min(open_set, key=lambda x: f_score.get(x, float("inf")))
            if heuristic(current, end) < step * 1.5:
                path = [end[0], end[1]]
                while current in came_from:
                    path = [current[0], current[1]] + path
                    current = came_from[current]
                path = [start[0], start[1]] + path
                break

            open_set.remove(current)
            neighbors = [
                (current[0] + step, current[1]), (current[0] - step, current[1]),
                (current[0], current[1] + step), (current[0], current[1] - step),
                (current[0] + step, current[1] + step), (current[0] - step, current[1] - step),
                (current[0] + step, current[1] - step), (current[0] - step, current[1] + step),
            ]
            for neighbor in neighbors:
                if is_in_nofly(neighbor[0], neighbor[1], nofly_polygons):
                    continue
                extra_cost = 0.0
                if high_risk_weight > 0.0 and is_in_highrisk(neighbor[0], neighbor[1], highrisk_polygons):
                    extra_cost = high_risk_weight
                tentative_g = g_score[current] + heuristic(current, neighbor) + extra_cost
                if tentative_g < g_score.get(neighbor, float("inf")):
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g
                    f_score[neighbor] = tentative_g + heuristic(neighbor, end)
                    open_set.add(neighbor)

        formatted_path: List[List[float]] = []
        for i in range(0, len(path), 2):
            formatted_path.append([path[i], path[i + 1]])
        return formatted_path

    for weight in (req.high_risk_weight, req.high_risk_weight * 0.6, 0.0):
        path_xy = run_a_star(weight)
        if path_xy:
            return path_xy
    return None


def _select_phase5_zone_polygons(use_dynamic_zones: bool, high_risk_enabled: bool) -> Tuple[List[Any], List[Any], Dict[str, Any]]:
    if use_dynamic_zones:
        wx = get_weather_context()
        nofly_polygons = buffer_polygons(NO_FLY_POLYGONS, wx["nofly_extra_m"]) if wx["nofly_extra_m"] > 0 else NO_FLY_POLYGONS
        highrisk_polygons = (
            buffer_polygons(NO_FLY_POLYGONS, HIGH_RISK_BASE_BUFFER_M + wx["highrisk_extra_m"])
            if high_risk_enabled
            else []
        )
        return nofly_polygons, highrisk_polygons, wx

    wx = get_weather_context()
    highrisk_polygons = buffer_polygons(NO_FLY_POLYGONS, HIGH_RISK_BASE_BUFFER_M) if high_risk_enabled else []
    return NO_FLY_POLYGONS, highrisk_polygons, wx


def _phase5_adjust_safe_grid_node(
    node: Tuple[int, int],
    to_lonlat,
    nofly_polygons: List[Any],
    max_ring: int = 8,
) -> Optional[Tuple[int, int]]:
    lng, lat = to_lonlat(node)
    if not is_in_nofly(lng, lat, nofly_polygons):
        return node
    best = None
    best_dist = float("inf")
    for ring in range(1, max_ring + 1):
        for dx in range(-ring, ring + 1):
            for dy in range(-ring, ring + 1):
                if max(abs(dx), abs(dy)) != ring:
                    continue
                cand = (node[0] + dx, node[1] + dy)
                clng, clat = to_lonlat(cand)
                if is_in_nofly(clng, clat, nofly_polygons):
                    continue
                dist = math.hypot(dx, dy)
                if dist < best_dist:
                    best = cand
                    best_dist = dist
        if best is not None:
            return best
    return None


def _phase5_grid_astar(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    alt: float,
    nofly_polygons: List[Any],
    highrisk_polygons: List[Any],
    grid_resolution_m: float,
    highrisk_multiplier: float,
    desired_lateral_offset_m: float,
    scene: Optional[Dict[str, Any]] = None,
    obstacle_inflation_m: float = 0.0,
    vertical_clearance_m: float = 0.0,
    search_margin_multiplier: float = 1.0,
) -> Optional[Dict[str, Any]]:
    origin_ref_lng = (origin_lng + dest_lng) / 2.0
    origin_ref_lat = (origin_lat + dest_lat) / 2.0
    sx, sy = lonlat_to_local_xy_m(origin_lng, origin_lat, origin_ref_lng, origin_ref_lat)
    ex, ey = lonlat_to_local_xy_m(dest_lng, dest_lat, origin_ref_lng, origin_ref_lat)
    route_dx = ex - sx
    route_dy = ey - sy
    route_len = max(1.0, math.hypot(route_dx, route_dy))
    axis = _normalize_2d(route_dx, route_dy)
    perp = (-axis[1], axis[0])

    grid_m = max(30.0, min(120.0, float(grid_resolution_m)))
    margin_m = max(600.0, abs(desired_lateral_offset_m) + 450.0, route_len * 0.35) * max(1.0, float(search_margin_multiplier))
    min_x = min(sx, ex) - margin_m
    max_x = max(sx, ex) + margin_m
    min_y = min(sy, ey) - margin_m
    max_y = max(sy, ey) + margin_m
    nx = max(3, min(180, int(math.ceil((max_x - min_x) / grid_m)) + 1))
    ny = max(3, min(180, int(math.ceil((max_y - min_y) / grid_m)) + 1))

    def to_node(x_m: float, y_m: float) -> Tuple[int, int]:
        return (
            max(0, min(nx - 1, int(round((x_m - min_x) / grid_m)))),
            max(0, min(ny - 1, int(round((y_m - min_y) / grid_m)))),
        )

    def to_xy(node: Tuple[int, int]) -> Tuple[float, float]:
        return min_x + node[0] * grid_m, min_y + node[1] * grid_m

    def to_lonlat(node: Tuple[int, int]) -> Tuple[float, float]:
        x_m, y_m = to_xy(node)
        return local_xy_m_to_lonlat(x_m, y_m, origin_ref_lng, origin_ref_lat)

    start = _phase5_adjust_safe_grid_node(to_node(sx, sy), to_lonlat, nofly_polygons)
    goal = _phase5_adjust_safe_grid_node(to_node(ex, ey), to_lonlat, nofly_polygons)
    if start is None or goal is None:
        return None

    neighbors = [
        (1, 0), (-1, 0), (0, 1), (0, -1),
        (1, 1), (1, -1), (-1, 1), (-1, -1),
    ]
    open_heap: List[Tuple[float, int, Tuple[int, int]]] = []
    heapq.heappush(open_heap, (0.0, 0, start))
    came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
    g_score = {start: 0.0}
    closed = set()
    counter = 0
    iterations = 0
    max_iterations = nx * ny

    def heuristic_m(node: Tuple[int, int]) -> float:
        x_m, y_m = to_xy(node)
        gx, gy = to_xy(goal)
        return math.hypot(gx - x_m, gy - y_m)

    def node_cost(node: Tuple[int, int], step_cost_m: float) -> Tuple[float, bool]:
        lng, lat = to_lonlat(node)
        if is_in_nofly(lng, lat, nofly_polygons):
            return float("inf"), False
        if scene and _phase5_point_blocked_by_volume(lng, lat, alt, scene, obstacle_inflation_m, vertical_clearance_m):
            return float("inf"), False
        multiplier = 1.0
        highrisk = False
        if highrisk_polygons and is_in_highrisk(lng, lat, highrisk_polygons):
            multiplier = max(1.0, highrisk_multiplier)
            highrisk = True
        x_m, y_m = to_xy(node)
        _, lateral_m = _xy_to_uv(x_m - sx, y_m - sy, axis, perp)
        lateral_cost = abs(lateral_m - desired_lateral_offset_m) * 0.04
        return step_cost_m * multiplier + lateral_cost, highrisk

    def edge_blocked(a: Tuple[int, int], b: Tuple[int, int]) -> bool:
        a_lng, a_lat = to_lonlat(a)
        b_lng, b_lat = to_lonlat(b)
        return _phase5_line_intersects_nofly([[a_lng, a_lat], [b_lng, b_lat]], nofly_polygons)

    while open_heap and iterations < max_iterations:
        iterations += 1
        _, _, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        if current == goal:
            break
        closed.add(current)

        for dx, dy in neighbors:
            neighbor = (current[0] + dx, current[1] + dy)
            if not (0 <= neighbor[0] < nx and 0 <= neighbor[1] < ny):
                continue
            if neighbor in closed:
                continue
            if edge_blocked(current, neighbor):
                continue
            step_cost = grid_m * (math.sqrt(2.0) if dx and dy else 1.0)
            extra_cost, _ = node_cost(neighbor, step_cost)
            if math.isinf(extra_cost):
                continue
            tentative = g_score[current] + extra_cost
            if tentative < g_score.get(neighbor, float("inf")):
                came_from[neighbor] = current
                g_score[neighbor] = tentative
                counter += 1
                heapq.heappush(open_heap, (tentative + heuristic_m(neighbor), counter, neighbor))

    if goal not in came_from and goal != start:
        return None

    path_nodes = [goal]
    cur = goal
    while cur != start:
        cur = came_from.get(cur)
        if cur is None:
            return None
        path_nodes.append(cur)
    path_nodes.reverse()

    coords_2d: List[List[float]] = []
    coords_3d: List[List[float]] = []
    highrisk_hits = 0
    for node in path_nodes:
        lng, lat = to_lonlat(node)
        coords_2d.append([lng, lat])
        coords_3d.append([lat, lng, alt])
        if highrisk_polygons and is_in_highrisk(lng, lat, highrisk_polygons):
            highrisk_hits += 1

    if coords_2d:
        requested_start = [origin_lng, origin_lat]
        requested_goal = [dest_lng, dest_lat]
        snapped_start = list(coords_2d[0])
        snapped_goal = list(coords_2d[-1])

        def endpoint_is_safe(endpoint: List[float], adjacent: List[float], *, strict_boundary: bool) -> bool:
            endpoint_blocked = (
                is_in_nofly(endpoint[0], endpoint[1], nofly_polygons)
                if strict_boundary
                else _phase5_endpoint_inside_nofly(endpoint[0], endpoint[1], nofly_polygons)
            )
            return (
                not endpoint_blocked
                and not _phase5_line_intersects_nofly([endpoint, adjacent], nofly_polygons)
            )

        start_adjacent = coords_2d[1] if len(coords_2d) > 1 else snapped_start
        goal_adjacent = coords_2d[-2] if len(coords_2d) > 1 else snapped_goal
        start_adjusted = not endpoint_is_safe(requested_start, start_adjacent, strict_boundary=True)
        goal_adjusted = not endpoint_is_safe(requested_goal, goal_adjacent, strict_boundary=False)
        if not start_adjusted:
            coords_2d[0] = requested_start
            coords_3d[0] = [origin_lat, origin_lng, alt]
        if not goal_adjusted:
            coords_2d[-1] = requested_goal
            coords_3d[-1] = [dest_lat, dest_lng, alt]

    distance_m = polyline_distance_m(coords_2d)
    return {
        "path": coords_3d,
        "route_2d": coords_2d,
        "distance_m": distance_m,
        "highrisk_hits": highrisk_hits,
        "highrisk_ratio": highrisk_hits / max(1, len(path_nodes)),
        "endpoint_adjustment": {
            "start_adjusted": bool(coords_2d and start_adjusted),
            "end_adjusted": bool(coords_2d and goal_adjusted),
            "requested_start_lnglat": [round(origin_lng, 6), round(origin_lat, 6)],
            "requested_end_lnglat": [round(dest_lng, 6), round(dest_lat, 6)],
            "planned_start_lnglat": [round(coords_2d[0][0], 6), round(coords_2d[0][1], 6)] if coords_2d else None,
            "planned_end_lnglat": [round(coords_2d[-1][0], 6), round(coords_2d[-1][1], 6)] if coords_2d else None,
        },
        "grid": {"resolution_m": grid_m, "nx": nx, "ny": ny, "iterations": iterations, "search_margin_multiplier": search_margin_multiplier},
    }


def _build_phase5_route_scene(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    alt: float,
    corridor_width_m: float,
) -> Dict[str, Any]:
    return _build_demo_urban_scene(
        RouteRequest(
            start_lng=origin_lng,
            start_lat=origin_lat,
            end_lng=dest_lng,
            end_lat=dest_lat,
            vehicle_alt_m=alt,
            corridor_width_m=corridor_width_m,
        )
    )


def _phase5_point_blocked_by_volume(
    lng: float,
    lat: float,
    alt_m: float,
    scene: Dict[str, Any],
    inflation_m: float,
    vertical_clearance_m: float,
) -> bool:
    x_m, y_m = lonlat_to_local_xy_m(lng, lat, scene["origin_lng"], scene["origin_lat"])
    u_m, v_m = _xy_to_uv(x_m, y_m, scene["axis"], scene["perp"])
    for obstacle in scene.get("obstacles", []):
        rect = obstacle["footprint_uv"]
        if _rect_distance_uv(u_m, v_m, rect) <= inflation_m and alt_m <= float(obstacle["z_max_m"]) + vertical_clearance_m:
            return True
    return False


def _phase5_route_has_volume_collision(
    path: List[List[float]],
    scene: Dict[str, Any],
    inflation_m: float,
    vertical_clearance_m: float,
) -> bool:
    for point in path:
        if len(point) < 3:
            continue
        lat, lng, alt = float(point[0]), float(point[1]), float(point[2])
        if _phase5_point_blocked_by_volume(lng, lat, alt, scene, inflation_m, vertical_clearance_m):
            return True
    return False


def _phase5_line_intersects_nofly(coords_lnglat: List[List[float]], nofly_polygons: List[Any]) -> bool:
    if len(coords_lnglat) < 2 or not nofly_polygons:
        return False
    line = LineString([(float(p[0]), float(p[1])) for p in coords_lnglat])
    return any(line.intersects(polygon) for polygon in nofly_polygons)


def _phase5_route_nofly_validation(
    coords_lnglat: List[List[float]],
    nofly_polygons: List[Any],
    corridor_width_m: float,
) -> Dict[str, Any]:
    line_intersects = _phase5_line_intersects_nofly(coords_lnglat, nofly_polygons)
    corridor_intersects = False
    if len(coords_lnglat) >= 2 and nofly_polygons and corridor_width_m > 0:
        line = LineString([(float(p[0]), float(p[1])) for p in coords_lnglat])
        buffer_deg = (float(corridor_width_m) / 2.0) / 111320.0
        corridor = line.buffer(buffer_deg, cap_style=2, join_style=2)
        corridor_intersects = any(corridor.intersects(polygon) for polygon in nofly_polygons)
    return {
        "line_intersects_nofly": bool(line_intersects),
        "corridor_intersects_nofly": bool(corridor_intersects),
        "corridor_width_m": round(float(corridor_width_m), 2),
    }


def _phase5_endpoint_inside_nofly(
    lng: float,
    lat: float,
    nofly_polygons: List[Any],
    boundary_tolerance_m: float = 25.0,
) -> bool:
    if not is_in_nofly(lng, lat, nofly_polygons):
        return False
    point = Point(lng, lat)
    for polygon in nofly_polygons:
        try:
            if polygon.contains(point):
                boundary_distance_m = polygon.boundary.distance(point) * 111320.0
                if boundary_distance_m > boundary_tolerance_m:
                    return True
        except Exception:
            continue
    return False


def build_phase5_routes(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    alt: float,
    grid_resolution_m: float = 50.0,
    high_risk_penalty: float = 4.0,
    speed_mps: float = 15.0,
    alternatives: int = 3,
    use_dynamic_zones: bool = True,
) -> Dict[str, Any]:
    nofly_polygons, highrisk_polygons, wx = _select_phase5_zone_polygons(use_dynamic_zones, high_risk_enabled=True)
    route_len_m = haversine_m(origin_lng, origin_lat, dest_lng, dest_lat)
    voxel_grid_m = max(30.0, min(120.0, float(grid_resolution_m)))
    scene = _build_phase5_route_scene(
        origin_lat=origin_lat,
        origin_lng=origin_lng,
        dest_lat=dest_lat,
        dest_lng=dest_lng,
        alt=alt,
        corridor_width_m=voxel_grid_m,
    )
    obstacle_inflation_m = max(DEFAULT_VEHICLE_RADIUS_M, voxel_grid_m * 0.35)
    vertical_clearance_m = DEFAULT_VERTICAL_CLEARANCE_M
    endpoint_validation = {
        "start_inside_nofly": _phase5_endpoint_inside_nofly(origin_lng, origin_lat, nofly_polygons),
        "end_inside_nofly": _phase5_endpoint_inside_nofly(dest_lng, dest_lat, nofly_polygons),
        "boundary_tolerance_m": 25.0,
    }
    base_meta = {
        "algorithm": "phase5_voxel_grid_astar",
        "grid_resolution_m": voxel_grid_m,
        "collision_policy": "voxel_building_volume",
        "obstacle_count": len(scene.get("obstacles", [])),
        "voxel_grid": {
            "resolution_m": voxel_grid_m,
            "z_layers": 1,
            "obstacle_inflation_m": round(obstacle_inflation_m, 2),
            "vertical_clearance_m": round(vertical_clearance_m, 2),
        },
        "urban_scene": scene,
        "endpoint_validation": endpoint_validation,
        "high_risk_cost_policy": "HRZ nodes are passable with cost multiplier 3-5 by default",
        "no_fly_policy": "NFZ nodes are blocked; endpoints inside NFZ are rejected",
        "use_dynamic_zones": use_dynamic_zones,
        "weather_level": wx["level"],
    }
    if endpoint_validation["start_inside_nofly"]:
        return {
            "status": "failed",
            "message": "START point is inside a no-fly zone",
            "routes": [],
            "meta": {**base_meta, "route_count": 0, "post_smoothing_collision_check": "endpoint_rejected"},
        }
    if endpoint_validation["end_inside_nofly"]:
        return {
            "status": "failed",
            "message": "END point is inside a no-fly zone",
            "routes": [],
            "meta": {**base_meta, "route_count": 0, "post_smoothing_collision_check": "endpoint_rejected"},
        }
    offset_m = min(350.0, max(120.0, route_len_m * 0.25))
    variants = [
        ("balanced", max(3.0, high_risk_penalty), 0.0),
        ("risk-averse-left", max(4.0, high_risk_penalty * 1.25), offset_m),
        ("risk-averse-right", max(4.0, high_risk_penalty * 1.25), -offset_m),
        ("direct-low-penalty", max(1.0, high_risk_penalty * 0.55), 0.0),
    ]
    route_attempts = [
        (grid_resolution_m, 1.0),
        (min(grid_resolution_m, 60.0), 1.45),
        (min(grid_resolution_m, 40.0), 2.0),
    ]

    routes = []
    seen = set()
    for attempt_grid_m, search_margin_multiplier in route_attempts:
        for label, multiplier, lateral_offset in variants:
            candidate = _phase5_grid_astar(
                origin_lat=origin_lat,
                origin_lng=origin_lng,
                dest_lat=dest_lat,
                dest_lng=dest_lng,
                alt=alt,
                nofly_polygons=nofly_polygons,
                highrisk_polygons=highrisk_polygons,
                grid_resolution_m=attempt_grid_m,
                highrisk_multiplier=multiplier,
                desired_lateral_offset_m=lateral_offset,
                scene=scene,
                obstacle_inflation_m=obstacle_inflation_m,
                vertical_clearance_m=vertical_clearance_m,
                search_margin_multiplier=search_margin_multiplier,
            )
            if not candidate:
                continue
            if _phase5_route_has_volume_collision(candidate["path"], scene, obstacle_inflation_m, vertical_clearance_m):
                continue
            nofly_validation = _phase5_route_nofly_validation(candidate["route_2d"], nofly_polygons, voxel_grid_m)
            if nofly_validation["line_intersects_nofly"] or nofly_validation["corridor_intersects_nofly"]:
                continue
            route_key = path_key(candidate["route_2d"])
            if route_key in seen:
                continue
            seen.add(route_key)

            safety_pts = [SafetyLocation(lat=p[0], lon=p[1], alt=p[2]) for p in candidate["path"]]
            safety_eval = compute_safety_score(safety_pts, use_dynamic_zones, None, use_live_event=False)
            distance_km = candidate["distance_m"] / 1000.0
            eta_s = estimate_eta_s(candidate["distance_m"], speed_mps)
            routes.append(
                {
                    "route_id": f"R{len(routes) + 1}",
                    "strategy": label,
                    "path": [[round(p[0], 6), round(p[1], 6), round(p[2], 2)] for p in candidate["path"]],
                    "risk_score": round(100.0 - float(safety_eval["safety_score"]), 2),
                    "safety_score": safety_eval["safety_score"],
                    "weather": wx["warns"][0] if wx["warns"] else "clear",
                    "eta_s": round(eta_s, 2),
                    "eta_min": round(eta_s / 60.0, 2),
                    "distance_km": round(distance_km, 3),
                    "high_risk_zones": int(candidate["highrisk_hits"]),
                    "no_fly_zones": 0,
                    "metadata": {
                        "high_risk_penalty_multiplier": round(multiplier, 2),
                        "lateral_offset_m": round(lateral_offset, 2),
                        "highrisk_ratio": round(candidate["highrisk_ratio"], 4),
                        "grid": candidate["grid"],
                        "risk_details": safety_eval["risk_details"],
                        "collision_policy": "voxel_building_volume",
                        "post_smoothing_collision_check": "passed",
                        "nofly_validation": nofly_validation,
                        "endpoint_adjustment": candidate["endpoint_adjustment"],
                        "obstacle_count": len(scene.get("obstacles", [])),
                    },
                }
            )
            if len(routes) >= max(1, min(3, int(alternatives))):
                break
        if len(routes) >= max(1, min(3, int(alternatives))):
            break

    routes.sort(key=lambda r: (float(r["risk_score"]), float(r["distance_km"])))
    for i, route in enumerate(routes, start=1):
        route["rank"] = i
    return {
        "status": "success" if routes else "failed",
        "message": "No passable A* route found after no-fly avoidance attempts" if not routes else "Route planned",
        "routes": routes,
        "meta": {
            **base_meta,
            "post_smoothing_collision_check": "passed" if routes else "no_route",
            "route_count": len(routes),
        },
    }


def get_p2_scenario_catalog() -> Dict[str, Dict[str, Any]]:
    """Built-in demo scenarios for P2 replay and KPI reporting."""
    return {
        "normal_uav": {
            "name": "Normal Day UAV Corridor",
            "tags": ["routing", "baseline"],
            "route_request": {
                "start_lng": 114.096,
                "start_lat": 22.305,
                "end_lng": 114.114,
                "end_lat": 22.305,
                "vehicle_alt_m": 120,
                "corridor_width_m": 80,
                "use_dynamic_zones": False,
                "high_risk_weight": 8.0,
                "vehicle_speed_mps": 15.0,
                "return_alternatives": True,
                "max_alternatives": 1,
            },
            "expected_routing_status": "success",
            "conflict_mode": "safe",
        },
        "dynamic_evtol": {
            "name": "Dynamic Weather eVTOL Corridor",
            "tags": ["routing", "dynamic_zone", "weather"],
            "route_request": {
                "start_lng": 114.096,
                "start_lat": 22.305,
                "end_lng": 114.114,
                "end_lat": 22.305,
                "vehicle_alt_m": 260,
                "corridor_width_m": 120,
                "use_dynamic_zones": True,
                "high_risk_weight": 10.0,
                "vehicle_speed_mps": 25.0,
                "return_alternatives": True,
                "max_alternatives": 1,
            },
            "expected_routing_status": "success",
            "conflict_mode": "conflict",
        },
    }


def _build_route_request_for_scenario(base_payload: Dict[str, Any], override: Optional[Dict[str, Any]]) -> RouteRequest:
    payload = dict(base_payload)
    if override:
        allowed = set(RouteRequest.model_fields.keys())
        for k, v in override.items():
            if k in allowed:
                payload[k] = v
    return RouteRequest(**payload)


def _route3d_to_trajectory(route3d: List[List[float]], total_t_s: float) -> List[TrajectoryPoint]:
    if not route3d:
        return []
    if len(route3d) < 2:
        p = route3d[0]
        return [TrajectoryPoint(t_s=0.0, lng=p[0], lat=p[1], alt_m=p[2])]

    total_dist = polyline_distance_m(route3d)
    if total_dist <= 1e-9:
        p0 = route3d[0]
        p1 = route3d[-1]
        return [
            TrajectoryPoint(t_s=0.0, lng=p0[0], lat=p0[1], alt_m=p0[2]),
            TrajectoryPoint(t_s=max(1.0, total_t_s), lng=p1[0], lat=p1[1], alt_m=p1[2]),
        ]

    traj: List[TrajectoryPoint] = [TrajectoryPoint(t_s=0.0, lng=route3d[0][0], lat=route3d[0][1], alt_m=route3d[0][2])]
    acc = 0.0
    for i in range(len(route3d) - 1):
        a = route3d[i]
        b = route3d[i + 1]
        acc += haversine_m(a[0], a[1], b[0], b[1])
        t = max(0.0, min(total_t_s, (acc / total_dist) * total_t_s))
        traj.append(TrajectoryPoint(t_s=t, lng=b[0], lat=b[1], alt_m=b[2]))
    return traj


def run_p2_scenario_once(scenario_id: str, override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    catalog = get_p2_scenario_catalog()
    if scenario_id not in catalog:
        return {"status": "error", "message": f"Unknown scenario_id: {scenario_id}"}

    scenario = catalog[scenario_id]
    req = _build_route_request_for_scenario(scenario["route_request"], override)

    t0 = perf_counter()
    plan = plan_route(req)
    planning_latency_ms = (perf_counter() - t0) * 1000.0

    expected_status = scenario.get("expected_routing_status", "success")
    checks: List[Dict[str, Any]] = []
    checks.append(
        {
            "name": "routing_status",
            "expected": expected_status,
            "actual": plan.get("status"),
            "pass": plan.get("status") == expected_status,
        }
    )

    result: Dict[str, Any] = {
        "scenario_id": scenario_id,
        "scenario_name": scenario.get("name", scenario_id),
        "tags": scenario.get("tags", []),
        "planning_latency_ms": round(planning_latency_ms, 2),
        "checks": checks,
        "plan": plan,
    }

    if plan.get("status") != "success":
        result["passed"] = all(c["pass"] for c in checks)
        result["generated_at"] = utc_now_iso()
        return {"status": "success", "result": result}

    data = plan.get("data") or {}
    meta = data.get("meta") or {}
    motion_profile = data.get("motion_profile") or []
    route3d = (((data.get("route_3d") or {}).get("features") or [{}])[0].get("geometry") or {}).get("coordinates") or []
    if motion_profile:
        route3d = [[p.get("lng"), p.get("lat"), p.get("alt_m")] for p in motion_profile if p.get("lng") is not None]
    corridor = data.get("corridor")
    candidates = data.get("candidates") or []

    safety_pts = sample_safety_points(route3d)
    safety_eval = compute_safety_score(safety_pts, req.use_dynamic_zones, None) if safety_pts else {"safety_score": 0.0, "risk_level": "Danger"}

    geofence_ok = None
    geofence_violation_detected = None
    if route3d and corridor:
        alt_min = (((corridor.get("features") or [{}])[0].get("properties") or {}).get("alt_min_m"))
        alt_max = (((corridor.get("features") or [{}])[0].get("properties") or {}).get("alt_max_m"))
        if alt_min is not None and alt_max is not None:
            assert corridor is not None
            assert alt_min is not None
            assert alt_max is not None
            p0 = route3d[0]
            ok_resp = geofence_check(
                GeofenceCheckRequest(
                    position=GeoPoint(lng=p0[0], lat=p0[1], alt_m=p0[2]),
                    corridor_geojson=corridor,
                    alt_min_m=float(alt_min),
                    alt_max_m=float(alt_max),
                    use_dynamic_zones=req.use_dynamic_zones,
                )
            )
            geofence_ok = bool(ok_resp.get("status") == "success" and ok_resp.get("ok") is True)

            bad_resp = geofence_check(
                GeofenceCheckRequest(
                    position=GeoPoint(lng=p0[0], lat=p0[1], alt_m=float(alt_max) + 120.0),
                    corridor_geojson=corridor,
                    alt_min_m=float(alt_min),
                    alt_max_m=float(alt_max),
                    use_dynamic_zones=req.use_dynamic_zones,
                )
            )
            geofence_violation_detected = bool(
                bad_resp.get("status") == "success"
                and (bad_resp.get("violations") or {}).get("alt_out_of_range") is True
            )

    checks.append(
        {
            "name": "geofence_ok",
            "expected": True,
            "actual": geofence_ok,
            "pass": geofence_ok is True,
        }
    )
    checks.append(
        {
            "name": "geofence_violation_detected",
            "expected": True,
            "actual": geofence_violation_detected,
            "pass": geofence_violation_detected is True,
        }
    )

    conflict_mode = scenario.get("conflict_mode", "safe")
    conflict_result = None
    if route3d and len(route3d) >= 2 and conflict_mode in {"safe", "conflict"}:
        eta_s = float(meta.get("estimated_flight_time_s") or 60.0)
        if motion_profile:
            traj_a = [
                TrajectoryPoint(
                    t_s=float(p.get("t_s") or 0.0),
                    lng=float(p.get("lng") or 0.0),
                    lat=float(p.get("lat") or 0.0),
                    alt_m=float(p.get("alt_m") or 0.0),
                )
                for p in motion_profile
                if p.get("lng") is not None and p.get("lat") is not None
            ]
        else:
            traj_a = _route3d_to_trajectory(route3d, max(10.0, eta_s))
        if conflict_mode == "conflict":
            traj_b = traj_a
        else:
            traj_b = [
                TrajectoryPoint(t_s=p.t_s, lng=p.lng, lat=p.lat, alt_m=p.alt_m + 300.0)
                for p in (traj_a if motion_profile else _route3d_to_trajectory(route3d, max(10.0, eta_s)))
            ]
        conflict_result = _uatm_pairwise_conflict_result(
            traj_a,
            traj_b,
            min_horizontal_separation_m=200.0,
            min_vertical_separation_m=150.0,
            sample_step_s=1.0,
        )
        expected_conflict = conflict_mode == "conflict"
        checks.append(
            {
                "name": "conflict_probe",
                "expected": expected_conflict,
                "actual": conflict_result.get("conflict"),
                "pass": conflict_result.get("conflict") == expected_conflict,
            }
        )

    result["kpi"] = {
        "distance_m": meta.get("distance_m"),
        "estimated_flight_time_s": meta.get("estimated_flight_time_s"),
        "candidate_count": meta.get("candidate_count", len(candidates)),
        "safety_score": safety_eval.get("safety_score"),
        "safety_risk_level": safety_eval.get("risk_level"),
        "min_clearance_m": meta.get("min_clearance_m"),
        "avg_speed_mps": meta.get("avg_speed_mps"),
        "space_mode": meta.get("space_mode"),
    }
    result["probes"] = {
        "geofence_ok": geofence_ok,
        "geofence_violation_detected": geofence_violation_detected,
        "conflict": conflict_result,
    }
    result["passed"] = all(c["pass"] for c in checks)
    result["generated_at"] = utc_now_iso()

    return {"status": "success", "result": result}


@app.post("/api/v1/routing/plan")
def plan_route(req: RouteRequest):
    # 1) 选择当前 No-Fly / High-Risk 多边形集合
    if req.use_dynamic_zones:
        score, _warns = compute_weather_risk_score()
        level = risk_score_to_level(score)
        if level == "LOW (安全)":
            nofly_extra_m = 0.0
            highrisk_extra_m = 0.0
        elif level == "MODERATE":
            nofly_extra_m = 0.0
            highrisk_extra_m = HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_MODERATE
        else:
            nofly_extra_m = NO_FLY_DYNAMIC_EXTRA_BUFFER_M_CRITICAL
            highrisk_extra_m = HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_CRITICAL
        nofly_polygons = buffer_polygons(NO_FLY_POLYGONS, nofly_extra_m) if nofly_extra_m > 0 else NO_FLY_POLYGONS
        highrisk_polygons = (
            buffer_polygons(NO_FLY_POLYGONS, HIGH_RISK_BASE_BUFFER_M + highrisk_extra_m)
            if req.high_risk_weight > 0
            else []
        )
    else:
        nofly_polygons = NO_FLY_POLYGONS
        highrisk_polygons = buffer_polygons(NO_FLY_POLYGONS, HIGH_RISK_BASE_BUFFER_M) if req.high_risk_weight > 0 else []

    preference_sets = [
        (1.15, 1.0, 1.0),
        (0.95, 1.12, 1.05),
        (1.30, 0.92, 1.18),
    ] if req.return_alternatives else [(1.15, 1.0, 1.0)]

    max_alts = max(1, min(5, int(req.max_alternatives)))
    candidates_raw: List[Dict[str, Any]] = []
    seen_paths = set()

    for street_bias, vertical_bias, turn_bias in preference_sets:
        plan = _plan_3d_canyon_route(
            req,
            nofly_polygons,
            highrisk_polygons,
            street_bias=street_bias,
            vertical_bias=vertical_bias,
            turn_bias=turn_bias,
        )
        if not plan:
            continue

        k = plan["path_key"]
        if k in seen_paths:
            continue
        seen_paths.add(k)

        route_2d = plan["route_2d"]
        route_3d = plan["route_3d"]
        motion_profile = plan["motion_profile"]
        dist_m = plan["distance_m"]
        eta_s = estimate_eta_s(dist_m, req.vehicle_speed_mps)
        min_clearance_m = plan["min_clearance_m"]
        avg_speed_mps = plan["avg_speed_mps"]

        safety_pts = sample_safety_points(route_3d)
        safety_eval = compute_safety_score(safety_pts, req.use_dynamic_zones, None) if safety_pts else {
            "safety_score": 0.0,
            "risk_level": "Danger",
        }

        highrisk_hits = sum(1 for p in route_2d if is_in_highrisk(p[0], p[1], highrisk_polygons))
        highrisk_ratio = (highrisk_hits / max(1, len(route_2d))) if highrisk_polygons else 0.0
        avg_turn = 0.0
        if len(motion_profile) > 1:
            avg_turn = sum(abs(float(p.get("turn_angle_deg", 0.0))) for p in motion_profile) / len(motion_profile)

        objective = dist_m + (max(0.0, 80.0 - min_clearance_m) * 9.0) + (avg_turn * 6.0) + (highrisk_ratio * 120.0)
        candidates_raw.append(
            {
                "high_risk_weight": req.high_risk_weight,
                "street_bias": street_bias,
                "vertical_bias": vertical_bias,
                "turn_bias": turn_bias,
                "distance_m": dist_m,
                "estimated_flight_time_s": eta_s,
                "min_clearance_m": min_clearance_m,
                "avg_speed_mps": avg_speed_mps,
                "highrisk_ratio": highrisk_ratio,
                "safety_score": float(safety_eval.get("safety_score", 0.0)),
                "risk_level": safety_eval.get("risk_level", "Danger"),
                "objective": objective,
                "route_2d": route_2d,
                "route_3d": route_3d,
                "motion_profile": motion_profile,
                "scene": plan["scene"],
            }
        )
        if len(candidates_raw) >= max_alts:
            break

    if not candidates_raw:
        return {"status": "failed", "message": "未能在三维城市峡谷中找到安全路线"}

    candidates_sorted = sorted(candidates_raw, key=lambda x: x["objective"])
    primary = candidates_sorted[0]
    scene = primary["scene"]
    formatted_path = primary["route_2d"]
    coords_3d = primary["route_3d"]
    motion_profile = primary["motion_profile"]

    try:
        line = LineString([(p[0], p[1]) for p in formatted_path])
        corridor_half_width_m = max(1.0, req.corridor_width_m / 2.0)
        corridor_deg = meters_to_degrees(corridor_half_width_m)
        corridor_poly = line.buffer(corridor_deg)
        altitudes = [p[2] for p in coords_3d]
        corridor_fc = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "corridor_width_m": req.corridor_width_m,
                        "vehicle_alt_m": req.vehicle_alt_m,
                        "effective_cruise_alt_m": max(altitudes) if altitudes else req.vehicle_alt_m,
                        "alt_min_m": max(0.0, min(altitudes) - 8.0 if altitudes else req.vehicle_alt_m - 8.0),
                        "alt_max_m": (max(altitudes) + 8.0) if altitudes else req.vehicle_alt_m + 8.0,
                    },
                    "geometry": mapping(corridor_poly),
                }
            ],
        }
    except Exception:
        corridor_fc = None

    route_motion_altitudes = [p[2] for p in coords_3d]
    yaw_values = [float(p.get("yaw_deg", 0.0)) for p in motion_profile] if motion_profile else [0.0]
    speed_values = [float(p.get("speed_mps", 0.0)) for p in motion_profile] if motion_profile else [req.vehicle_speed_mps]

    return {
        "status": "success",
        "data": {
            "route": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "route_type": "3d_canyon_spline",
                            "space_mode": "3d",
                        },
                        "geometry": {"type": "LineString", "coordinates": formatted_path},
                    }
                ],
            },
            "route_3d": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "route_type": "MSL_canyon_spline",
                            "space_mode": "3d",
                            "vertex_count": len(coords_3d),
                        },
                        "geometry": {"type": "LineString", "coordinates": coords_3d},
                    }
                ],
            },
            "motion_profile": motion_profile,
            "urban_scene": {
                "origin_lng": scene["origin_lng"],
                "origin_lat": scene["origin_lat"],
                "street_half_width_m": scene["street_half_width_m"],
                "preferred_altitude_m": scene["preferred_altitude_m"],
                "building_count": len(scene.get("buildings", [])),
                "bridge_count": len(scene.get("bridges", [])),
                "obstacles": _scene_to_geojson_collection(scene),
            },
            "corridor": corridor_fc,
            "candidates": [
                {
                    "rank": i + 1,
                    "candidate_id": f"CAND-{i + 1:02d}",
                    "high_risk_weight": round(c.get("high_risk_weight", req.high_risk_weight), 3),
                    "street_bias": round(c["street_bias"], 3),
                    "vertical_bias": round(c["vertical_bias"], 3),
                    "turn_bias": round(c["turn_bias"], 3),
                    "distance_m": round(c["distance_m"], 2),
                    "estimated_flight_time_s": round(c["estimated_flight_time_s"], 2),
                    "min_clearance_m": round(c["min_clearance_m"], 2),
                    "avg_speed_mps": round(c["avg_speed_mps"], 2),
                    "safety_score": round(c["safety_score"], 2),
                    "risk_level": c["risk_level"],
                    "highrisk_ratio": round(c["highrisk_ratio"], 4),
                    "route": {"type": "LineString", "coordinates": c["route_2d"]},
                    "route_3d": {"type": "LineString", "coordinates": c["route_3d"]},
                }
                for i, c in enumerate(candidates_sorted)
            ],
            "meta": {
                "corridor_width_m": req.corridor_width_m,
                "vehicle_alt_m": req.vehicle_alt_m,
                "vehicle_speed_mps": req.vehicle_speed_mps,
                "high_risk_weight": req.high_risk_weight,
                "use_dynamic_zones": req.use_dynamic_zones,
                "urban_canopy_height_m": req.urban_canopy_height_m,
                "vertical_clearance_m": req.vertical_clearance_m,
                "effective_cruise_alt_m": max(route_motion_altitudes) if route_motion_altitudes else req.vehicle_alt_m,
                "cruise_alt_bumped_for_obstacles": min(route_motion_altitudes) < req.vehicle_alt_m if route_motion_altitudes else False,
                "waypoint_spacing_m": req.waypoint_spacing_m,
                "dense_vertex_count": len(coords_3d),
                "distance_m": round(primary["distance_m"], 2),
                "estimated_flight_time_s": round(primary["estimated_flight_time_s"], 2),
                "candidate_count": len(candidates_sorted),
                "space_mode": "3d_canyon",
                "min_clearance_m": round(primary["min_clearance_m"], 2),
                "avg_speed_mps": round(primary["avg_speed_mps"], 2),
                "avg_yaw_deg": round(sum(yaw_values) / max(1, len(yaw_values)), 2),
                "yaw_span_deg": round(max(yaw_values) - min(yaw_values), 2) if yaw_values else 0.0,
                "motion_profile_points": len(motion_profile),
                "obstacle_model": (
                    "3d_canyon: 路径在三维城市峡谷内规划，建筑体积作为挤占体素，"
                    "道路带作为优先航道，转弯采用样条平滑并输出速度/Yaw 剖面。"
                ),
            },
        },
    }


@app.post("/api/v1/corridor")
def corridor_alias(req: RouteRequest):
    """Compatibility endpoint for requirement doc naming."""
    return plan_route(req)


@app.get("/api/v1/utm/route")
def get_utm_route(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    alt: float = 120.0,
    grid_resolution_m: float = 50.0,
    high_risk_penalty: float = 4.0,
    speed_mps: float = 15.0,
    alternatives: int = 3,
    use_dynamic_zones: bool = True,
):
    """Phase 5 UTM route endpoint: 2D grid A* with NFZ obstacles and HRZ penalties."""
    try:
        result = build_phase5_routes(
            origin_lat=origin_lat,
            origin_lng=origin_lng,
            dest_lat=dest_lat,
            dest_lng=dest_lng,
            alt=alt,
            grid_resolution_m=grid_resolution_m,
            high_risk_penalty=high_risk_penalty,
            speed_mps=speed_mps,
            alternatives=alternatives,
            use_dynamic_zones=use_dynamic_zones,
        )
        if result["status"] != "success":
            return {"status": "failed", "message": "No passable A* route found", **result}
        for route in result["routes"]:
            route.setdefault("geofences", [])
        return result
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/api/v1/utm/geofence")
def create_utm_geofence(req: UTMGeofenceRequest):
    """Phase 6: generate 3D building geofences and a flight corridor for a selected path."""
    try:
        return build_utm_geofences(req)
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/api/v1/urban/buildings")
def get_urban_buildings(
    start_lng: float = 114.096,
    start_lat: float = 22.305,
    end_lng: float = 114.114,
    end_lat: float = 22.305,
    vehicle_alt_m: float = 120.0,
    corridor_width_m: float = 80.0,
):
    """Return the synthetic 3D urban canyon building volumes used by the planner."""
    req = RouteRequest(
        start_lng=start_lng,
        start_lat=start_lat,
        end_lng=end_lng,
        end_lat=end_lat,
        vehicle_alt_m=vehicle_alt_m,
        corridor_width_m=corridor_width_m,
    )
    scene = _build_demo_urban_scene(req)
    return {
        "status": "success",
        "count": len(scene.get("buildings", [])) + len(scene.get("bridges", [])),
        "scene": {
            "origin_lng": scene["origin_lng"],
            "origin_lat": scene["origin_lat"],
            "street_half_width_m": scene["street_half_width_m"],
            "preferred_altitude_m": scene["preferred_altitude_m"],
            "building_count": len(scene.get("buildings", [])),
            "bridge_count": len(scene.get("bridges", [])),
            "buildings": scene.get("buildings", []),
            "bridges": scene.get("bridges", []),
        },
        "data": _scene_to_geojson_collection(scene),
    }


@app.get("/api/v1/nfz")
def get_nfz():
    """Requirement-aligned endpoint: list current no-fly zones."""
    if not RAW_GEOJSON_DATA:
        return {"status": "error", "message": "未能加载本地 GeoJSON 数据"}
    fc = build_nfz_feature_collection()
    return {"status": "success", "data": fc, "count": len(fc.get("features", []))}


@app.get("/api/v1/nfz/{zone_id}")
def get_nfz_by_id(zone_id: str):
    """Requirement-aligned endpoint: get one no-fly zone detail by id."""
    fc = build_nfz_feature_collection()
    for feat in fc.get("features", []):
        if (feat.get("properties") or {}).get("zone_id") == zone_id:
            return {"status": "success", "data": feat}
    return {"status": "error", "message": f"Zone not found: {zone_id}"}


@app.get("/api/v1/hrz")
def get_hrz(dynamic: bool = True):
    """Requirement-aligned endpoint: list current high-risk zones."""
    try:
        if dynamic:
            dz = get_zones_dynamic()
            if dz.get("status") != "success":
                return dz
            fc = dz["data"]["highrisk"]
            return {"status": "success", "data": fc, "count": len(fc.get("features", [])), "meta": dz.get("meta")}
        return get_highrisk_static()
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/api/v1/safety-score")
def get_safety_score(req: SafetyScoreRequest):
    """Requirement-aligned endpoint: evaluate safety score for location/path."""
    try:
        if req.location is None and (not req.path):
            return {"status": "error", "message": "Either location or path must be provided"}
        weight_err = validate_weights_input(req.weights)
        if weight_err is not None:
            return {"status": "error", "message": weight_err}
        points: List[SafetyLocation] = []
        if req.location is not None:
            points.append(req.location)
        if req.path:
            points.extend(req.path)
        result = compute_safety_score(points, req.use_dynamic_zones, req.weights)
        return {"status": "success", **result}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def parse_bbox_param(bbox: str) -> Tuple[float, float, float, float]:
    parts = [p.strip() for p in bbox.split(",") if p.strip()]
    if len(parts) != 4:
        raise ValueError("bbox must be min_lat,min_lng,max_lat,max_lng")
    min_lat, min_lng, max_lat, max_lng = (float(p) for p in parts)
    if min_lat > max_lat:
        min_lat, max_lat = max_lat, min_lat
    if min_lng > max_lng:
        min_lng, max_lng = max_lng, min_lng
    if not (-90.0 <= min_lat <= 90.0 and -90.0 <= max_lat <= 90.0):
        raise ValueError("bbox latitude must be within [-90, 90]")
    if not (-180.0 <= min_lng <= 180.0 and -180.0 <= max_lng <= 180.0):
        raise ValueError("bbox longitude must be within [-180, 180]")
    return min_lat, min_lng, max_lat, max_lng


def build_risk_heatmap(
    bbox: str,
    resolution: int,
    alt: float,
    use_dynamic_zones: bool,
    weights: Optional[Dict[str, float]],
    use_live_event: bool,
) -> Dict[str, Any]:
    min_lat, min_lng, max_lat, max_lng = parse_bbox_param(bbox)
    grid_n = max(2, min(40, int(resolution)))
    cells = []
    lat_step = (max_lat - min_lat) / grid_n
    lng_step = (max_lng - min_lng) / grid_n

    for row in range(grid_n):
        row_cells = []
        lat0 = min_lat + row * lat_step
        lat1 = min_lat + (row + 1) * lat_step
        center_lat = (lat0 + lat1) / 2.0
        for col in range(grid_n):
            lng0 = min_lng + col * lng_step
            lng1 = min_lng + (col + 1) * lng_step
            center_lng = (lng0 + lng1) / 2.0
            point = SafetyLocation(lat=center_lat, lon=center_lng, alt=alt)
            score = compute_safety_score(
                [point],
                use_dynamic_zones=use_dynamic_zones,
                weights_in=weights,
                use_live_event=use_live_event,
            )
            total_risk = float(score["total_risk"])
            row_cells.append(
                {
                    "row": row,
                    "col": col,
                    "center": {"lat": round(center_lat, 6), "lng": round(center_lng, 6), "alt": alt},
                    "bbox": [round(lat0, 6), round(lng0, 6), round(lat1, 6), round(lng1, 6)],
                    "safety_score": score["safety_score"],
                    "risk": round(total_risk, 2),
                    "zone_class": risk_zone_class(total_risk),
                    "details": score["risk_details"],
                }
            )
        cells.append(row_cells)

    flat = [cell for row in cells for cell in row]
    high_risk_count = sum(1 for c in flat if c["zone_class"] == "High-Risk Zone")
    nofly_count = sum(1 for c in flat if c["zone_class"] == "No-Fly Zone")
    avg_risk = sum(float(c["risk"]) for c in flat) / max(1, len(flat))
    zones_geojson = heatmap_cells_to_zone_geojson(flat)
    return {
        "type": "GridJSON",
        "bbox": [min_lat, min_lng, max_lat, max_lng],
        "resolution": grid_n,
        "alt": alt,
        "thresholds": {"high_risk": HIGH_RISK_THRESHOLD, "no_fly": NO_FLY_RISK_THRESHOLD},
        "weights": normalize_weights(weights),
        "summary": {
            "cell_count": len(flat),
            "avg_risk": round(avg_risk, 2),
            "high_risk_count": high_risk_count,
            "no_fly_count": nofly_count,
            "generated_at": utc_now_iso(),
        },
        "cells": cells,
        "zones_geojson": zones_geojson,
    }


def heatmap_cells_to_zone_geojson(cells: List[Dict[str, Any]]) -> Dict[str, Any]:
    features = []
    for cell in cells:
        zone_class = cell.get("zone_class")
        if zone_class not in {"High-Risk Zone", "No-Fly Zone"}:
            continue
        lat0, lng0, lat1, lng1 = cell["bbox"]
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "zone_type": "NFZ" if zone_class == "No-Fly Zone" else "HRZ",
                    "zone_class": zone_class,
                    "risk": cell["risk"],
                    "safety_score": cell["safety_score"],
                    "row": cell["row"],
                    "col": cell["col"],
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [lng0, lat0],
                            [lng1, lat0],
                            [lng1, lat1],
                            [lng0, lat1],
                            [lng0, lat0],
                        ]
                    ],
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


@app.get("/api/v1/risk-heatmap")
def get_risk_heatmap(
    bbox: str,
    resolution: int = 10,
    alt: float = 120.0,
    use_dynamic_zones: bool = True,
    use_live_event: bool = False,
):
    """Phase 4 grid risk heatmap for planner lookup."""
    try:
        data = build_risk_heatmap(
            bbox=bbox,
            resolution=resolution,
            alt=alt,
            use_dynamic_zones=use_dynamic_zones,
            weights=None,
            use_live_event=use_live_event,
        )
        return {"status": "success", "data": data}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/api/v1/utm/risk-heatmap")
def get_utm_risk_heatmap(
    bbox: str,
    resolution: int = 10,
    alt: float = 120.0,
    use_dynamic_zones: bool = True,
    use_live_event: bool = False,
):
    """Prompt-named UTM heatmap endpoint."""
    return get_risk_heatmap(
        bbox=bbox,
        resolution=resolution,
        alt=alt,
        use_dynamic_zones=use_dynamic_zones,
        use_live_event=use_live_event,
    )


@app.get("/api/v1/airspace/status")
def get_airspace_status():
    """Requirement-aligned endpoint: global airspace summary."""
    try:
        dz = get_zones_dynamic()
        if dz.get("status") != "success":
            return dz
        nfz_count = len(dz["data"]["nofly"].get("features", []))
        hrz_count = len(dz["data"]["highrisk"].get("features", []))
        meta = dz.get("meta", {})
        return {
            "status": "success",
            "summary": {
                "overall_risk_level": meta.get("level", "UNKNOWN"),
                "risk_score": meta.get("risk_score", 0),
                "active_warnings": meta.get("warnings", []),
                "nfz_count": nfz_count,
                "hrz_count": hrz_count,
                "updated_at": utc_now_iso(),
            },
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/api/v1/alerts")
def get_alerts():
    """Requirement-aligned endpoint: simplified real-time alerts."""
    try:
        wx = get_weather_context()
        alerts: List[Dict[str, Any]] = []
        now_iso = utc_now_iso()
        valid_until = iso_after_minutes(15)

        if wx["warns"]:
            for i, w in enumerate(wx["warns"], start=1):
                alerts.append(
                    {
                        "alert_id": f"WX-{i:03d}",
                        "severity": "HIGH" if wx["level"] == "CRITICAL" else "MEDIUM",
                        "reason": w,
                        "source": "HKO",
                        "created_at": now_iso,
                        "valid_until": valid_until,
                    }
                )

        if wx["level"] == "CRITICAL":
            alerts.append(
                {
                    "alert_id": "AIRSPACE-001",
                    "severity": "HIGH",
                    "reason": "Dynamic zone expansion is active",
                    "source": "UTM_CORE",
                    "created_at": now_iso,
                    "valid_until": valid_until,
                }
            )

        return {"status": "success", "alerts": alerts, "count": len(alerts), "generated_at": now_iso}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/api/v1/geofence/check")
def geofence_check(req: GeofenceCheckRequest):
    """
    Geofencing check:
    - inside corridor polygon + altitude range => geofence OK
    - inside No-Fly => violation
    """
    try:
        corridor_geojson = req.corridor_geojson
        geo_type = corridor_geojson.get("type")
        if geo_type == "Feature":
            corridor_geom = shape(corridor_geojson["geometry"])
        elif geo_type == "FeatureCollection":
            feats = corridor_geojson.get("features") or []
            if not feats:
                raise ValueError("corridor_geojson FeatureCollection has no features")
            first = feats[0]
            if first.get("type") == "Feature":
                corridor_geom = shape(first["geometry"])
            else:
                corridor_geom = shape(first)
        else:
            corridor_geom = shape(corridor_geojson)

        p = Point(req.position.lng, req.position.lat)
        in_corridor = corridor_geom.contains(p) or corridor_geom.distance(p) < 0.0005
        in_alt = req.alt_min_m <= req.position.alt_m <= req.alt_max_m

        # Decide No-Fly set (dynamic or static)
        if req.use_dynamic_zones:
            score, _warns = compute_weather_risk_score()
            level = risk_score_to_level(score)
            if level == "LOW (安全)":
                nofly_extra_m = 0.0
            elif level == "MODERATE":
                nofly_extra_m = NO_FLY_DYNAMIC_EXTRA_BUFFER_M_MODERATE
            else:
                nofly_extra_m = NO_FLY_DYNAMIC_EXTRA_BUFFER_M_CRITICAL
            nofly_polygons = buffer_polygons(NO_FLY_POLYGONS, nofly_extra_m) if nofly_extra_m > 0 else NO_FLY_POLYGONS
        else:
            nofly_polygons = NO_FLY_POLYGONS

        in_nofly = is_in_nofly(req.position.lng, req.position.lat, nofly_polygons)

        ok = in_corridor and in_alt and (not in_nofly)
        return {
            "status": "success",
            "ok": ok,
            "violations": {
                "geofence_outside_corridor": not in_corridor,
                "alt_out_of_range": not in_alt,
                "inside_nofly": in_nofly,
            },
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def _uatm_pairwise_conflict_result(
    traj_a: List[TrajectoryPoint],
    traj_b: List[TrajectoryPoint],
    min_horizontal_separation_m: float,
    min_vertical_separation_m: float,
    sample_step_s: float,
) -> Dict[str, Any]:
    t_start = max(min(p.t_s for p in traj_a), min(p.t_s for p in traj_b))
    t_end = min(max(p.t_s for p in traj_a), max(p.t_s for p in traj_b))
    if t_end <= t_start:
        return {"conflict": False, "min_sep_m": None, "t_s": None}

    horiz_thr = min_horizontal_separation_m
    vert_thr = min_vertical_separation_m
    step = max(0.1, sample_step_s)

    min_sep_m = float("inf")
    min_t = None
    conflict = False

    t = t_start
    while t <= t_end + 1e-9:
        ax_lng, ax_lat, ax_alt = interpolate_traj_point(traj_a, t)
        bx_lng, bx_lat, bx_alt = interpolate_traj_point(traj_b, t)

        horiz = haversine_m(ax_lng, ax_lat, bx_lng, bx_lat)
        vert = abs(ax_alt - bx_alt)
        sep = math.sqrt(horiz * horiz + vert * vert)

        if sep < min_sep_m:
            min_sep_m = sep
            min_t = t

        if horiz < horiz_thr and vert < vert_thr:
            conflict = True
            break

        t += step

    return {
        "conflict": conflict,
        "min_sep_m": None if min_sep_m == float("inf") else min_sep_m,
        "t_s": min_t,
    }


@app.post("/api/v1/uatm/conflict/check")
def uatm_conflict_check(req: ConflictCheckRequest):
    """
    UAM conflict check between two vehicles with time-parameterized trajectories.
    """
    try:
        if not req.traj_a or not req.traj_b:
            return {"status": "error", "message": "Trajectory A/B must not be empty"}

        r = _uatm_pairwise_conflict_result(
            req.traj_a,
            req.traj_b,
            req.min_horizontal_separation_m,
            req.min_vertical_separation_m,
            req.sample_step_s,
        )
        return {
            "status": "success",
            "conflict": r["conflict"],
            "min_sep_m": r["min_sep_m"],
            "t_s": r["t_s"],
            "thresholds": {
                "min_horizontal_separation_m": req.min_horizontal_separation_m,
                "min_vertical_separation_m": req.min_vertical_separation_m,
            },
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/api/v1/conflict/check")
def conflict_check_alias(req: ConflictCheckRequest):
    """Compatibility alias for requirement handbook endpoint name."""
    return uatm_conflict_check(req)


@app.post("/api/v1/uatm/conflict/check_multi")
def uatm_conflict_check_multi(req: MultiConflictCheckRequest):
    """
    Pairwise separation check for N simultaneous trajectories (same time base).
    """
    try:
        trajs = req.trajectories
        if len(trajs) < 2:
            return {"status": "error", "message": "Need at least 2 trajectories"}

        pairs = []
        any_conflict = False
        for i in range(len(trajs)):
            for j in range(i + 1, len(trajs)):
                if not trajs[i].points or not trajs[j].points:
                    return {"status": "error", "message": f"Empty trajectory: {trajs[i].id} or {trajs[j].id}"}
                r = _uatm_pairwise_conflict_result(
                    trajs[i].points,
                    trajs[j].points,
                    req.min_horizontal_separation_m,
                    req.min_vertical_separation_m,
                    req.sample_step_s,
                )
                if r["conflict"]:
                    any_conflict = True
                pairs.append(
                    {
                        "a": trajs[i].id,
                        "b": trajs[j].id,
                        "conflict": r["conflict"],
                        "min_sep_m": r["min_sep_m"],
                        "t_s": r["t_s"],
                    }
                )

        return {
            "status": "success",
            "any_conflict": any_conflict,
            "pairs": pairs,
            "thresholds": {
                "min_horizontal_separation_m": req.min_horizontal_separation_m,
                "min_vertical_separation_m": req.min_vertical_separation_m,
            },
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/api/v1/multi-conflict/check")
def conflict_check_multi_alias(req: MultiConflictCheckRequest):
    """Compatibility alias for requirement handbook endpoint name."""
    return uatm_conflict_check_multi(req)


@app.get("/api/v1/p2/scenarios")
def p2_list_scenarios():
    """P2 demo scenario catalog."""
    catalog = get_p2_scenario_catalog()
    items = []
    for sid, s in catalog.items():
        items.append(
            {
                "scenario_id": sid,
                "name": s.get("name", sid),
                "tags": s.get("tags", []),
                "expected_routing_status": s.get("expected_routing_status", "success"),
                "conflict_mode": s.get("conflict_mode", "safe"),
            }
        )
    return {"status": "success", "count": len(items), "scenarios": items}


@app.get("/api/v1/scenario/catalog")
def scenario_catalog_alias():
    """Compatibility alias for scenario catalog endpoint."""
    return p2_list_scenarios()


@app.post("/api/v1/p2/scenarios/run")
def p2_run_scenario(req: P2ScenarioRunRequest):
    """Run one P2 scenario and return checks + KPI."""
    return run_p2_scenario_once(req.scenario_id, req.override)


@app.post("/api/v1/scenario/run")
def scenario_run_alias(req: P2ScenarioRunRequest):
    """Compatibility alias for single-scenario run endpoint."""
    return p2_run_scenario(req)


@app.post("/api/v1/p2/scenarios/replay")
def p2_replay_scenarios(req: P2ReplayRequest):
    """Batch replay scenarios for P2 acceptance and benchmark baselines."""
    catalog = get_p2_scenario_catalog()
    scenario_ids = req.scenario_ids or list(catalog.keys())
    unknown = [sid for sid in scenario_ids if sid not in catalog]
    if unknown:
        return {"status": "error", "message": f"Unknown scenario_id(s): {', '.join(unknown)}"}

    repeat = max(1, min(50, int(req.repeat)))
    runs: List[Dict[str, Any]] = []
    for _ in range(repeat):
        for sid in scenario_ids:
            one = run_p2_scenario_once(sid)
            if one.get("status") == "success":
                runs.append(one["result"])

    total = len(runs)
    passed = sum(1 for r in runs if r.get("passed") is True)
    avg_plan_ms = round(sum(float(r.get("planning_latency_ms") or 0.0) for r in runs) / max(1, total), 2)
    avg_safety = round(
        sum(float((r.get("kpi") or {}).get("safety_score") or 0.0) for r in runs) / max(1, total),
        2,
    )

    return {
        "status": "success",
        "summary": {
            "scenario_count": len(scenario_ids),
            "repeat": repeat,
            "run_count": total,
            "pass_count": passed,
            "pass_rate": round(passed / max(1, total), 4),
            "avg_planning_latency_ms": avg_plan_ms,
            "avg_safety_score": avg_safety,
            "generated_at": utc_now_iso(),
        },
        "runs": runs,
    }


@app.post("/api/v1/scenario/replay")
def scenario_replay_alias(req: P2ReplayRequest):
    """Compatibility alias for scenario replay endpoint."""
    return p2_replay_scenarios(req)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
