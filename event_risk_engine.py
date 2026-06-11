import math
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import requests

DEFAULT_GDELT_API_URL = "https://api.gdeltproject.org/api/v2/events/search"

DEFAULT_TOPIC_WEIGHTS = {
    "TERROR": 90.0,
    "PROTEST": 70.0,
    "CIVIL_UNREST": 70.0,
    "RIOT": 75.0,
    "DISASTER": 65.0,
    "EARTHQUAKE": 80.0,
    "FLOOD": 65.0,
    "STORM": 60.0,
    "FIRE": 60.0,
    "CRIME": 55.0,
    "ACCIDENT": 50.0,
    "GUNFIRE": 75.0,
}


@dataclass
class EventRecord:
    ts_epoch_s: float
    lat: Optional[float]
    lng: Optional[float]
    theme_tokens: List[str]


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


def _parse_gdelt_datetime(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    for fmt in ("%Y%m%d%H%M%S", "%Y%m%d%H%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return time.mktime(time.strptime(raw, fmt))
        except (ValueError, TypeError):
            continue
    return None


def _extract_event_coords(article: Dict[str, object]) -> Tuple[Optional[float], Optional[float]]:
    for key_lat in ("lat", "latitude", "Lat", "Latitude"):
        if key_lat in article:
            lat = _safe_float(str(article.get(key_lat)))
            if lat is not None:
                for key_lng in ("lon", "lng", "longitude", "Lon", "Longitude"):
                    if key_lng in article:
                        lng = _safe_float(str(article.get(key_lng)))
                        if lng is not None:
                            return lat, lng
    geo = article.get("geo")
    if isinstance(geo, dict):
        lat = _safe_float(str(geo.get("lat") or geo.get("latitude")))
        lng = _safe_float(str(geo.get("lon") or geo.get("lng") or geo.get("longitude")))
        return lat, lng
    return None, None


class EventRiskEngine:
    def __init__(
        self,
        api_url: str = DEFAULT_GDELT_API_URL,
        max_records: int = 50,
        timeout_s: float = 5.0,
        cache_ttl_s: int = 180,
        min_interval_s: int = 8,
        topic_weights: Optional[Dict[str, float]] = None,
        half_life_hours: float = 24.0,
    ) -> None:
        self.api_url = api_url.strip()
        self.max_records = max(1, int(max_records))
        self.timeout_s = max(1.0, float(timeout_s))
        self.cache_ttl_s = max(30, int(cache_ttl_s))
        self.min_interval_s = max(1, int(min_interval_s))
        self.topic_weights = dict(topic_weights or DEFAULT_TOPIC_WEIGHTS)
        self.half_life_hours = max(1.0, float(half_life_hours))

        self._cache: Dict[str, Dict[str, object]] = {}
        self._last_request_ts: Optional[float] = None
        self._last_error: Optional[str] = None

    def status(self) -> Dict[str, Optional[float]]:
        return {
            "last_request_ts": self._last_request_ts,
            "last_error": self._last_error,
            "cache_size": float(len(self._cache)),
        }

    def get_risk(self, lat: float, lng: float, radius_km: float = 10.0) -> Dict[str, float]:
        key = self._cache_key(lat, lng, radius_km)
        now = time.time()
        cached = self._cache.get(key)
        if cached and now - float(cached.get("ts", 0.0)) <= self.cache_ttl_s:
            return cached["data"]

        if self._last_request_ts and now - self._last_request_ts < self.min_interval_s:
            if cached:
                return cached["data"]
            self._last_error = "rate_limited"
            return self._empty_risk()

        self._last_request_ts = now
        data = self._fetch_and_score(lat, lng, radius_km)
        self._cache[key] = {"ts": now, "data": data}
        return data

    def _empty_risk(self) -> Dict[str, float]:
        return {
            "risk_event": 0.0,
            "event_count": 0.0,
            "max_topic_weight": 0.0,
            "avg_distance_m": 0.0,
            "avg_age_h": 0.0,
        }

    def _fetch_and_score(self, lat: float, lng: float, radius_km: float) -> Dict[str, float]:
        events = self._fetch_events(lat, lng, radius_km)
        risk, meta = self._score_events(lat, lng, events)
        return {
            "risk_event": float(round(risk, 2)),
            "event_count": float(len(events)),
            **meta,
        }

    def _fetch_events(self, lat: float, lng: float, radius_km: float) -> List[EventRecord]:
        if not self.api_url:
            return []
        self._last_request_ts = time.time()
        params = {
            "query": f"near:{lat},{lng},{radius_km}",
            "mode": "artlist",
            "format": "json",
            "maxrecords": str(self.max_records),
        }
        try:
            resp = requests.get(self.api_url, params=params, timeout=self.timeout_s)
            if resp.status_code != 200:
                self._last_error = f"http {resp.status_code}"
                return []
            payload = resp.json()
        except Exception as exc:
            self._last_error = str(exc)
            return []

        articles = payload.get("articles") if isinstance(payload, dict) else None
        if not isinstance(articles, list):
            return []

        records: List[EventRecord] = []
        for article in articles:
            if not isinstance(article, dict):
                continue
            ts = _parse_gdelt_datetime(str(article.get("seendate") or article.get("datetime") or ""))
            lat_v, lng_v = _extract_event_coords(article)
            themes_raw = article.get("themes") or ""
            theme_tokens = []
            if isinstance(themes_raw, list):
                theme_tokens = [str(t).upper() for t in themes_raw]
            elif isinstance(themes_raw, str):
                theme_tokens = [t.strip().upper() for t in themes_raw.split(";") if t.strip()]
            if ts is None:
                ts = time.time()
            records.append(EventRecord(ts_epoch_s=ts, lat=lat_v, lng=lng_v, theme_tokens=theme_tokens))

        self._last_error = None
        return records

    def _score_events(self, lat: float, lng: float, events: List[EventRecord]) -> Tuple[float, Dict[str, float]]:
        if not events:
            return 0.0, {
                "max_topic_weight": 0.0,
                "avg_distance_m": 0.0,
                "avg_age_h": 0.0,
            }

        now = time.time()
        total = 0.0
        max_weight = 0.0
        dist_sum = 0.0
        age_sum = 0.0

        for event in events:
            weight = self._theme_weight(event.theme_tokens)
            max_weight = max(max_weight, weight)
            age_h = max(0.0, (now - event.ts_epoch_s) / 3600.0)
            age_sum += age_h
            time_decay = 0.5 ** (age_h / self.half_life_hours)

            if event.lat is None or event.lng is None:
                distance_m = 0.0
            else:
                distance_m = haversine_m(lng, lat, event.lng, event.lat)
            dist_sum += distance_m
            distance_decay = 1.0 / (1.0 + distance_m / 2000.0)

            total += weight * time_decay * distance_decay

        risk = min(100.0, total / max(1.0, math.sqrt(len(events))))
        return risk, {
            "max_topic_weight": float(round(max_weight, 2)),
            "avg_distance_m": float(round(dist_sum / max(1, len(events)), 2)),
            "avg_age_h": float(round(age_sum / max(1, len(events)), 2)),
        }

    def _theme_weight(self, themes: List[str]) -> float:
        if not themes:
            return 10.0
        best = 10.0
        for token in themes:
            for key, weight in self.topic_weights.items():
                if key in token:
                    best = max(best, float(weight))
        return best

    @staticmethod
    def _cache_key(lat: float, lng: float, radius_km: float) -> str:
        return f"{lat:.3f}:{lng:.3f}:{radius_km:.1f}"
