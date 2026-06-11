import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import utm_core_api as api


def main() -> int:
    path = [
        [22.305, 114.096, 120],
        [22.305, 114.104, 120],
        [22.305, 114.114, 120],
    ]
    result = api.build_utm_geofences(
        api.UTMGeofenceRequest(
            path=path,
            route_buffer_m=float(os.getenv("ROUTE_BUFFER_M", "200")),
            horizontal_buffer_m=float(os.getenv("HORIZONTAL_BUFFER_M", "25")),
            height_margin_m=float(os.getenv("HEIGHT_MARGIN_M", "20")),
            corridor_width_m=float(os.getenv("CORRIDOR_WIDTH_M", "100")),
        )
    )
    print("[offline] phase6 geofence status:", result["status"])
    print("[offline] summary:", result.get("summary"))
    print("[offline] geofence_count:", len((result.get("geofences") or {}).get("features", [])))
    print("[offline] clearance_issues:", len(result.get("clearance_issues", [])))
    return 0 if result["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
