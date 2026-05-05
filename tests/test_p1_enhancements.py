from fastapi.testclient import TestClient
from shapely.geometry import Polygon

import utm_core_api as api


client = TestClient(api.app)


def setup_module() -> None:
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
    api.compute_weather_risk_score = lambda: (0, [])


def _payload() -> dict:
    return {
        "start_lng": 114.096,
        "start_lat": 22.305,
        "end_lng": 114.114,
        "end_lat": 22.305,
        "vehicle_alt_m": 120,
        "corridor_width_m": 80,
        "use_dynamic_zones": True,
        "high_risk_weight": 8.0,
        "vehicle_speed_mps": 15.0,
        "return_alternatives": True,
        "max_alternatives": 3,
    }


def test_routing_plan_returns_candidates_and_metrics() -> None:
    r = client.post("/api/v1/routing/plan", json=_payload())
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"

    data = body["data"]
    assert "candidates" in data
    assert isinstance(data["candidates"], list)
    assert len(data["candidates"]) >= 1

    first = data["candidates"][0]
    assert "distance_m" in first
    assert "estimated_flight_time_s" in first
    assert "safety_score" in first
    assert first["route"]["type"] == "LineString"

    meta = data["meta"]
    assert meta["candidate_count"] >= 1
    assert meta["distance_m"] > 0
    assert meta["estimated_flight_time_s"] > 0

