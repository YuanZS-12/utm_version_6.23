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


def _route_payload() -> dict:
    return {
        "start_lng": 114.096,
        "start_lat": 22.305,
        "end_lng": 114.114,
        "end_lat": 22.305,
        "vehicle_alt_m": 120,
        "corridor_width_m": 80,
        "use_dynamic_zones": True,
        "high_risk_weight": 8.0,
    }


def test_routing_plan_contract_success() -> None:
    r = client.post("/api/v1/routing/plan", json=_route_payload())
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"

    data = body["data"]
    assert "route" in data
    assert "route_3d" in data
    assert "corridor" in data
    assert "meta" in data

    route_coords = data["route"]["features"][0]["geometry"]["coordinates"]
    route3d_coords = data["route_3d"]["features"][0]["geometry"]["coordinates"]
    assert len(route_coords) >= 2
    assert len(route3d_coords) >= len(route_coords)
    assert all(len(p) == 3 for p in route3d_coords)


def test_corridor_alias_contract_success() -> None:
    r = client.post("/api/v1/corridor", json=_route_payload())
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert "route" in body["data"]
    assert "corridor" in body["data"]


def test_geofence_check_ok_with_planned_corridor() -> None:
    plan = client.post("/api/v1/routing/plan", json=_route_payload()).json()
    assert plan["status"] == "success"

    c = plan["data"]["route_3d"]["features"][0]["geometry"]["coordinates"][0]
    corridor = plan["data"]["corridor"]

    payload = {
        "position": {"lng": c[0], "lat": c[1], "alt_m": c[2]},
        "corridor_geojson": corridor,
        "alt_min_m": c[2] - 60,
        "alt_max_m": c[2] + 60,
        "use_dynamic_zones": True,
    }
    r = client.post("/api/v1/geofence/check", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["ok"] is True


def test_geofence_check_rejects_invalid_corridor_geojson() -> None:
    payload = {
        "position": {"lng": 114.095, "lat": 22.305, "alt_m": 120},
        "corridor_geojson": {},
        "alt_min_m": 80,
        "alt_max_m": 180,
        "use_dynamic_zones": False,
    }
    r = client.post("/api/v1/geofence/check", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "error"
    assert "message" in body


def test_routing_plan_failed_when_fully_blocked() -> None:
    backup = list(api.NO_FLY_POLYGONS)
    try:
        api.NO_FLY_POLYGONS = [
            Polygon(
                [
                    (113.9, 22.2),
                    (114.3, 22.2),
                    (114.3, 22.5),
                    (113.9, 22.5),
                    (113.9, 22.2),
                ]
            )
        ]
        r = client.post("/api/v1/routing/plan", json=_route_payload())
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "failed"
    finally:
        api.NO_FLY_POLYGONS = backup


def test_conflict_check_success_and_no_overlap_window() -> None:
    payload = {
        "traj_a": [
            {"t_s": 0, "lng": 114.0, "lat": 22.3, "alt_m": 120},
            {"t_s": 20, "lng": 114.01, "lat": 22.31, "alt_m": 120},
        ],
        "traj_b": [
            {"t_s": 30, "lng": 114.0, "lat": 22.3, "alt_m": 120},
            {"t_s": 50, "lng": 114.01, "lat": 22.31, "alt_m": 120},
        ],
    }
    r = client.post("/api/v1/uatm/conflict/check", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["conflict"] is False
    assert body["min_sep_m"] is None
    assert body["t_s"] is None


def test_conflict_check_empty_trajectory_error() -> None:
    payload = {
        "traj_a": [],
        "traj_b": [{"t_s": 0, "lng": 114.0, "lat": 22.3, "alt_m": 120}],
    }
    r = client.post("/api/v1/uatm/conflict/check", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "error"
    assert "Trajectory A/B must not be empty" in body["message"]


def test_conflict_check_multi_reports_pairwise_result() -> None:
    payload = {
        "trajectories": [
            {
                "id": "u1",
                "points": [
                    {"t_s": 0, "lng": 114.0, "lat": 22.3, "alt_m": 120},
                    {"t_s": 20, "lng": 114.02, "lat": 22.3, "alt_m": 120},
                ],
            },
            {
                "id": "u2",
                "points": [
                    {"t_s": 0, "lng": 114.0, "lat": 22.3005, "alt_m": 300},
                    {"t_s": 20, "lng": 114.02, "lat": 22.3005, "alt_m": 300},
                ],
            },
        ]
    }
    r = client.post("/api/v1/uatm/conflict/check_multi", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert "any_conflict" in body
    assert isinstance(body["pairs"], list)
    assert len(body["pairs"]) == 1
    assert body["pairs"][0]["a"] == "u1"
    assert body["pairs"][0]["b"] == "u2"

