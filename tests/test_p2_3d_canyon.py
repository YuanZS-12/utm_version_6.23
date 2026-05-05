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


def test_3d_canyon_plan_emits_motion_profile_with_speed_and_yaw() -> None:
    r = client.post("/api/v1/routing/plan", json=_payload())
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"

    data = body["data"]
    motion = data["motion_profile"]
    assert isinstance(motion, list)
    assert len(motion) >= 5

    first = motion[0]
    assert {"x_m", "y_m", "z_m", "speed_mps", "yaw_deg", "t_s"}.issubset(first.keys())
    assert all("x_m" in p and "y_m" in p and "z_m" in p for p in motion)
    assert all("speed_mps" in p and "yaw_deg" in p for p in motion)

    z_values = [float(p["z_m"]) for p in motion]
    speed_values = [float(p["speed_mps"]) for p in motion]
    yaw_values = [float(p["yaw_deg"]) for p in motion]

    assert max(z_values) - min(z_values) > 1.0
    assert max(speed_values) > min(speed_values)
    assert max(yaw_values) - min(yaw_values) >= 0.0
    assert data["meta"]["space_mode"] == "3d_canyon"
    assert data["meta"]["motion_profile_points"] == len(motion)
    assert data["meta"]["min_clearance_m"] >= 0.0


def test_urban_buildings_endpoint_returns_3d_volumes() -> None:
    r = client.get("/api/v1/urban/buildings")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["count"] > 0

    scene = body["scene"]
    assert scene["building_count"] >= 1
    assert scene["bridge_count"] >= 1

    fc = body["data"]
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) >= 1
    props = fc["features"][0]["properties"]
    assert "height_m" in props
    assert "z_min_m" in props
    assert "z_max_m" in props

