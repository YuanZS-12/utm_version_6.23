import time

from event_risk_engine import EventRecord, EventRiskEngine


def test_event_topic_weight_and_decay_scoring() -> None:
    engine = EventRiskEngine(api_url="", half_life_hours=24.0)
    now = time.time()
    events = [
        EventRecord(ts_epoch_s=now, lat=22.304, lng=114.168, theme_tokens=["PROTEST"]),
        EventRecord(ts_epoch_s=now - 24 * 3600, lat=22.314, lng=114.178, theme_tokens=["FIRE"]),
        EventRecord(ts_epoch_s=now, lat=None, lng=None, theme_tokens=["ACCIDENT"]),
    ]

    risk, meta = engine._score_events(22.304, 114.168, events)

    assert 0.0 < risk <= 100.0
    assert meta["max_topic_weight"] == 70.0
    assert meta["avg_distance_m"] > 0.0
    assert meta["avg_age_h"] >= 7.0


def test_gdelt_cache_reuses_recent_result() -> None:
    engine = EventRiskEngine(api_url="mock", cache_ttl_s=60, min_interval_s=8)
    calls = {"count": 0}

    def fake_fetch_and_score(lat: float, lng: float, radius_km: float) -> dict:
        calls["count"] += 1
        return {
            "risk_event": 42.0,
            "event_count": 1.0,
            "max_topic_weight": 70.0,
            "avg_distance_m": 0.0,
            "avg_age_h": 0.0,
        }

    engine._fetch_and_score = fake_fetch_and_score

    first = engine.get_risk(22.304, 114.168, radius_km=10.0)
    second = engine.get_risk(22.304, 114.168, radius_km=10.0)

    assert first == second
    assert calls["count"] == 1


def test_gdelt_min_interval_blocks_uncached_request() -> None:
    engine = EventRiskEngine(api_url="mock", cache_ttl_s=60, min_interval_s=60)
    calls = {"count": 0}

    def fake_fetch_and_score(lat: float, lng: float, radius_km: float) -> dict:
        calls["count"] += 1
        return {
            "risk_event": 35.0,
            "event_count": 1.0,
            "max_topic_weight": 60.0,
            "avg_distance_m": 0.0,
            "avg_age_h": 0.0,
        }

    engine._fetch_and_score = fake_fetch_and_score

    first = engine.get_risk(22.304, 114.168, radius_km=10.0)
    second = engine.get_risk(22.400, 114.200, radius_km=10.0)

    assert first["risk_event"] == 35.0
    assert second["risk_event"] == 0.0
    assert engine.status()["last_error"] == "rate_limited"
    assert calls["count"] == 1
