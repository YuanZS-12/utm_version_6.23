from fastapi.testclient import TestClient
from shapely.geometry import Point, Polygon

import utm_core_api as api


client = TestClient(api.app)


def setup_module() -> None:
    api.compute_weather_risk_score = lambda: (0, [])
    api.RAW_GEOJSON_DATA = {"type": "FeatureCollection", "features": []}
    api.NO_FLY_POLYGONS = [
        Polygon(
            [
                (114.104, 22.302),
                (114.108, 22.302),
                (114.108, 22.308),
                (114.104, 22.308),
                (114.104, 22.302),
            ]
        )
    ]


def test_phase5_utm_route_contract_and_future_fields() -> None:
    r = client.get(
        "/api/v1/utm/route",
        params={
            "origin_lat": 22.305,
            "origin_lng": 114.096,
            "dest_lat": 22.305,
            "dest_lng": 114.114,
            "alt": 120,
            "grid_resolution_m": 50,
            "alternatives": 3,
            "use_dynamic_zones": False,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert 2 <= len(body["routes"]) <= 3
    assert body["meta"]["algorithm"] == "phase5_2d_grid_astar"
    assert body["meta"]["grid_resolution_m"] == 50.0

    route = body["routes"][0]
    assert {"path", "risk_score", "weather", "eta_s", "distance_km", "geofences"} <= set(route)
    assert route["geofences"] == []
    assert all(len(point) == 3 for point in route["path"])


def test_phase5_astar_avoids_no_fly_zone_points() -> None:
    result = api.build_phase5_routes(
        origin_lat=22.305,
        origin_lng=114.096,
        dest_lat=22.305,
        dest_lng=114.114,
        alt=120,
        grid_resolution_m=50,
        alternatives=3,
        use_dynamic_zones=False,
    )
    assert result["status"] == "success"

    nfz = api.NO_FLY_POLYGONS[0]
    for route in result["routes"]:
        assert route["distance_km"] > 0
        assert route["eta_s"] > 0
        for lat, lng, _alt in route["path"]:
            assert not nfz.contains(Point(lng, lat))
