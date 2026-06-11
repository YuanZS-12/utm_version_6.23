import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from shapely.geometry import Polygon

import utm_core_api as api


def main() -> int:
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
    result = api.build_phase5_routes(
        origin_lat=float(os.getenv("ORIGIN_LAT", "22.305")),
        origin_lng=float(os.getenv("ORIGIN_LNG", "114.096")),
        dest_lat=float(os.getenv("DEST_LAT", "22.305")),
        dest_lng=float(os.getenv("DEST_LNG", "114.114")),
        alt=float(os.getenv("ALT_M", "120")),
        grid_resolution_m=float(os.getenv("GRID_M", "50")),
        alternatives=3,
        use_dynamic_zones=False,
    )
    print("[offline] phase5 route status:", result["status"])
    print("[offline] phase5 meta:", result["meta"])
    for route in result["routes"]:
        print(
            "[offline] route:",
            {
                "route_id": route["route_id"],
                "rank": route["rank"],
                "strategy": route["strategy"],
                "points": len(route["path"]),
                "risk_score": route["risk_score"],
                "distance_km": route["distance_km"],
                "eta_min": route["eta_min"],
            },
        )
    return 0 if result["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
