# 需求手册
## 项目：智慧城市低空航空管理数字孪生系统
**Digital Twin of Dynamic No-Fly and High-Risk Zones for Smart City LAE Management**

---

> **项目编号**：2025-26-KTT-18  
> **合作公司**：KTT (Kolour Think Tank)  
> **学术督导**：Dr. CHOY Marian，HKU  
> **适用学生**：MSc ME / IDT / MEST / LAT（最多5人）  
> **技术栈要求**：Python、GIS、API设计、基础仿真

---

## 一、项目总览

本项目旨在构建一个**城市低空空域的数字孪生层**，能够实时可视化禁飞区与高风险区域，集成多源动态数据（天气、人群、海事交通、法规等），为无人机（Drone）和电动垂直起降飞行器（eVTOL）提供智能路径规划支持，同时对外暴露符合UTM标准的模拟API接口。

---

## 二、核心功能模块

---

### 功能模块 1：多源数据集成与实时更新引擎

#### 功能描述
从多个外部数据源持续采集、解析并融合城市空域相关数据，为后续分析与可视化提供统一数据基础。

#### 输入数据

| 数据类型 | 来源 | 格式 | 更新频率 |
|---|---|---|---|
| 实时天气数据 | OpenWeatherMap / 香港天文台 API | JSON / XML | 每5~15分钟 |
| 地面人群密度 | 公开人流传感器 / 城市IoT / 活动日历 | JSON / CSV | 每10~30分钟 |
| 海事交通数据 | AIS（船舶自动识别系统） | NMEA / JSON | 实时 |
| 建筑与障碍物数据 | 城市GIS数据库 / OpenStreetMap | GeoJSON / SHP | 静态（按需更新） |
| 法规禁飞区数据 | 民航局 / 政府空域法规文件 | GeoJSON / KML | 周期更新 |
| 特殊事件数据 | 政府活动公告 / 赛事日历 | CSV / JSON | 事件驱动 |
| 传感器输入 | 边缘IoT设备（模拟） | MQTT / REST | 实时 |

#### 输出
- 统一结构化的城市空域数据对象（内存/数据库）
- 数据时间戳与数据质量标记（缺失/异常标注）
- 变更事件触发信号（用于下游模块联动更新）

---

### 功能模块 2：动态禁飞区与高风险区计算引擎

#### 功能描述
基于集成数据，实时计算并更新禁飞区（No-Fly Zones, NFZ）边界与高风险区（High-Risk Zones, HRZ）的地理范围和风险等级。

#### 输入数据
- 模块1输出的融合数据集
- 预设法规规则库（硬性禁飞边界）
- 风险权重配置参数（管理员可配置）

#### 处理逻辑
- **硬性禁飞区**：直接来自法规数据，固定边界叠加到空间图层
- **动态高风险区**：
  - 天气因子：风速 > 阈值 → 扩大禁飞缓冲区半径
  - 人群因子：人群密度 > 阈值 → 地面区域上方标记高风险
  - 海事因子：特定港口/航道上方划定临时限制区
  - 特殊事件：活动期间临时生成多边形禁飞区

#### 输出
- 带时间戳的地理空间多边形集合（GeoJSON格式）
- 每个区域附带：
  - 区域类型（硬性禁飞 / 临时禁飞 / 高风险提醒）
  - 有效时间窗口（start_time, end_time）
  - 风险等级（1~5级或颜色编码）
  - 触发原因标签（weather / crowd / event / regulation）

---

### 功能模块 3：3D动态风险可视化界面

#### 功能描述
在三维城市地图上实时展示禁飞区、高风险区、安全飞行走廊及飞行器轨迹，提供交互式查询能力。

#### 输入数据
- 模块2输出的地理空间区域数据
- 城市3D建筑模型数据（CityGML / GeoJSON）
- 飞行器模拟轨迹数据（来自模块5）
- 安全走廊数据（来自模块4）

#### 输出（用户界面）
- **3D地图视图**：
  - 建筑物三维渲染
  - 禁飞区以红色半透明立体多边形显示
  - 高风险区以橙/黄色分级显示
  - 安全飞行走廊以绿色通道显示
