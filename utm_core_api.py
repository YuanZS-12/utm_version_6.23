from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Any, Dict, List, Optional, Tuple
import math
import requests
import json
from shapely.geometry import LineString, Point, shape, mapping  # shape 可以把 GeoJSON 直接变成 Shapely 几何对象

app = FastAPI(title="KTT-18 UTM Core API", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# 1. 动态加载你清洗好的真实 GeoJSON 数据
# ==========================================
GEOJSON_PATH = "/Users/albert/Desktop/毕业设计/data/UTM_Base_NoFly.geojson"

NO_FLY_POLYGONS: List[Any] = []
RAW_GEOJSON_DATA = None

# -------------------------------
# Risk Model Parameters (deg approx)
# -------------------------------
# 备注：我们在“经纬度平面（EPSG:4326）”上直接做 buffer/距离判断，
# 这是用于毕设演示/可视化的近似。香港区域范围较小，因此误差可接受。
LAT_REF = 22.285

HIGH_RISK_BASE_BUFFER_M = 300.0
HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_CRITICAL = 500.0
HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_MODERATE = 200.0

NO_FLY_DYNAMIC_EXTRA_BUFFER_M_MODERATE = 120.0
NO_FLY_DYNAMIC_EXTRA_BUFFER_M_CRITICAL = 250.0

# A* cost penalty when a node falls into High-Risk envelope
DEFAULT_HIGH_RISK_WEIGHT = 8.0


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


def load_real_nofly_zones():
    global RAW_GEOJSON_DATA, NO_FLY_POLYGONS
    try:
        with open(GEOJSON_PATH, 'r', encoding='utf-8') as f:
            RAW_GEOJSON_DATA = json.load(f)

            # 遍历你 GeoJSON 里的每一个禁飞区，存入高精度空间碰撞引擎
            for feature in RAW_GEOJSON_DATA.get('features', []):
                # shape() 能自动把 GeoJSON 转换为底层的 Polygon/MultiPolygon
                geom = shape(feature['geometry'])
                NO_FLY_POLYGONS.append(geom)

        print(f"✅ 成功加载 {len(NO_FLY_POLYGONS)} 个真实的香港禁飞区多边形！")
    except Exception as e:
        print(f"❌ 警告: 读取本地 GeoJSON 失败，请检查路径。错误信息: {e}")


# 启动时执行加载
load_real_nofly_zones()


def geojson_feature_collection_from_polygons(polygons: List[Any], props: Dict[str, Any]) -> Dict[str, Any]:
    features = []
    for poly in polygons:
        # 统一输出 Polygon/MultiPolygon 的 GeoJSON 结构
        features.append(
            {
                "type": "Feature",
                "properties": dict(props),
                "geometry": mapping(poly),
            }
        )
    return {"type": "FeatureCollection", "features": features}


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
    warn_url = "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=warnsum&lang=sc"
    warnings = requests.get(warn_url, timeout=3).json()
    risk_score = 0
    active_warns = []

    if warnings:
        for _, details in warnings.items():
            warn_name = details.get("name", "未知警告")
            active_warns.append(warn_name)
            if "台风" in warn_name or "暴雨" in warn_name:
                risk_score += 80
            elif "雷暴" in warn_name or "强风" in warn_name:
                risk_score += 50
            else:
                risk_score += 20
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
        score, warns = compute_weather_risk_score()
        level = risk_score_to_level(score)
        color = risk_score_to_color(score)

        if level == "LOW (安全)":
            nofly_extra_m = 0.0
            highrisk_extra_m = 0.0
        elif level == "MODERATE":
            nofly_extra_m = NO_FLY_DYNAMIC_EXTRA_BUFFER_M_MODERATE
            highrisk_extra_m = HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_MODERATE
        else:
            nofly_extra_m = NO_FLY_DYNAMIC_EXTRA_BUFFER_M_CRITICAL
            highrisk_extra_m = HIGH_RISK_DYNAMIC_EXTRA_BUFFER_M_CRITICAL

        dynamic_nofly_polygons = buffer_polygons(NO_FLY_POLYGONS, nofly_extra_m) if nofly_extra_m > 0 else NO_FLY_POLYGONS
        dynamic_highrisk_polygons = buffer_polygons(NO_FLY_POLYGONS, HIGH_RISK_BASE_BUFFER_M + highrisk_extra_m)

        nofly_fc = geojson_feature_collection_from_polygons(
            dynamic_nofly_polygons,
            props={
                "zone_name": "No-Fly Zones (dynamic)",
                "zone_type": "NFZ_DYNAMIC",
                "risk_level": "CRITICAL",
                "max_altitude_m": 0,
            },
        )
        highrisk_fc = geojson_feature_collection_from_polygons(
            dynamic_highrisk_polygons,
            props={
                "zone_name": "High-Risk Zones (dynamic)",
                "zone_type": "HRZ_DYNAMIC",
                "risk_level": "HIGH",
                "max_altitude_m": 1500,
            },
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


class TrajectoryPoint(BaseModel):
    t_s: float
    lng: float
    lat: float
    alt_m: float


class GeoPoint(BaseModel):
    lng: float
    lat: float
    alt_m: float


class GeofenceCheckRequest(BaseModel):
    position: GeoPoint
    corridor_geojson: Dict[str, Any]  # GeoJSON Polygon / Feature
    alt_min_m: float
    alt_max_m: float
    use_dynamic_zones: bool = False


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


def haversine_m(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """
    Horizontal distance (meters) on WGS84 sphere approximation.
    """
    R = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


def densify_path_horizontal_m(coords: List[List[float]], spacing_m: float) -> List[List[float]]:
    """
    Insert intermediate vertices along each segment so consecutive points are ~spacing_m apart (horizontal).
    coords: [[lng, lat], ...]
    """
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


def interpolate_traj_point(traj: List[TrajectoryPoint], t_s: float) -> Tuple[float, float, float]:
    """
    Linear interpolation of trajectory in (lng, lat, alt) over time.
    Assumes traj is not empty.
    """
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
    # 高风险区是“缓冲包围”，允许更宽松的距离阈值，避免可视化与计算边界不一致
    return is_point_in_any_polygons(
        lng,
        lat,
        highrisk_polygons,
        bbox_margin_deg=0.0006,
        dist_threshold_deg=0.0006,
    )


@app.post("/api/v1/routing/plan")
def plan_route(req: RouteRequest):
    step = 0.002  # 步长网格，约 200米

    # 1) 根据请求的实时开关，选择当前 No-Fly / High-Risk 多边形集合
    if req.use_dynamic_zones:
        score, _warns = compute_weather_risk_score()
        level = risk_score_to_level(score)
        if level == "LOW (安全)":
            nofly_extra_m = 0.0
            highrisk_extra_m = 0.0
        elif level == "MODERATE":
            nofly_extra_m = NO_FLY_DYNAMIC_EXTRA_BUFFER_M_MODERATE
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

    start = (round(req.start_lng / step) * step, round(req.start_lat / step) * step)
    end = (round(req.end_lng / step) * step, round(req.end_lat / step) * step)

    def adjust_to_safe_point(pt: Tuple[float, float], search_k: int = 5) -> Optional[Tuple[float, float]]:
        """
        If a snapped point falls inside No-Fly, shift it to the nearest safe grid node.
        """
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
        return {"status": "failed", "message": "起点或终点无法在附近找到 No-Fly 外的安全点"}

    def run_a_star(with_highrisk: bool) -> List[List[float]]:
        open_set = {start}
        came_from = {}
        g_score = {start: 0}
        f_score = {start: heuristic(start, end)}
        path = []

        # 因为真实的禁飞区很大，容易找不到路，放宽搜索节点上限
        max_iterations = 8000
        iterations = 0

        high_risk_weight = req.high_risk_weight if with_highrisk else 0.0

        while open_set and iterations < max_iterations:
            iterations += 1
            current = min(open_set, key=lambda x: f_score.get(x, float('inf')))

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
                (current[0] + step, current[1] - step), (current[0] - step, current[1] + step)
            ]

            for neighbor in neighbors:
                if is_in_nofly(neighbor[0], neighbor[1], nofly_polygons):
                    continue

                extra_cost = 0.0
                if with_highrisk and high_risk_weight > 0:
                    if is_in_highrisk(neighbor[0], neighbor[1], highrisk_polygons):
                        extra_cost = high_risk_weight

                tentative_g_score = g_score[current] + heuristic(current, neighbor) + extra_cost

                if tentative_g_score < g_score.get(neighbor, float('inf')):
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g_score
                    f_score[neighbor] = tentative_g_score + heuristic(neighbor, end)
                    if neighbor not in open_set:
                        open_set.add(neighbor)

        formatted_path: List[List[float]] = []
        for i in range(0, len(path), 2):
            formatted_path.append([path[i], path[i + 1]])
        return formatted_path

    # 先用 High-Risk 代价优化；失败则回退到仅避禁飞（避免“可行但找不到”的情况）
    formatted_path = run_a_star(with_highrisk=True)
    if not formatted_path:
        formatted_path = run_a_star(with_highrisk=False)

    if not formatted_path:
        return {"status": "failed", "message": "被禁飞区完全封死，无法找到安全路线"}

    min_msl_for_obstacles = req.urban_canopy_height_m + req.vertical_clearance_m
    effective_cruise_alt_m = max(req.vehicle_alt_m, min_msl_for_obstacles)
    alt_bumped = effective_cruise_alt_m > req.vehicle_alt_m + 1e-6

    path_xy_dense = densify_path_horizontal_m(formatted_path, req.waypoint_spacing_m)
    coords_3d = linestring_to_3d_coords(path_xy_dense, effective_cruise_alt_m)

    # 2) 生成 geofence “走廊”区域（LineString buffer）
    try:
        line = LineString([(p[0], p[1]) for p in formatted_path])
        corridor_half_width_m = max(1.0, req.corridor_width_m / 2.0)
        corridor_deg = meters_to_degrees(corridor_half_width_m)
        corridor_poly = line.buffer(corridor_deg)
        half_band = 50.0
        corridor_fc = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "corridor_width_m": req.corridor_width_m,
                        "vehicle_alt_m": req.vehicle_alt_m,
                        "effective_cruise_alt_m": effective_cruise_alt_m,
                        "alt_min_m": max(0.0, effective_cruise_alt_m - half_band),
                        "alt_max_m": effective_cruise_alt_m + half_band,
                    },
                    "geometry": mapping(corridor_poly),
                }
            ],
        }
    except Exception:
        corridor_fc = None

    return {
        "status": "success",
        "data": {
            # 保持兼容：仍然提供 route LineString（用于 Cesium corridor）
            "route": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"route_type": "A*_avoid_nofly+penalize_highrisk"},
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
                            "route_type": "MSL_cruise_dense",
                            "cruise_alt_m": effective_cruise_alt_m,
                            "vertex_count": len(coords_3d),
                        },
                        "geometry": {"type": "LineString", "coordinates": coords_3d},
                    }
                ],
            },
            "corridor": corridor_fc,
            "meta": {
                "corridor_width_m": req.corridor_width_m,
                "vehicle_alt_m": req.vehicle_alt_m,
                "high_risk_weight": req.high_risk_weight,
                "use_dynamic_zones": req.use_dynamic_zones,
                "urban_canopy_height_m": req.urban_canopy_height_m,
                "vertical_clearance_m": req.vertical_clearance_m,
                "effective_cruise_alt_m": effective_cruise_alt_m,
                "cruise_alt_bumped_for_obstacles": alt_bumped,
                "waypoint_spacing_m": req.waypoint_spacing_m,
                "dense_vertex_count": len(coords_3d),
                "obstacle_model": (
                    "constant_urban_canopy: 规划仍在二维禁飞/高风险图上完成；"
                    "高度采用 max(请求巡航, 冠层+净空)。真实建筑碰撞需 DSM/3D mesh 体素或客户端校验。"
                ),
            },
        },
    }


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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)


