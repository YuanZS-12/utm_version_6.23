import argparse
import json
import sys
from pathlib import Path
from statistics import median
from typing import Any, Dict, List

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import utm_core_api as api


def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = int(round((len(s) - 1) * p))
    idx = max(0, min(len(s) - 1, idx))
    return float(s[idx])


def run_benchmark(rounds: int = 5, scenario_ids: List[str] | None = None) -> Dict[str, Any]:
    client = TestClient(api.app)

    catalog_resp = client.get("/api/v1/p2/scenarios").json()
    all_ids = [x["scenario_id"] for x in catalog_resp.get("scenarios", [])]
    target_ids = scenario_ids or all_ids

    runs: List[Dict[str, Any]] = []
    for _ in range(max(1, rounds)):
        for sid in target_ids:
            r = client.post("/api/v1/p2/scenarios/run", json={"scenario_id": sid}).json()
            if r.get("status") != "success":
                runs.append({"scenario_id": sid, "status": "error", "message": r.get("message")})
                continue
            one = r.get("result", {})
            one["status"] = "success"
            runs.append(one)

    latencies = [float(r.get("planning_latency_ms", 0.0)) for r in runs if r.get("status") == "success"]
    pass_count = sum(1 for r in runs if r.get("passed") is True)

    return {
        "status": "success",
        "benchmark": {
            "rounds": max(1, rounds),
            "scenario_ids": target_ids,
            "run_count": len(runs),
            "pass_count": pass_count,
            "pass_rate": round(pass_count / max(1, len(runs)), 4),
            "latency_ms": {
                "p50": round(percentile(latencies, 0.50), 2),
                "p95": round(percentile(latencies, 0.95), 2),
                "avg": round(sum(latencies) / max(1, len(latencies)), 2),
                "median": round(median(latencies), 2) if latencies else 0.0,
            },
        },
        "runs": runs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run P2 benchmark and export JSON report.")
    parser.add_argument("--rounds", type=int, default=5, help="Replay rounds per scenario")
    parser.add_argument(
        "--scenario",
        action="append",
        dest="scenarios",
        help="Scenario id to include (can repeat). Default: all",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="docs/p2_benchmark_baseline.json",
        help="Output JSON path",
    )
    args = parser.parse_args()

    result = run_benchmark(rounds=args.rounds, scenario_ids=args.scenarios)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"P2 benchmark written to {out_path}")


if __name__ == "__main__":
    main()