- **实时更新**：区域边界随数据变化动态刷新
- **交互功能**：
  - 点击区域 → 弹出详情（风险等级、原因、时效）
  - 时间轴滑块 → 回放历史或预览未来状态
  - 图层开关（天气层、人群层、法规层）
- **告警提示**：检测到飞行器进入高风险区时弹窗警告

#### 技术建议
- 前端：CesiumJS / Deck.gl / Kepler.gl
- 数据格式：GeoJSON + 3D Tiles

---

### 功能模块 4：安全走廊规划算法

#### 功能描述
在禁飞区与高风险区之间，自动计算从起点到终点的最优安全飞行路径（走廊）。

#### 输入数据
- 模块2输出的当前禁飞区/高风险区地理数据
- 起点坐标（lat, lon, alt）
- 终点坐标（lat, lon, alt）
- 飞行器参数（速度、尺寸、续航）

#### 处理逻辑
- 基于A*或Dijkstra算法在三维空间网格中寻路
- 将高风险区域路径代价加权（而非完全不可通行）
- 输出多条候选路径并按综合安全分排序

#### 输出
- 推荐飞行路径（三维坐标点序列）
- 路径总距离、预计飞行时间
- 路径综合安全评分
- 可视化走廊（输出至模块3展示）

---

### 功能模块 5：安全评分算法（Safety Score Algorithm）

#### 功能描述
对指定空间位置或飞行路径进行量化安全评估，生成综合安全评分。

#### 输入数据
- 目标位置或路径坐标集合
- 当前各风险因子数值（风速、人群密度、距禁飞区距离等）
- 风险权重配置（可调参数）

#### 评分模型

$$
S_{safety} = 100 - \sum_{i} w_i \cdot f_i(x)
$$

其中：
- $w_i$：各风险因子权重（天气、人群、法规距离、海事等）
- $f_i(x)$：第 $i$ 个风险因子在位置 $x$ 的归一化风险值（0~100）

#### 输出
- 安全评分（0~100，越高越安全）
- 评分明细：各因子得分与权重
- 风险等级标签：🟢 Safe / 🟡 Caution / 🔴 Danger
- 时效性标注（当前时刻有效）

---

### 功能模块 6：UTM模拟API接口

#### 功能描述
对外暴露符合UTM（无人机交通管理）标准的RESTful API，供第三方飞行管理系统、无人机客户端查询空域状态。

#### API端点设计

| 端点 | 方法 | 描述 |
|---|---|---|
| `/api/v1/nfz` | GET | 获取当前所有禁飞区列表 |
| `/api/v1/nfz/{id}` | GET | 获取指定禁飞区详情 |
| `/api/v1/hrz` | GET | 获取当前高风险区列表 |
| `/api/v1/safety-score` | POST | 查询指定位置/路径安全评分 |
| `/api/v1/corridor` | POST | 请求规划安全飞行走廊 |
| `/api/v1/airspace/status` | GET | 获取整体空域状态摘要 |
| `/api/v1/alerts` | GET | 获取实时风险告警列表 |

#### 输入（以 `/api/v1/safety-score` 为例）
```json
{
  "location": {"lat": 22.3193, "lon": 114.1694, "alt": 120},
  "timestamp": "2025-10-01T10:00:00Z"
}
```

#### 输出
```json
{
  "safety_score": 73,
  "risk_level": "Caution",
  "factors": {
    "weather": {"score": 85, "weight": 0.3},
    "crowd_density": {"score": 60, "weight": 0.3},
    "regulation_distance": {"score": 70, "weight": 0.25},
    "maritime": {"score": 90, "weight": 0.15}
  },
  "valid_until": "2025-10-01T10:15:00Z"
}
```

#### 技术规范
- 协议：REST / JSON
- 认证：API Key（模拟环境）
- 参考标准：ASTM F3548 UTM / GUTMA

---

## 三、系统架构总览

```
[数据源层]  天气API / AIS / IoT / GIS / 法规数据库
     ↓
[集成引擎]  数据采集、清洗、融合（Python + 消息队列）
     ↓
[计算层]    NFZ/HRZ计算 + 安全评分 + 走廊规划算法
     ↓
[输出层]
  ├── 3D可视化界面（CesiumJS / Deck.gl）
  └── UTM Mock API（FastAPI / Flask）
```

---

