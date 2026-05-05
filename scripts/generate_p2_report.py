import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_report_md(bench: Dict[str, Any]) -> str:
    b = bench.get("benchmark", {})
    lat = b.get("latency_ms", {})
    run_count = b.get("run_count", 0)
    pass_count = b.get("pass_count", 0)
    pass_rate = b.get("pass_rate", 0)
    scenarios = b.get("scenario_ids", [])

    generated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    return "\n".join(
        [
            "# P2 自动化报告",
            "",
            f"- 生成时间（UTC）：{generated_at}",
            f"- 场景：{', '.join(scenarios) if scenarios else 'N/A'}",
            "",
            "## 1. 回放与通过率",
            "",
            f"- 总运行次数：{run_count}",
            f"- 通过次数：{pass_count}",
            f"- 通过率：{pass_rate}",
            "",
            "## 2. 规划延迟（ms）",
            "",
            f"- P50：{lat.get('p50', 0)}",
            f"- P95：{lat.get('p95', 0)}",
            f"- 平均：{lat.get('avg', 0)}",
            f"- 中位数：{lat.get('median', 0)}",
            "",
            "## 3. 说明",
            "",
            "- 本报告由 `scripts/generate_p2_report.py` 自动生成。",
            "- 数据输入来自 `scripts/p2_benchmark.py` 输出的基线 JSON。",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate markdown report from P2 benchmark JSON.")
    parser.add_argument(
        "--benchmark",
        type=str,
        default="docs/p2_benchmark_baseline.json",
        help="Input benchmark JSON path",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="docs/p2_report.md",
        help="Output markdown file path",
    )
    args = parser.parse_args()

    benchmark_path = Path(args.benchmark)
    out_path = Path(args.output)

    data = load_json(benchmark_path)
    report = build_report_md(data)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")
    print(f"P2 report written to {out_path}")


if __name__ == "__main__":
    main()

