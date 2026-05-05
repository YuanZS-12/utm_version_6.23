# P2 演示 Runbook

## 1. 启动

```bash
cd "/Users/albert/Desktop/毕业设计/UTM_project"
python -m uvicorn utm_core_api:app --host 127.0.0.1 --port 8000 --reload
```

## 2. 场景接口验收

```bash
curl "http://127.0.0.1:8000/api/v1/p2/scenarios"

curl -X POST "http://127.0.0.1:8000/api/v1/p2/scenarios/run" \
  -H "Content-Type: application/json" \
  -d '{"scenario_id":"normal_uav"}'

curl -X POST "http://127.0.0.1:8000/api/v1/p2/scenarios/replay" \
  -H "Content-Type: application/json" \
  -d '{"scenario_ids":["normal_uav","dynamic_evtol"],"repeat":2}'
```

## 3. 基线与报告

```bash
cd "/Users/albert/Desktop/毕业设计/UTM_project"
python scripts/p2_benchmark.py --rounds 3
python scripts/generate_p2_report.py
```

默认输出：

- `docs/p2_benchmark_baseline.json`
- `docs/p2_report.md`

## 4. 讲解建议

- 先展示场景目录，说明 P2 是“可重复回放”的演示体系
- 再演示单场景结果（走廊、围栏、冲突检查与 KPI）
- 最后演示批量回放和自动生成报告，突出可验收与可复现

