import os
import sys
import time

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from maritime_risk_engine import MaritimeRiskEngine


def parse_bboxes(value: str):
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


def seed_samples(engine: MaritimeRiskEngine, lat: float, lng: float) -> None:
    samples = [
        (123456789, lat + 0.002, lng + 0.002, 0.2, 10.0, 55.0, 2),
        (123456780, lat + 0.001, lng - 0.001, 0.1, 5.0, 45.0, 0),
        (123456781, lat - 0.002, lng + 0.0005, 4.5, 88.0, 120.0, 0),
        (123456782, lat - 0.003, lng - 0.0015, 8.5, 200.0, 170.0, 5),
        (123456783, lat + 0.004, lng + 0.001, 0.3, 10.0, 10.0, 3),
    ]
    now = time.time()
    for mmsi, rlat, rlng, sog, cog, true_heading, nav_status in samples:
        engine.ingest_report(
            mmsi=mmsi,
            lat=rlat,
            lng=rlng,
            sog=sog,
            cog=cog,
            true_heading=true_heading,
            nav_status=nav_status,
            ts=now,
        )


def main() -> int:
    lat = float(os.getenv("TARGET_LAT", "22.3"))
    lng = float(os.getenv("TARGET_LNG", "114.17"))

    print("[offline] seeding sample AIS reports...")
    offline_engine = MaritimeRiskEngine(
        api_key="",
        bounding_boxes=[[[0.0, 0.0], [0.0, 0.0]]],
        window_seconds=300,
        default_radius_m=2500.0,
    )
    seed_samples(offline_engine, lat, lng)
    offline_risk = offline_engine.get_risk(lng=lng, lat=lat)
    print("[offline] risk:", offline_risk)

    if "--live" not in sys.argv:
        return 0

    api_key = os.getenv("AISSTREAM_API_KEY", "").strip()
    if not api_key:
        print("[live] AISSTREAM_API_KEY not set; skipping live test")
        return 0

    print("[live] connecting to AISstream...")
    live_engine = MaritimeRiskEngine(
        api_key=api_key,
        bounding_boxes=parse_bboxes(os.getenv("AISSTREAM_BBOXES", "21.5,113.8,22.6,114.5")),
        window_seconds=int(os.getenv("AISSTREAM_WINDOW_S", "300")),
        default_radius_m=float(os.getenv("AISSTREAM_RADIUS_M", "2000")),
        ws_url=os.getenv("AISSTREAM_WS_URL", "wss://stream.aisstream.io/v0/stream"),
    )
    live_engine.start()
    time.sleep(15)
    live_risk = live_engine.get_risk(lng=lng, lat=lat)
    print("[live] risk:", live_risk)
    print("[live] status:", live_engine.status())
    live_engine.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
