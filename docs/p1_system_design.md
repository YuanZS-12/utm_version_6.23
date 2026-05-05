# P1 系统设计说明（可视化 + 走廊规划）

## 1. 范围
- 可视化：`cesium_dashboard.html` 提供 3D 风险区、走廊、轨迹、要素点选信息。
- 规划：`POST /api/v1/routing/plan` 输出主路径、3D 路径、走廊、多候选路径。
- 安全联动：`/api/v1/geofence/check`、`/api/v1/uatm/conflict/check`、`/api/v1/safety-score`。

## 2. 后端关键设计
- 路径搜索：A* 网格搜索，硬约束避开 NFZ，HRZ 通过代价惩罚绕行。
- 动态区：`use_dynamic_zones=true` 时按天气等级扩展 NFZ/HRZ 缓冲区。
- 候选走廊：同一对起终点尝试多组 `high_risk_weight`，按目标函数排序。
- 输出增强：在 `meta` 增加 `distance_m`、`estimated_flight_time_s`、`candidate_count`。

## 3. 前端关键设计
- 地图图层：实时加载 NFZ/HRZ，支持图层开关。
- 建筑点击：优先读取 3D Tiles 属性（楼名/区名/地址），缺失时降级反向地理编码。
- 路径展示：显示 UAV/eVTOL 双走廊、冲突检测结果、安全评分。
- 时间轴：新增回放 slider，手动查看飞行进度点位。
- 候选走廊列表：显示每条候选路径的距离、耗时和风险等级。

## 4. API 字段约定（P1）
- `POST /api/v1/routing/plan`
  - 入参新增：
    - `vehicle_speed_mps`（默认 16）
    - `return_alternatives`（默认 true）
    - `max_alternatives`（默认 3）
  - 返回新增：
    - `data.candidates[]`：多候选路径摘要
    - `data.meta.distance_m`
    - `data.meta.estimated_flight_time_s`
    - `data.meta.candidate_count`

## 5. 测试策略
- 合同测试：`tests/test_p0_api_contract.py`、`tests/test_p1_api_contract.py`。
- 回归重点：
  - `route/route_3d/corridor/meta` 兼容不破坏。
  - 全封锁场景仍返回 `status=failed`。
  - geofence 与冲突检测接口结构稳定。

## 6. 已知限制
- 规划仍是二维路径 + 统一巡航高度，未做逐栋 3D 碰撞。
- 天气依赖外部接口，生产环境建议加入缓存与熔断。
- 候选路径是启发式多权重近似，不是严格 K-shortest path。

