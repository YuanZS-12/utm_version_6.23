# 📊 完整启动流程总结与导航

**创建时间**: 2026年4月29日  
**项目**: UTM 智慧城市低空航空管理数字孪生系统  
**状态**: ✅ 全功能可用

---

## 🎯 按需求快速导航

### 我想...

| 需求 | 文档/命令 | 时间 |
|------|---------|------|
| **立即启动** | 下面的"3 分钟快速启动" | 3 分钟 |
| **逐步了解** | `STARTUP_VISUAL_GUIDE.md` | 5 分钟 |
| **详细指南** | `COMPLETE_STARTUP_PROCESS.md` | 15 分钟 |
| **排查问题** | `STARTUP_GUIDE.md` | 10 分钟 |
| **查看项目状态** | `PROJECT_STATUS.md` | 10 分钟 |

---

## ⚡ 3 分钟快速启动（选一种）

### 方式 A：完全自动（最简单）

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
chmod +x start_full.sh
./start_full.sh
# 选择选项 1（完整启动）或 2（仅后端）
```

**优点**：
- ✅ 全自动配置
- ✅ 友好的交互菜单
- ✅ 自动验证所有依赖

---

### 方式 B：手动三行命令（最直接）

**终端 1 - 启动后端**：
```bash
cd /Users/albert/Desktop/毕业设计/UTM_project && source .venv/bin/activate && python -m uvicorn utm_core_api:app --port 8000 --reload
```

**终端 2 - 启动前端**：
```bash
cd /Users/albert/Desktop/毕业设计/UTM_project && python -m http.server 8080
```

**浏览器**：
```
http://localhost:8080/cesium_dashboard.html
```

**优点**：
- ✅ 完全控制
- ✅ 易于调试
- ✅ 可见日志

---

### 方式 C：简单脚本启动

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
chmod +x start.sh
./start.sh
```

**优点**：
- ✅ 快速简单
- ✅ 自动检查依赖
- ✅ 适合懒人

---

## ✅ 验证一切正常（3 步）

### ✔️ 步骤 1：检查后端

```bash
curl -s http://localhost:8000/api/v1/nfz | jq '.count'
```

**成功输出**：`286` ✅

---

### ✔️ 步骤 2：检查前端

在浏览器中打开：
```
http://localhost:8080/cesium_dashboard.html
```

**成功标志**：
- 看到 3D 地球 ✅
- 看到红色禁飞区 ✅
- 可以拖拽旋转 ✅

---

### ✔️ 步骤 3：检查 API 文档

在浏览器中打开：
```
http://localhost:8000/docs
```

**成功标志**：
- 看到 22 个 API 端点 ✅
- 可以展开查看详情 ✅

---

## 📂 关键文件位置

```
🏠 项目根目录
/Users/albert/Desktop/毕业设计/UTM_project/

📝 启动文档（按优先级）
├── 📄 00_START_HERE.md                   ⭐ 从这里开始
├── 📄 QUICK_START.md                    ⭐ 3 分钟速查卡
├── 📄 COMPLETE_STARTUP_PROCESS.md       ← 你在这里
├── 📄 STARTUP_VISUAL_GUIDE.md           📸 图解版本
├── 📄 STARTUP_GUIDE.md                  📖 详细版本
├── 📄 PROJECT_STATUS.md                 📊 项目状态
└── 📄 README_CN.md                      📚 原始指南

🔧 启动脚本
├── start.sh          (简单版)
└── start_full.sh     (完整菜单版) ← 推荐

💻 后端代码
├── utm_core_api.py   (2303 行，完整 API)

🎨 前端代码
├── cesium_dashboard.html  (1339 行，3D 仪表板)
├── dashboard.html         (备用仪表板)
└── HK_eSUA_BaseMap.html   (香港基础地图)

📦 依赖管理
├── requirements.txt       (Python 依赖)
├── requirements-dev.txt  (开发依赖)
└── .venv/               (虚拟环境)

📊 数据文件
└── /Users/albert/Desktop/毕业设计/data/
    ├── UTM_Base_NoFly.geojson      (3.4 MB, 286 禁飞区) ← 主数据
    ├── 3D Visualisation Map.gdb_converted.geojson
    ├── hk_pois.geojson
    └── map.geojson

🧪 测试和脚本
├── tests/
│   ├── test_p0_api_contract.py
│   ├── test_p1_api_contract.py
│   └── test_p2_api_contract.py
├── scripts/
│   ├── generate_p2_report.py
│   └── p2_benchmark.py
├── docs/
│   ├── p1_system_design.md
│   ├── p2_report.md
│   └── p2_benchmark_baseline.json
```