## 四、交付物清单

| 交付物 | 描述 | 优先级 |
|---|---|---|
| 数据集成模块代码 | 多源数据采集与融合 | P0 |
| NFZ/HRZ计算引擎 | 动态区域计算逻辑 | P0 |
| 安全评分算法 | 量化评分模型 | P0 |
| UTM Mock API | RESTful接口服务 | P0 |
| 3D可视化界面 | 交互式地图展示 | P1 |
| 安全走廊规划 | 路径规划算法 | P1 |
| 系统设计文档 | 架构图、接口文档 | P1 |
| 演示Demo | 完整功能演示 | P2 |

---

## 五、技术栈推荐

| 类别 | 推荐工具 |
|---|---|
| 编程语言 | Python 3.10+ |
| 地理空间处理 | GeoPandas、Shapely、PyProj |
| 3D可视化 | CesiumJS、Deck.gl 或 Kepler.gl |
| API框架 | FastAPI |
| 数据存储 | PostgreSQL + PostGIS |
| 实时通信 | MQTT / WebSocket |
| 仿真/调度 | Celery + Redis（定时任务） |
| 版本管理 | Git + GitHub |

---

## 六、里程碑建议

| 阶段 | 时间 | 目标 |
|---|---|---|
| Phase 1 | 第1~3周 | 需求分析、技术选型、数据源调研 |
| Phase 2 | 第4~6周 | 数据集成引擎 + NFZ/HRZ基础计算 |
| Phase 3 | 第7~9周 | 安全评分算法 + UTM API开发 |
| Phase 4 | 第10~12周 | 3D可视化界面 + 走廊规划集成 |
| Phase 5 | 第13~14周 | 系统集成测试 + 演示准备 |
| Phase 6 | 第15周 | 最终报告与展示 |

---

## Maritime AISstream 风险模块 (Phase 1)

- 环境变量：
  - `AISSTREAM_API_KEY`：AISstream API Key（必填）
  - `AISSTREAM_WS_URL`：WebSocket 地址，默认 `wss://stream.aisstream.io/v0/stream`
  - `AISSTREAM_BBOXES`：多个边界框，格式 `min_lat,min_lng,max_lat,max_lng;...`
  - `AISSTREAM_WINDOW_S`：滑动窗口秒数，默认 `300`
  - `AISSTREAM_RADIUS_M`：风险查询半径（米），默认 `2000`
- API：`GET /api/v1/maritime/risk?lat=...&lng=...&radius_m=...`
- 测试脚本：`python -u scripts/test_maritime_risk.py`（加 `--live` 可连实时 WebSocket）

---

## Crowd Density 风险模块 (Phase 2)

- 环境变量：
  - `CROWD_TRAFFIC_URL`：交通速度 XML 数据源
  - `CROWD_INCIDENT_URL`：事故 XML 数据源
  - `CROWD_HOLIDAY_ICAL_URL`：公众假期 iCal 数据源（可选）
  - `CROWD_POLL_S`：轮询间隔秒数，默认 `300`
  - `CROWD_TIMEOUT_S`：请求超时秒数，默认 `5`
  - `CROWD_RADIUS_M`：风险查询半径（米），默认 `2000`
- API：`GET /api/v1/crowd/risk?lat=...&lng=...&radius_m=...`
- 测试脚本：`python -u scripts/test_crowd_risk.py`

---

## Event 风险模块 (Phase 3)

- 环境变量：
  - `GDELT_API_URL`：GDELT 事件 API 地址
  - `GDELT_MAX_RECORDS`：最大拉取事件数，默认 `50`
  - `GDELT_TIMEOUT_S`：请求超时秒数，默认 `5`
  - `GDELT_CACHE_TTL_S`：缓存秒数，默认 `180`
  - `GDELT_MIN_INTERVAL_S`：最小请求间隔秒数，默认 `8`
  - `GDELT_HALF_LIFE_H`：时间衰减半衰期（小时），默认 `24`
- API：`GET /api/v1/event/risk?lat=...&lng=...&radius_km=...`
- 测试脚本：`python -u scripts/test_event_risk.py`

---

*本需求手册基于项目说明书（2025-26-KTT-18）整理，具体实现细节可在与KTT导师的每周例会中进一步细化。*
