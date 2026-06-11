from fastapi.testclient import TestClient

import utm_core_api as api


client = TestClient(api.app)


def _path() -> list:
    return [
        [22.305, 114.096, 120],
        [22.305, 114.104, 120],
        [22.305, 114.114, 120],
    ]


def test_phase6_geofence_generation_contract() -> None:
    r = client.post(
        "/api/v1/utm/geofence",
        json={
            "path": _path(),
            "route_buffer_m": 200,
            "horizontal_buffer_m": 25,
            "height_margin_m": 20,
            "corridor_width_m": 100,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["geofences"]["type"] == "FeatureCollection"
    assert body["corridor"]["type"] == "FeatureCollection"
    assert body["summary"]["building_candidates"] >= 1

    feature = body["geofences"]["features"][0]
    props = feature["properties"]
    assert props["top_alt_m"] == props["building_height_m"] + 20
    assert 15 <= props["horizontal_buffer_m"] <= 30
    assert props["required_horizontal_clearance_m"] == 50
    assert props["required_vertical_clearance_m"] == 30
    assert feature["geometry"]["type"] in {"Polygon", "MultiPolygon"}


def test_phase6_geofence_geometry_uses_3d_coordinates() -> None:
    result = api.build_utm_geofences(api.UTMGeofenceRequest(path=_path()))
    assert result["status"] == "success"

    feature = result["geofences"]["features"][0]
    coords = feature["geometry"]["coordinates"]
    if feature["geometry"]["type"] == "Polygon":
        first = coords[0][0]
    else:
        first = coords[0][0][0]
    assert len(first) == 3
    assert first[2] == feature["properties"]["top_alt_m"]
