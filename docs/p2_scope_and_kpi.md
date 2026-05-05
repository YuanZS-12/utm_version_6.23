# P2 范围与 KPI 说明

## 1. 范围

P2 目标是把 P0/P1 的后端能力和可视化能力固化为可重复演示流程，重点包括：

- 场景化回放（正常场景、动态场景）
- 自动化检查（走廊规划、围栏、冲突）
- 关键指标输出（延迟、通过率、安全分）
- 自动化报告产出

## 2. 场景矩阵

| 场景 ID | 描述 | 关键检查 |
|---|---|---|
| `normal_uav` | 常规 UAV 路径规划 | 规划成功、围栏通过、围栏违规可检测、无冲突 |
| `dynamic_evtol` | 动态天气下 eVTOL 路径规划 | 规划成功、围栏通过、围栏违规可检测、有冲突 |

## 3. KPI 定义

- `planning_latency_ms`：单场景规划执行耗时（毫秒）
- `pass_rate`：场景回放中 `passed=true` 的占比
- `safety_score`：由安全评分模型输出的综合评分
- `candidate_count`：路径候选数量

## 4. 验收标准

- 接口 `GET /api/v1/p2/scenarios` 可列出全部场景
- 接口 `POST /api/v1/p2/scenarios/run` 可返回单场景检查结果
- 接口 `POST /api/v1/p2/scenarios/replay` 可返回批量统计
- `tests/test_p2_api_contract.py` 通过
- `scripts/p2_benchmark.py` 可生成基线 JSON
- `scripts/generate_p2_report.py` 可生成 Markdown 报告

