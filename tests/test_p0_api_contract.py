from fastapi.testclient import TestClient
from shapely.geometry import Polygon

import utm_core_api as api


client = TestClient(api.app)


def _seed_test_data() -> None:
    api.RAW_GEOJSON_DATA = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"zone_name": "T1"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [114.10, 22.30],
                            [114.11, 22.30],
                            [114.11, 22.31],
                            [114.10, 22.31],
                            [114.10, 22.30],
                        ]
                    ],
                },
            }
        ],
    }
    api.NO_FLY_POLYGONS = [
        Polygon(
            [
                (114.10, 22.30),
                (114.11, 22.30),
                (114.11, 22.31),
                (114.10, 22.31),
                (114.10, 22.30),
            ]
        )
    ]


def _mock_weather() -> tuple[int, list[str]]:
    return 50, ["雷暴警告"]


def setup_module() -> None:
    _seed_test_data()
    api.compute_weather_risk_score = _mock_weather


def test_nfz_list_and_detail() -> None:
    r = client.get("/api/v1/nfz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["count"] >= 1

    zone_id = body["data"]["features"][0]["properties"]["zone_id"]
    d = client.get(f"/api/v1/nfz/{zone_id}")
    assert d.status_code == 200
    assert d.json()["status"] == "success"


def test_hrz_and_airspace_status() -> None:
    r = client.get("/api/v1/hrz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert "data" in body

    s = client.get("/api/v1/airspace/status")
    assert s.status_code == 200
    sb = s.json()
    assert sb["status"] == "success"
    assert "summary" in sb
    assert "overall_risk_level" in sb["summary"]
    assert "nfz_count" in sb["summary"]
    assert "hrz_count" in sb["summary"]


def test_safety_score_and_alerts() -> None:
    payload = {
        "location": {"lat": 22.305, "lon": 114.105, "alt": 120},
        "use_dynamic_zones": True,
    }
    r = client.post("/api/v1/safety-score", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert 0 <= body["safety_score"] <= 100
    assert "factors" in body

    a = client.get("/api/v1/alerts")
    assert a.status_code == 200
    ab = a.json()
    assert ab["status"] == "success"
    assert "count" in ab


def test_safety_score_invalid_weights() -> None:
    bad_key_payload = {
        "location": {"lat": 22.305, "lon": 114.105, "alt": 120},
        "weights": {"weather": 0.5, "unknown_factor": 0.5},
    }
    r1 = client.post("/api/v1/safety-score", json=bad_key_payload)
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["status"] == "error"
    assert "Unknown weight keys" in b1["message"]

    zero_sum_payload = {
        "location": {"lat": 22.305, "lon": 114.105, "alt": 120},
        "weights": {"weather": 0, "crowd_density": 0},
    }
    r2 = client.post("/api/v1/safety-score", json=zero_sum_payload)
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["status"] == "error"
    assert "weights sum must be > 0" in b2["message"]


