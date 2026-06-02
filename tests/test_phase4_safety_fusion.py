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


def test_safety_score_reports_five_source_fusion() -> None:
    r = client.post(
        "/api/v1/safety-score",
        json={"location": {"lat": 22.305, "lon": 114.105, "alt": 120}},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"

    expected = {"weather", "crowd_density", "regulation_distance", "maritime", "event"}
    assert set(body["risk_details"]) == expected
    assert set(body["weights"]) == expected
    assert abs(sum(body["weights"].values()) - 1.0) < 0.01
    assert body["zone_class"] in {"Normal", "High-Risk Zone", "No-Fly Zone"}


def test_risk_heatmap_grid_contract() -> None:
    r = client.get(
        "/api/v1/utm/risk-heatmap",
        params={
            "bbox": "22.300,114.100,22.304,114.104",
            "resolution": 3,
            "alt": 120,
            "use_live_event": False,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"

    data = body["data"]
    assert data["type"] == "GridJSON"
    assert data["resolution"] == 3
    assert len(data["cells"]) == 3
    assert len(data["cells"][0]) == 3

    cell = data["cells"][0][0]
    assert "safety_score" in cell
    assert "risk" in cell
    assert "details" in cell
    assert cell["zone_class"] in {"Normal", "High-Risk Zone", "No-Fly Zone"}
