import os
import sys
import time

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from event_risk_engine import EventRecord, EventRiskEngine


def main() -> int:
    engine = EventRiskEngine()
    now = time.time()
    events = [
        EventRecord(ts_epoch_s=now - 3600, lat=22.305, lng=114.168, theme_tokens=["PROTEST"]),
        EventRecord(ts_epoch_s=now - 7200, lat=22.315, lng=114.158, theme_tokens=["DISASTER", "FIRE"]),
        EventRecord(ts_epoch_s=now - 18000, lat=None, lng=None, theme_tokens=["ACCIDENT"]),
    ]
    lat = float(os.getenv("TARGET_LAT", "22.304"))
    lng = float(os.getenv("TARGET_LNG", "114.168"))

    risk, meta = engine._score_events(lat, lng, events)
    print("[offline] event risk:", {"risk_event": round(risk, 2), **meta, "event_count": len(events)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

