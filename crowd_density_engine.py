import math
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

import requests

DEFAULT_TRAFFIC_URL = "https://resource.data.one.gov.hk/td/sm/traffic-data.xml"
DEFAULT_INCIDENT_URL = "https://resource.data.one.gov.hk/td/tis/special-traffic-news.xml"
DEFAULT_HOLIDAY_ICAL_URL = ""
HOLIDAY_CROWD_SCORE = 20.0


@dataclass
class TrafficRecord:
    lat: float
    lng: float
    speed_kph: float
    road_type: str


@dataclass
class IncidentRecord:
    lat: Optional[float]
    lng: Optional[float]
    severity: float
    status: str
    description: str


def haversine_m(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    radius_m = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radius_m * c


def _safe_float(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _element_text_map(elem: ET.Element) -> Dict[str, str]:
    data: Dict[str, str] = {}
    for child in list(elem):
        if child.text is not None:
            key = child.tag.split("}")[-1].strip()
            if key and child.text.strip():
                data[key] = child.text.strip()
    return data


def _extract_lat_lng(data: Dict[str, str]) -> Tuple[Optional[float], Optional[float]]:
    lat = None
    lng = None
    for k in ("Latitude", "latitude", "lat", "Lat", "LAT"):
        if k in data:
            lat = _safe_float(data[k])
            if lat is not None:
                break
    for k in ("Longitude", "longitude", "lng", "lon", "Lon", "LON"):
        if k in data:
            lng = _safe_float(data[k])
            if lng is not None:
                break
    return lat, lng


def _extract_speed(data: Dict[str, str]) -> Optional[float]:
    for k in (
        "speed",
        "Speed",
        "SpeedValue",
        "speedValue",
        "AverageSpeed",
        "averageSpeed",
        "CurrentSpeed",
        "currentSpeed",
        "value",
    ):
        if k in data:
            return _safe_float(data[k])
    return None


def _extract_road_type(data: Dict[str, str]) -> str:
    for k in ("roadType", "RoadType", "road_type", "RoadTypeCode", "category"):
        if k in data:
            return data[k].lower()
    return "urban"


def _incident_severity(description: str) -> float:
    text = description or ""
    if any(token in text for token in ("封路", "封閉", "封闭", "道路封閉")):
        return 80.0
    if any(token in text for token in ("多线", "多線", "多條車線", "多条车线")):
        return 50.0
    if any(token in text for token in ("單線", "单线", "單條車線", "单条车线")):
        return 30.0
    return 30.0


def _today_yyyymmdd() -> str:
    return date.today().strftime("%Y%m%d")


def _parse_ical_date(value: str) -> Optional[str]:
    raw = value.strip()
    if not raw:
        return None
    if ":" in raw:
        raw = raw.split(":", 1)[1].strip()
    if "T" in raw:
        raw = raw.split("T", 1)[0]
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw[:10], fmt).strftime("%Y%m%d")
        except ValueError:
            continue
    return None


class CrowdDensityEngine:
    def __init__(
        self,
        traffic_url: str = DEFAULT_TRAFFIC_URL,
        incident_url: str = DEFAULT_INCIDENT_URL,
        holiday_ical_url: str = DEFAULT_HOLIDAY_ICAL_URL,
        poll_interval_s: int = 300,
        timeout_s: float = 5.0,
        radius_m: float = 2000.0,
    ) -> None:
        self.traffic_url = traffic_url
        self.incident_url = incident_url
        self.holiday_ical_url = holiday_ical_url
        self.poll_interval_s = max(60, int(poll_interval_s))
        self.timeout_s = max(1.0, float(timeout_s))
        self.radius_m = max(200.0, float(radius_m))

        self._traffic: List[TrafficRecord] = []
        self._incidents: List[IncidentRecord] = []
        self._last_success_ts: Optional[float] = None
        self._last_error: Optional[str] = None
        self._holiday_dates: Optional[set] = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def status(self) -> Dict[str, Optional[float]]:
        return {
            "traffic_count": float(len(self._traffic)),
            "incident_count": float(len(self._incidents)),
            "holiday_count": float(len(self._holiday_dates or set())),
            "last_success_ts": self._last_success_ts,
            "last_error": self._last_error,
        }

    def get_risk(
        self,
        lat: float,
        lng: float,
        radius_m: Optional[float] = None,
        date_yyyymmdd: Optional[str] = None,
    ) -> Dict[str, float]:
        radius_m = float(radius_m or self.radius_m)
        with self._lock:
            traffic = list(self._traffic)
            incidents = list(self._incidents)
            holiday_dates = set(self._holiday_dates or set())

        congestion_score, traffic_meta = self._congestion_score(lat, lng, traffic, radius_m)
        incident_score = self._incident_score(lat, lng, incidents)
        target_date = date_yyyymmdd or _today_yyyymmdd()
        holiday_score = HOLIDAY_CROWD_SCORE if target_date in holiday_dates else 0.0

        risk = min(100.0, 0.5 * congestion_score + 0.3 * incident_score + 0.2 * holiday_score)
        return {
            "risk_crowd": float(round(risk, 2)),
            "congestion_score": float(round(congestion_score, 2)),
            "incident_score": float(round(incident_score, 2)),
            "holiday_score": float(round(holiday_score, 2)),
            "is_holiday": float(1.0 if holiday_score > 0 else 0.0),
            "traffic_point_count": float(len(traffic)),
            "incident_count": float(len(incidents)),
            **traffic_meta,
        }

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            self._poll_once()
            sleep_s = 0
            while sleep_s < self.poll_interval_s and not self._stop_event.is_set():
                time.sleep(1)
                sleep_s += 1

    def _poll_once(self) -> None:
        try:
            traffic_xml = self._fetch_text(self.traffic_url)
            incident_xml = self._fetch_text(self.incident_url)
            holiday_ical = self._fetch_text(self.holiday_ical_url)
            traffic = self._parse_traffic_xml(traffic_xml) if traffic_xml else []
            incidents = self._parse_incident_xml(incident_xml) if incident_xml else []
            holidays = self._parse_holiday_ical(holiday_ical) if holiday_ical else self._holiday_dates
            with self._lock:
                self._traffic = traffic
                self._incidents = incidents
                self._holiday_dates = holidays
            self._last_success_ts = time.time()
            self._last_error = None
        except Exception as exc:
            self._last_error = str(exc)

    def _fetch_text(self, url: str) -> Optional[str]:
        if not url:
            return None
        resp = requests.get(url, timeout=self.timeout_s)
        if resp.status_code != 200:
            return None
        return resp.text

    def _parse_traffic_xml(self, xml_text: str) -> List[TrafficRecord]:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return []

        records: List[TrafficRecord] = []
        for elem in root.iter():
            data = _element_text_map(elem)
            if not data:
                continue
            lat, lng = _extract_lat_lng(data)
            speed = _extract_speed(data)
            if lat is None or lng is None or speed is None:
                continue
            road_type = _extract_road_type(data)
            records.append(
                TrafficRecord(
                    lat=float(lat),
                    lng=float(lng),
                    speed_kph=max(0.0, float(speed)),
                    road_type=road_type,
                )
            )
        return records

    def _parse_incident_xml(self, xml_text: str) -> List[IncidentRecord]:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return []

        incidents: List[IncidentRecord] = []
        for elem in root.iter():
            data = _element_text_map(elem)
            if not data:
                continue
            status = data.get("Status") or data.get("status") or "Active"
            if status.lower() != "active":
                continue
            description = data.get("Description") or data.get("description") or ""
            severity = _incident_severity(description)
            lat, lng = _extract_lat_lng(data)
            incidents.append(
                IncidentRecord(
                    lat=lat,
                    lng=lng,
                    severity=severity,
                    status=status,
                    description=description,
                )
            )
        return incidents

    def _parse_holiday_ical(self, ical_text: str) -> set:
        dates = set()
        for line in ical_text.splitlines():
            text = line.strip()
            if text.startswith("DTSTART"):
                parsed = _parse_ical_date(text)
                if parsed:
                    dates.add(parsed)
        return dates

    def _congestion_score(
        self,
        lat: float,
        lng: float,
        traffic: List[TrafficRecord],
        radius_m: float,
    ) -> Tuple[float, Dict[str, float]]:
        if not traffic:
            return 0.0, {"nearest_speed_kph": 0.0, "freeflow_kph": 0.0, "distance_to_nearest_m": 0.0}

        nearest = None
        nearest_dist = float("inf")
        for rec in traffic:
            d = haversine_m(lng, lat, rec.lng, rec.lat)
            if d < nearest_dist:
                nearest = rec
                nearest_dist = d

        if nearest is None or nearest_dist > radius_m:
            return 0.0, {"nearest_speed_kph": 0.0, "freeflow_kph": 0.0, "distance_to_nearest_m": 0.0}

        freeflow_kph = 80.0 if "highway" in nearest.road_type or "express" in nearest.road_type else 50.0
        if freeflow_kph <= 1e-6:
            return 0.0, {"nearest_speed_kph": 0.0, "freeflow_kph": 0.0, "distance_to_nearest_m": float(nearest_dist)}

        congestion = max(0.0, (1.0 - (nearest.speed_kph / freeflow_kph)) * 100.0)
        return congestion, {
            "nearest_speed_kph": float(nearest.speed_kph),
            "freeflow_kph": float(freeflow_kph),
            "distance_to_nearest_m": float(round(nearest_dist, 2)),
        }

    def _incident_score(self, lat: float, lng: float, incidents: List[IncidentRecord]) -> float:
        if not incidents:
            return 0.0
        total = 0.0
        for inc in incidents:
            if inc.lat is None or inc.lng is None:
                distance_m = 2000.0
            else:
                distance_m = haversine_m(lng, lat, inc.lng, inc.lat)
            total += inc.severity * (1.0 / (1.0 + distance_m / 2000.0))
        return total

