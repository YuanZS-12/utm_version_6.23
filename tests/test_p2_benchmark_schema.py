import sys
from pathlib import Path

from shapely.geometry import Polygon

import utm_core_api as api


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from p2_benchmark import run_benchmark  # noqa: E402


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


def test_benchmark_schema() -> None:
    out = run_benchmark(rounds=1, scenario_ids=["normal_uav"])
    assert out["status"] == "success"
    b = out["benchmark"]
    assert b["run_count"] == 1
    assert "pass_rate" in b
    assert "latency_ms" in b
    assert "p95" in b["latency_ms"]
    assert isinstance(out["runs"], list)

