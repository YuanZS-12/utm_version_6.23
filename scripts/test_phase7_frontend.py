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
        "geofences",
    ]
    missing = [token for token in required if token not in html]
    if missing:
        print("[phase7] missing:", ", ".join(missing))
        return 1
    print("[phase7] dashboard contract ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
