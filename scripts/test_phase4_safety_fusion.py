import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import utm_core_api as api


def main() -> int:
    point = api.SafetyLocation(lat=22.304, lon=114.168, alt=120.0)
    score = api.compute_safety_score(
        [point],
        use_dynamic_zones=True,
        weights_in=None,
        use_live_event=False,
    )
    print("[offline] safety fusion:", score)

    heatmap = api.build_risk_heatmap(
        bbox="22.300,114.160,22.308,114.172",
        resolution=4,
        alt=120.0,
        use_dynamic_zones=True,
        weights=None,
        use_live_event=False,
    )
    print(
        "[offline] heatmap summary:",
        {
            "type": heatmap["type"],
            "resolution": heatmap["resolution"],
            "summary": heatmap["summary"],
            "thresholds": heatmap["thresholds"],
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
