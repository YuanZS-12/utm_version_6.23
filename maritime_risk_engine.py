import asyncio
import json
import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional, Tuple

DEFAULT_AISSTREAM_WS_URL = "wss://stream.aisstream.io/v0/stream"


@dataclass
class AISPositionReport:
    ts: float
    mmsi: int
    lat: float
    lng: float
    sog: float
    cog: float
    true_heading: float
    nav_status: int


def haversine_m(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    radius_m = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radius_m * c


class MaritimeRiskEngine:
    def __init__(
        self,
        api_key: str,
        bounding_boxes: List[List[List[float]]],
        window_seconds: int = 300,
        default_radius_m: float = 2000.0,
        ws_url: str = DEFAULT_AISSTREAM_WS_URL,
    ) -> None:
        self.api_key = api_key.strip()
        self.bounding_boxes = bounding_boxes
        self.window_seconds = max(30, int(window_seconds))
        self.default_radius_m = max(200.0, float(default_radius_m))
        self.ws_url = ws_url

        self._reports: Deque[AISPositionReport] = deque()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._connected = False
        self._last_message_ts: Optional[float] = None
        self._last_error: Optional[str] = None

    def start(self) -> bool:
        if not self.api_key:
            self._last_error = "AISSTREAM_API_KEY not set"
            return False
        if self._thread and self._thread.is_alive():
            return True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()

    def status(self) -> Dict[str, Optional[float]]:
        now = time.time()
        last_age_s = None
        if self._last_message_ts is not None:
            last_age_s = max(0.0, now - self._last_message_ts)
        return {
            "connected": self._connected,
            "last_message_age_s": last_age_s,
            "report_count": self._report_count(),
            "last_error": self._last_error,
        }

    def subscription_payload(self) -> Dict[str, object]:
        return {
            "Apikey": self.api_key,
            "BoundingBoxes": self.bounding_boxes,
            "FilterMessageTypes": ["PositionReport"],
        }

    def ingest_report(
        self,
        mmsi: int,
        lat: float,
        lng: float,
        sog: float,
        cog: float,
        true_heading: float,
        nav_status: int,
        ts: Optional[float] = None,
    ) -> None:
        if lat is None or lng is None:
            return
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            return
        report = AISPositionReport(
            ts=ts or time.time(),
            mmsi=int(mmsi),
            lat=float(lat),
            lng=float(lng),
            sog=float(sog or 0.0),
            cog=float(cog or 0.0),
            true_heading=float(true_heading or 0.0),
            nav_status=int(nav_status or 0),
        )
        with self._lock:
            self._reports.append(report)
            self._prune_locked(time.time())

    def get_risk(self, lng: float, lat: float, radius_m: Optional[float] = None) -> Dict[str, float]:
        radius_m = float(radius_m or self.default_radius_m)
        now = time.time()
        with self._lock:
            self._prune_locked(now)
            reports = list(self._reports)

        if not reports:
            return {
                "risk_maritime": 0.0,
                "density_score": 0.0,
                "avg_anomaly": 0.0,
                "unique_mmsi": 0.0,
                "report_count": 0.0,
                "window_seconds": float(self.window_seconds),
                "radius_m": float(radius_m),
            }

        filtered: List[AISPositionReport] = []
        for report in reports:
            if haversine_m(report.lng, report.lat, lng, lat) <= radius_m:
                filtered.append(report)

        if not filtered:
            return {
                "risk_maritime": 0.0,
                "density_score": 0.0,
                "avg_anomaly": 0.0,
                "unique_mmsi": 0.0,
                "report_count": 0.0,
                "window_seconds": float(self.window_seconds),
                "radius_m": float(radius_m),
            }

        unique_mmsi = {r.mmsi for r in filtered}
        density_score = min(100.0, (len(unique_mmsi) / 800.0) * 100.0)
        anomaly_scores = [self._anomaly_score(r) for r in filtered]
        avg_anomaly = sum(anomaly_scores) / max(1, len(anomaly_scores))
        risk = min(100.0, 0.4 * density_score + 0.6 * avg_anomaly)

        return {
            "risk_maritime": float(round(risk, 2)),
            "density_score": float(round(density_score, 2)),
            "avg_anomaly": float(round(avg_anomaly, 2)),
            "unique_mmsi": float(len(unique_mmsi)),
            "report_count": float(len(filtered)),
            "window_seconds": float(self.window_seconds),
            "radius_m": float(radius_m),
        }

    def _run_loop(self) -> None:
        asyncio.run(self._run_ws_client())

    async def _run_ws_client(self) -> None:
        try:
            import websockets
        except ImportError as exc:
            self._connected = False
            self._last_error = f"websockets not installed: {exc}"
            return
        backoff_s = 1.0
        payload = self.subscription_payload()
        while not self._stop_event.is_set():
            try:
                async with websockets.connect(self.ws_url, ping_interval=20, ping_timeout=20) as ws:
                    self._connected = True
                    self._last_error = None
                    await ws.send(json.dumps(payload))
                    backoff_s = 1.0
                    while not self._stop_event.is_set():
                        try:
                            msg = await asyncio.wait_for(ws.recv(), timeout=30)
                        except asyncio.TimeoutError:
                            continue
                        self._handle_message(msg)
            except Exception as exc:
                self._connected = False
                self._last_error = str(exc)
                await asyncio.sleep(backoff_s)
                backoff_s = min(backoff_s * 2.0, 30.0)

    def _handle_message(self, msg: str) -> None:
        try:
            payload = json.loads(msg)
        except Exception:
            return
        report = self._extract_position_report(payload)
        if not report:
            return
        self._last_message_ts = time.time()
        self.ingest_report(**report)

    def _extract_position_report(self, payload: Dict[str, object]) -> Optional[Dict[str, float]]:
        if not isinstance(payload, dict):
            return None
        message = payload.get("Message") or payload.get("message")
        msg_type = payload.get("MessageType") or payload.get("messageType")
        report = None
        if isinstance(message, dict):
            report = message.get("PositionReport") or message.get("positionReport")
        if report is None and isinstance(payload.get("PositionReport"), dict):
            report = payload.get("PositionReport")
        if report is None and msg_type != "PositionReport":
            return None
        if not isinstance(report, dict):
            return None

        mmsi = report.get("MMSI") or report.get("mmsi") or payload.get("MMSI")
        lat = report.get("Latitude") or report.get("lat") or report.get("latitude")
        lng = report.get("Longitude") or report.get("lon") or report.get("lng") or report.get("longitude")
        sog = report.get("SOG") or report.get("sog") or 0.0
        cog = report.get("COG") or report.get("cog") or 0.0
        true_heading = report.get("TrueHeading") or report.get("trueHeading") or report.get("Heading") or 0.0
        nav_status = report.get("NavigationalStatus") or report.get("navigationalStatus") or 0

        if mmsi is None or lat is None or lng is None:
            return None

        return {
            "mmsi": int(mmsi),
            "lat": float(lat),
            "lng": float(lng),
            "sog": float(sog or 0.0),
            "cog": float(cog or 0.0),
            "true_heading": float(true_heading or 0.0),
            "nav_status": int(nav_status or 0),
        }

    def _prune_locked(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._reports and self._reports[0].ts < cutoff:
            self._reports.popleft()

    def _report_count(self) -> int:
        with self._lock:
            return len(self._reports)

    @staticmethod
    def _anomaly_score(report: AISPositionReport) -> float:
        if report.sog < 0.5 and report.nav_status not in {0, 1, 5}:
            return 100.0
        if report.sog < 0.5 and report.nav_status in {0, 1, 5}:
            return 30.0
        if abs(report.cog - report.true_heading) > 30.0 and report.sog > 3.0:
            return 50.0
        return 0.0