---

## 🏗️ 系统架构概览

```
┌─────────────────────────────────────────────────────────────────┐
│                        浏览器 (用户界面)                          │
│  http://localhost:8080/cesium_dashboard.html                   │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ Cesium.js 3D 地球                                         │ │
│  │ • 286 个禁飞区（红色多边形）                              │ │
│  │ • 高风险区（橙色多边形）                                  │ │
│  │ • 实时天气显示                                            │ │
│  │ • 交互式地图                                              │ │
│  └────────────────────────────────────────────────────────────┘ │
└───────────────────────────┬──────────────────────────────────────┘
                            │ HTTP/AJAX
                            ↓
┌─────────────────────────────────────────────────────────────────┐
│         FastAPI 后端 (http://localhost:8000)                   │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ 22 个 RESTful API 端点                                    │ │
│  │ • GET  /api/v1/nfz (获取禁飞区)                          │ │
│  │ • POST /api/v1/safety-score (安全评分)                   │ │
│  │ • POST /api/v1/routing/plan (路径规划)                   │ │
│  │ • GET  /api/v1/weather/risk (天气风险)                   │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ 核心计算引擎                                               │ │
│  │ • GIS 多边形碰撞检测 (Shapely)                            │ │
│  │ • 3D 城市峡谷 A* 路径规划                                 │ │
│  │ • 动态天气风险评估                                        │ │
│  │ • 综合安全评分                                            │ │
│  └────────────────────────────────────────────────────────────┘ │
└───────────────────────────┬──────────────────────────────────────┘
                            │ 读取
                            ↓
        ┌───────────────────────────────┐
        │      GeoJSON 数据文件          │
        │  UTM_Base_NoFly.geojson       │
        │  • 286 个禁飞区多边形         │
        │  • 3.4 MB                     │
        │  • 香港真实数据               │
        └───────────────────────────────┘
```

---

## 🌐 可访问的 URL

| URL | 功能 | 说明 |
|-----|------|------|
| `http://localhost:8080/cesium_dashboard.html` | 🌟 **主应用** | Cesium 3D 地球界面 |
| `http://localhost:8080/dashboard.html` | 备选应用 | 另一个仪表板 |
| `http://localhost:8080/HK_eSUA_BaseMap.html` | 基础地图 | 香港基础地图参考 |
| `http://localhost:8000/docs` | **API 文档** | Swagger UI（推荐） |
| `http://localhost:8000/redoc` | API 文档 | ReDoc 格式 |
| `http://localhost:8000/openapi.json` | 规范文档 | OpenAPI 3.0.2 规范 |

---

## 🧪 快速 API 测试

### 测试 1：获取禁飞区数量
```bash
curl -s http://localhost:8000/api/v1/nfz | jq '.count'
# 输出: 286
```

### 测试 2：获取禁飞区列表（仅前 5 个）
```bash
curl -s http://localhost:8000/api/v1/nfz | jq '.no_fly_zones[:5]'
```

### 测试 3：天气风险评估
```bash
curl -s http://localhost:8000/api/v1/weather/risk | jq '.'
```

### 测试 4：安全评分
```bash
curl -X POST http://localhost:8000/api/v1/safety-score \
  -H "Content-Type: application/json" \
  -d '{"location":{"lat":22.3193,"lon":114.1694,"alt":120}}'
```

### 测试 5：路径规划
```bash
curl -X POST http://localhost:8000/api/v1/routing/plan \
  -H "Content-Type: application/json" \
  -d '{
    "start_lng": 114.096,
    "start_lat": 22.305,
    "end_lng": 114.114,
    "end_lat": 22.305
  }'
```

---

## 🔧 故障排除速查表

| 症状 | 原因 | 解决方案 |
|------|------|--------|
| 无法启动后端 | 端口被占用 | `lsof -i :8000` 找到进程后 `kill` |
| API 超时 | 首次加载中 | 等待 5-10 秒，数据较大 |
| 看不到禁飞区 | 后端未运行 | 检查终端 1 是否有错误 |
| 404 Not Found | 直接打开文件 | 必须用 `http://localhost:8080` |
| ModuleNotFoundError | 虚拟环境问题 | `pip install -r requirements.txt` |
| 虚拈环境激活失败 | 路径问题 | `source .venv/bin/activate` |

