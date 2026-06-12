from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    html = (ROOT / "cesium_dashboard.html").read_text(encoding="utf-8")
    required = [
        "utm_selected_route",
        "utm_selected_geofences",
        "114.1588, 22.2879",
        "114.1618, 22.2773",
        "value=\"220\"",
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
        "HK_RECT",
        "113.8",
        "114.5",
        "HK_CAMERA_MIN_HEIGHT_M",
        "HK_CAMERA_MAX_HEIGHT_M",
        "addHongKongCesiumMask",
        "Hong Kong outside mask",
        "screenSpaceCameraController.minimumZoomDistance",
        "screenSpaceCameraController.maximumZoomDistance",
        "parseStored2DMapState",
        "utm_2d_map_state",
        "STORED_2D_MAP_STATE",
        "setNavigationButtonsReady",
        "GENERATING ROUTE...",
        "LOADING 2D ROUTE...",
        "导航运行中",
        "createAirCorridorEntity",
        "Air Corridor",
        "buildSafeFlightPlan3D",
        "maxGeofenceTopAltitudeM",
        "altitude_policy",
        "route_building_geofence",
        "Cesium.CornerType.ROUNDED",
        "extrudedHeight",
        "phase8GeofenceIndex",
        "getBuildingGeofenceRiskAt",
        "countRouteBuildingGeofenceIntersections",
        "BUILDING GEOFENCE RISK",
        "btn-pause-navigation",
        "toggleNavigationPause",
        "navigationPaused",
        "RESUME / 继续",
        "走廊和 geofence 保持显示",
    ]
    missing = [token for token in required if token not in html]
    if missing:
        print("[phase8] missing:", ", ".join(missing))
        return 1
    forbidden = ["label: { text: 'UAV'"]
    present = [token for token in forbidden if token in html]
    if present:
        print("[phase8] forbidden:", ", ".join(present))
        return 1
    print("[phase8] 3d simulation contract ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
