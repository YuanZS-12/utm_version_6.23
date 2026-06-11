import time

from maritime_risk_engine import MaritimeRiskEngine


def _engine() -> MaritimeRiskEngine:
    return MaritimeRiskEngine(
        api_key="test-key",
        bounding_boxes=[[[21.5, 113.8], [22.6, 114.5]]],
        window_seconds=300,
        default_radius_m=2500.0,
    )


def test_subscription_payload_matches_prompt_and_uses_env_value() -> None:
    engine = _engine()
    payload = engine.subscription_payload()

    assert payload == {
        "Apikey": "test-key",
        "BoundingBoxes": [[[21.5, 113.8], [22.6, 114.5]]],
        "FilterMessageTypes": ["PositionReport"],
    }


def test_maritime_risk_formula_and_distance_filter() -> None:
    engine = _engine()
    now = time.time()
    target_lat = 22.3
    target_lng = 114.17

    engine.ingest_report(1001, target_lat, target_lng, sog=0.2, cog=10, true_heading=15, nav_status=2, ts=now)
    engine.ingest_report(1002, target_lat + 0.001, target_lng, sog=0.2, cog=10, true_heading=15, nav_status=0, ts=now)
    engine.ingest_report(1003, target_lat + 0.002, target_lng, sog=5.0, cog=80, true_heading=120, nav_status=0, ts=now)
    engine.ingest_report(9999, target_lat + 1.0, target_lng + 1.0, sog=0.1, cog=0, true_heading=90, nav_status=2, ts=now)

    risk = engine.get_risk(lng=target_lng, lat=target_lat, radius_m=2500.0)

    assert risk["unique_mmsi"] == 3.0
    assert risk["density_score"] == 0.38
    assert risk["avg_anomaly"] == 60.0
    assert risk["risk_maritime"] == 36.15


def test_maritime_sliding_window_prunes_expired_reports() -> None:
    engine = _engine()
    now = time.time()
    engine.ingest_report(1001, 22.3, 114.17, sog=0.2, cog=10, true_heading=15, nav_status=2, ts=now - 400)
    engine.ingest_report(1002, 22.3, 114.17, sog=0.2, cog=10, true_heading=15, nav_status=2, ts=now)

    risk = engine.get_risk(lng=114.17, lat=22.3, radius_m=2500.0)

    assert risk["unique_mmsi"] == 1.0
    assert risk["report_count"] == 1.0