---

## 🚀 常用命令速查

```bash
# 📌 激活虚拈环境
source /Users/albert/Desktop/毕业设计/UTM_project/.venv/bin/activate

# 📌 启动后端（完整команда）
cd /Users/albert/Desktop/毕业设计/UTM_project && source .venv/bin/activate && python -m uvicorn utm_core_api:app --host 0.0.0.0 --port 8000 --reload

# 📌 启动前端
cd /Users/albert/Desktop/毕业设计/UTM_project && python -m http.server 8080

# 📌 验证后端
curl http://localhost:8000/api/v1/nfz | jq '.count'

# 📌 查看进程
ps aux | grep "uvicorn\|http.server"

# 📌 停止特定端口
lsof -i :8000  # 查看 PID
kill -9 <PID>  # 杀死进程

# 📌 运行测试
pytest /Users/albert/Desktop/毕业设计/UTM_project/tests/ -v

# 📌 查看依赖版本
pip list | grep -E "fastapi|uvicorn|shapely|pydantic"
```

---

## 📖 文档阅读建议

### 🟢 我是新手，从哪里开始？
1. ➡️ 读这个文件 (你正在读)
2. ➡️ 看 `STARTUP_VISUAL_GUIDE.md` (有图)
3. ➡️ 按 `COMPLETE_STARTUP_PROCESS.md` 的步骤开始

### 🟡 我想快速启动
1. ➡️ 读 `QUICK_START.md`
2. ➡️ 复制命令粘贴运行
3. ➡️ 打开浏览器即可

### 🔴 我遇到了问题
1. ➡️ 查看上面的 "故障排除速查表"
2. ➡️ 阅读 `STARTUP_GUIDE.md` 的"常见问题排查"
3. ➡️ 查看 `PROJECT_STATUS.md` 了解系统状态

### 🟣 我想深入了解项目
1. ➡️ 阅读 `PROJECT_STATUS.md`
2. ➡️ 查看 `docs/` 目录中的详细文档
3. ➡️ 查看 `utm_core_api.py` 源代码

---

## ✨ 项目功能一览

### ✅ 已实现
- [x] 286 个香港禁飞区数据加载
- [x] 3D Cesium 可视化
- [x] 22 个完整 API 端点
- [x] 天气动态系统（香港天文台集成）
- [x] 安全评分评估
- [x] 3D 城市峡谷路径规划（A* 算法）
- [x] Swagger API 文档自动生成
- [x] 完整的单元测试
- [x] 详细的启动文档

### 🚀 可扩展的方向
- [ ] 数据库持久化
- [ ] 用户认证和授权
- [ ] WebSocket 实时更新
- [ ] 多无人机协调
- [ ] 机器学习风险预测
- [ ] 移动应用
- [ ] 云部署

---

## 📞 重要提醒

| 项目 | 说明 |
|------|------|
| **虚拈环境位置** | `/Users/albert/Desktop/毕业设计/UTM_project/.venv` |
| **Python 版本** | 3.10+ (当前: 3.13.5) |
| **数据文件路径** | `/Users/albert/Desktop/毕业设计/data/UTM_Base_NoFly.geojson` |
| **后端端口** | `8000` |
| **前端端口** | `8080` |
| **项目目录** | `/Users/albert/Desktop/毕业设计/UTM_project` |

---

## 🎉 现在就开始吧！

```bash
# 最快的方式（一行命令）
cd /Users/albert/Desktop/毕业设计/UTM_project && chmod +x start_full.sh && ./start_full.sh

# 或按照下面的命令自己启动

# 🔵 在终端 1：
cd /Users/albert/Desktop/毕业设计/UTM_project && source .venv/bin/activate && python -m uvicorn utm_core_api:app --port 8000 --reload

# 🟢 在终端 2：
cd /Users/albert/Desktop/毕业设计/UTM_project && python -m http.server 8080

# 🟡 在浏览器：
# http://localhost:8080/cesium_dashboard.html
```

---

**项目状态**: ✅ **全功能可用，可立即启动**

**文档最后更新**: 2026年4月29日  
**创建者**: GitHub Copilot AI Assistant  
**版本**: 3.1

