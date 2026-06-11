from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    html = (ROOT / "cesium_dashboard.html").read_text(encoding="utf-8")
    required = [
        "utm_selected_route",
        "utm_selected_geofences",
        "loadSelectedRouteFromPhase7",
        "phase7PathToLngLatAlt",
        "buildPhase8PlanFromSelectedRoute",
        "renderPhase8Geofences",
        "/api/v1/utm/geofence",
        "SampledPositionProperty",
        "START NAVIGATION",
        "flight-hud",
        "route_3d",
        "motion_profile",
    ]
    missing = [token for token in required if token not in html]
    if missing:
        print("[phase8] missing:", ", ".join(missing))
        return 1
    print("[phase8] 3d simulation contract ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
