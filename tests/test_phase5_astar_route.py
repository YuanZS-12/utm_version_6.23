from fastapi.testclient import TestClient
from shapely.geometry import LineString, Point, Polygon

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
    assert body["meta"]["algorithm"] == "phase5_voxel_grid_astar"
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


def test_phase5_rejects_start_or_end_inside_no_fly_zone() -> None:
    result = api.build_phase5_routes(
        origin_lat=22.305,
        origin_lng=114.106,
        dest_lat=22.305,
        dest_lng=114.114,
        alt=120,
        grid_resolution_m=50,
        alternatives=3,
        use_dynamic_zones=False,
    )

    assert result["status"] == "failed"
    assert result["message"] == "START point is inside a no-fly zone"
    assert result["meta"]["endpoint_validation"]["start_inside_nofly"] is True


def test_phase5_routes_around_no_fly_zone_when_endpoints_are_clear() -> None:
    result = api.build_phase5_routes(
        origin_lat=22.305,
        origin_lng=114.096,
        dest_lat=22.305,
        dest_lng=114.114,
        alt=120,
        grid_resolution_m=100,
        alternatives=3,
        use_dynamic_zones=False,
    )

    assert result["status"] == "success"
    assert result["routes"]
    nfz = api.NO_FLY_POLYGONS[0]
    for route in result["routes"]:
        for lat, lng, _alt in route["path"]:
            assert not nfz.contains(Point(lng, lat))


def test_phase5_route_geometry_does_not_cross_no_fly_zone() -> None:
    result = api.build_phase5_routes(
        origin_lat=22.305,
        origin_lng=114.096,
        dest_lat=22.305,
        dest_lng=114.114,
        alt=120,
        grid_resolution_m=100,
        alternatives=3,
        use_dynamic_zones=False,
    )

    assert result["status"] == "success"
    nfz = api.NO_FLY_POLYGONS[0]
    for route in result["routes"]:
        route_line = LineString([(lng, lat) for lat, lng, _alt in route["path"]])
        assert not route_line.intersects(nfz)
        assert route["metadata"]["nofly_validation"]["line_intersects_nofly"] is False
        assert route["metadata"]["nofly_validation"]["corridor_intersects_nofly"] is False


def test_phase5_route_preserves_requested_endpoints_with_real_hk_nfz() -> None:
    backup_geojson = api.RAW_GEOJSON_DATA
    backup_polygons = list(api.NO_FLY_POLYGONS)
    try:
        api.RAW_GEOJSON_DATA = None
        api.NO_FLY_POLYGONS = []
        api.load_real_nofly_zones()
        result = api.build_phase5_routes(
            origin_lat=22.275992,
            origin_lng=114.180078,
            dest_lat=22.274314,
            dest_lng=114.183447,
            alt=120,
            grid_resolution_m=100,
            alternatives=1,
            use_dynamic_zones=True,
        )
    finally:
        api.RAW_GEOJSON_DATA = backup_geojson
        api.NO_FLY_POLYGONS = backup_polygons

    assert result["status"] == "success"
    route = result["routes"][0]
    assert route["path"][0] == [22.275992, 114.180078, 120]
    assert route["path"][-1] == [22.274314, 114.183447, 120]
    assert route["metadata"]["endpoint_adjustment"]["planned_end_lnglat"] == [114.183447, 22.274314]


def test_phase5_routes_when_safe_grid_snap_would_make_endpoint_segment_cross_nfz() -> None:
    api.NO_FLY_POLYGONS = [
        Polygon(
            [
                (114.16463046054702, 22.27983641771999),
                (114.166816819571, 22.27983641771999),
                (114.166816819571, 22.282237537332904),
                (114.16463046054702, 22.282237537332904),
                (114.16463046054702, 22.27983641771999),
            ]
        )
    ]

    result = api.build_phase5_routes(
        origin_lat=22.2805,
        origin_lng=114.1645,
        dest_lat=22.284,
        dest_lng=114.164,
        alt=120,
        grid_resolution_m=100,
        alternatives=1,
        use_dynamic_zones=False,
    )

    assert result["status"] == "success"
    route = result["routes"][0]
    route_line = LineString([(lng, lat) for lat, lng, _alt in route["path"]])
    assert not route_line.intersects(api.NO_FLY_POLYGONS[0])
    assert route["metadata"]["endpoint_adjustment"]["start_adjusted"] is True


def test_moderate_weather_expands_high_risk_not_hard_no_fly() -> None:
    original = api.compute_weather_risk_score
    try:
        api.compute_weather_risk_score = lambda: (50, ["雷暴警告"])
        wx = api.get_weather_context()
    finally:
        api.compute_weather_risk_score = original

    assert wx["level"] == "MODERATE"
    assert wx["nofly_extra_m"] == 0.0
    assert wx["highrisk_extra_m"] > 0.0


def _route_point_inside_obstacle(point: list, scene: dict, vertical_clearance_m: float = 0.0) -> bool:
    lat, lng, alt = point
    x_m, y_m = api.lonlat_to_local_xy_m(lng, lat, scene["origin_lng"], scene["origin_lat"])
    u_m, v_m = api._xy_to_uv(x_m, y_m, scene["axis"], scene["perp"])
    for obstacle in scene.get("obstacles", []):
        rect = obstacle["footprint_uv"]
        if api._point_in_rect_uv(u_m, v_m, rect) and alt <= obstacle["z_max_m"] + vertical_clearance_m:
            return True
    return False


def test_phase5_route_metadata_reports_voxel_building_collision_policy() -> None:
    result = api.build_phase5_routes(
        origin_lat=22.305,
        origin_lng=114.096,
        dest_lat=22.305,
        dest_lng=114.114,
        alt=45,
        grid_resolution_m=50,
        alternatives=1,
        use_dynamic_zones=False,
    )

    assert result["status"] == "success"
    meta = result["meta"]
    assert meta["collision_policy"] == "voxel_building_volume"
    assert meta["obstacle_count"] > 0
    assert meta["post_smoothing_collision_check"] == "passed"
    assert meta["voxel_grid"]["z_layers"] >= 1


def test_phase5_routes_do_not_enter_building_or_bridge_volumes() -> None:
    result = api.build_phase5_routes(
        origin_lat=22.305,
        origin_lng=114.096,
        dest_lat=22.305,
        dest_lng=114.114,
        alt=45,
        grid_resolution_m=40,
        alternatives=3,
        use_dynamic_zones=False,
    )

    assert result["status"] == "success"
    scene = result["meta"]["urban_scene"]
    assert scene["obstacles"]
    for route in result["routes"]:
        assert route["metadata"]["collision_policy"] == "voxel_building_volume"
        assert route["metadata"]["post_smoothing_collision_check"] == "passed"
        for point in route["path"]:
            assert not _route_point_inside_obstacle(point, scene, vertical_clearance_m=0.0)
