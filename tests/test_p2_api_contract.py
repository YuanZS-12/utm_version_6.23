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


def test_p2_scenario_catalog_contract() -> None:
    r = client.get("/api/v1/p2/scenarios")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["count"] >= 2
    assert isinstance(body["scenarios"], list)


def test_p2_run_single_scenario_success() -> None:
    r = client.post("/api/v1/p2/scenarios/run", json={"scenario_id": "normal_uav"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"

    result = body["result"]
    assert result["scenario_id"] == "normal_uav"
    assert "kpi" in result
    assert "checks" in result
    assert result["plan"]["status"] == "success"
    assert result["kpi"]["candidate_count"] >= 1


def test_p2_replay_summary_contract() -> None:
    r = client.post(
        "/api/v1/p2/scenarios/replay",
        json={"scenario_ids": ["normal_uav", "dynamic_evtol"], "repeat": 1},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["summary"]["run_count"] == 2
    assert "pass_rate" in body["summary"]
    assert isinstance(body["runs"], list)


def test_p2_unknown_scenario_error() -> None:
    r = client.post("/api/v1/p2/scenarios/run", json={"scenario_id": "not-exist"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "error"
    assert "Unknown scenario_id" in body["message"]

