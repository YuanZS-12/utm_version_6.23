from pathlib import Path


def main() -> int:
    html = Path("dashboard.html").read_text(encoding="utf-8")
    required = [
        "maplibregl.Map",
        "/api/v1/utm/route",
        "origin-search",
        "dest-search",
        "route-list",
        "metric-risk",
        "metric-weather",
        "metric-eta",
        "metric-distance",
        "simulate-btn",
        "view3d-btn",
        "geofences",
        "HONG_KONG_BOUNDS",
        "Central Ferry Pier",
        "Hong Kong Park",
        "22.2879",
        "114.1588",
        "maxBounds",
        "minZoom",
        "maxZoom",
        "isWithinHongKong",
        "pick-origin-btn",
        "pick-dest-btn",
        "setPointPickMode",
        "updatePointFromMapClick",
        "hong-kong-mask",
        "PLANNING...",
        "safeStorageSet",
        "utm_2d_map_state",
        "open3DView",
        "toggle-nofly-btn",
        "/api/v1/zones/dynamic",
        "nofly-fill",
        "nofly-outline",
        "No-fly zones",
        "noFlyZonesVisible",
    ]
    missing = [token for token in required if token not in html]
    if missing:
        print("[phase7] missing:", ", ".join(missing))
        return 1
    print("[phase7] dashboard contract ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
