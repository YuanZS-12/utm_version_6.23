import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from generate_p2_report import build_report_md  # noqa: E402


def test_build_report_md_contains_key_sections() -> None:
    sample = {
        "benchmark": {
            "scenario_ids": ["normal_uav", "dynamic_evtol"],
            "run_count": 4,
            "pass_count": 3,
            "pass_rate": 0.75,
            "latency_ms": {"p50": 20.0, "p95": 42.0, "avg": 24.2, "median": 22.0},
        }
    }
    md = build_report_md(sample)
    assert "# P2 自动化报告" in md
    assert "## 1. 回放与通过率" in md
    assert "## 2. 规划延迟（ms）" in md
    assert "normal_uav" in md
    assert "dynamic_evtol" in md

