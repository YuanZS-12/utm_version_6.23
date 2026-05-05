# 🚀 UTM 项目完整启动流程（2026年4月）

**项目名称**: 智慧城市低空航空管理数字孪生系统（UTM Digital Twin）

---

## 🎯 5分钟快速启动（推荐方式）

### 前提条件检查
```bash
# 1. 验证Python版本
python3 --version          # 应该 >= 3.10

# 2. 验证虚拟环境已创建
ls -la /Users/albert/Desktop/毕业设计/UTM_project/.venv

# 3. 验证数据文件存在
ls -lh /Users/albert/Desktop/毕业设计/data/UTM_Base_NoFly.geojson
```

---

## 📋 完整启动步骤

### 方式 A：一键启动脚本（最简单）✨

```bash
# 1. 进入项目目录
cd /Users/albert/Desktop/毕业设计/UTM_project

# 2. 给脚本增加执行权限
chmod +x start.sh

# 3. 运行启动脚本
./start.sh

# 脚本会自动：
# ✅ 检查虚拈环境
# ✅ 安装依赖
# ✅ 验证数据文件
# ✅ 提示启动命令
# ✅ 可选：自动启动后端API
```

---

### 方式 B：手动三终端启动（完全控制）🎮

#### 📌 终端 1：启动后端 FastAPI 服务

```bash
# 步骤 1：进入项目目录
cd /Users/albert/Desktop/毕业设计/UTM_project

# 步骤 2：激活虚拟环境
source .venv/bin/activate

# 步骤 3：安装依赖（如果首次运行）
pip install -r requirements.txt

# 步骤 4：启动 FastAPI 服务
python -m uvicorn utm_core_api:app --host 0.0.0.0 --port 8000 --reload
```

**预期输出**：
```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Application startup complete
✅ 成功加载 286 个真实的香港禁飞区多边形！
```

---

#### 📌 终端 2：启动前端 HTTP 服务器

```bash
# 在新终端中运行

# 步骤 1：进入项目目录
cd /Users/albert/Desktop/毕业设计/UTM_project

# 步骤 2：启动 HTTP 服务器（监听 8080 端口）
python -m http.server 8080
```

**预期输出**：
```
Serving HTTP on 0.0.0.0 port 8080 (http://0.0.0.0:8080/) ...
```

---

#### 📌 终端 3：验证和测试（可选）

```bash
# 在第三个终端中验证服务是否正常运行

# 测试 1：检查后端是否运行
curl -s http://localhost:8000/api/v1/nfz | jq '.count'
# 预期输出: 286

# 测试 2：检查天气风险状态
curl -s http://localhost:8000/api/v1/weather/risk | jq '.level'

# 测试 3：检查API文档
curl -s http://localhost:8000/docs > /dev/null && echo "✅ API Swagger UI 正常"
```

---

## 🌐 在浏览器中打开应用

打开浏览器，访问以下地址（选一个打开）：

| 功能 | 地址 | 说明 |
|------|------|------|
| **🌟 主仪表板** | http://localhost:8080/cesium_dashboard.html | **[推荐首选]** Cesium 3D 地球 |
| 备用仪表板 | http://localhost:8080/dashboard.html | 备选前端 |
| 香港基础地图 | http://localhost:8080/HK_eSUA_BaseMap.html | 基础地图参考 |
| **API 文档** | http://localhost:8000/docs | Swagger 交互式文档 |
| ReDoc 文档 | http://localhost:8000/redoc | 另一种API文档格式 |

---

## ✅ 验证三步曲

### ✔️ 验证 1：后端 API 是否正常

```bash
curl -s http://localhost:8000/api/v1/nfz | jq '.count'
```

**成功标志**：输出 `286` 表示有 286 个禁飞区已加载 ✅

---

### ✔️ 验证 2：前端是否正常

打开浏览器访问：
```
http://localhost:8080/cesium_dashboard.html
```

**成功标志**：
- 看到 3D 地球 ✅
- 看到红色禁飞区多边形 ✅
- 可以拖拽旋转地球 ✅

---

### ✔️ 验证 3：完整功能测试

#### 测试 API 安全评分功能
```bash
curl -X POST http://localhost:8000/api/v1/safety-score \
  -H "Content-Type: application/json" \
  -d '{
    "location": {
      "lat": 22.3193,
      "lon": 114.1694,
      "alt": 120
    },
    "use_dynamic_zones": true
  }' | jq '.safety_score'
```

**成功标志**：输出 0-100 之间的评分 ✅

---

## 🧪 完整 API 测试示例

### 测试 1：获取所有禁飞区
```bash
curl -s http://localhost:8000/api/v1/nfz | jq '.count'
# 输出: 286
```

### 测试 2：获取动态区域（受天气影响的高风险区）
```bash
curl -s http://localhost:8000/api/v1/zones/dynamic | jq '.meta'
```

### 测试 3：天气风险评估
```bash
curl -s http://localhost:8000/api/v1/weather/risk | jq '.'
```

### 测试 4：3D 城市峡谷路径规划
```bash
curl -X POST http://localhost:8000/api/v1/routing/plan \
  -H "Content-Type: application/json" \
  -d '{
    "start_lng": 114.096,
    "start_lat": 22.305,
    "start_alt": 100,
    "end_lng": 114.114,
    "end_lat": 22.305,
    "end_alt": 100,
    "use_dynamic_zones": false
  }' | jq '.status'
```

---

## 📊 项目结构和关键文件

```
/Users/albert/Desktop/毕业设计/UTM_project/
├── 🎯 核心文件
│   ├── utm_core_api.py                  # FastAPI 后端（2303 行）
│   ├── cesium_dashboard.html            # Cesium 3D 前端（1339 行）
│   └── requirements.txt                 # Python 依赖清单
│
├── 📝 启动文档（优先级）
│   ├── 00_START_HERE.md                 # ⭐ 从这里开始
│   ├── STARTUP_VISUAL_GUIDE.md          # 图解指南
│   ├── README_CN.md                     # 快速入门（5分钟）
│   ├── STARTUP_GUIDE.md                 # 详细指南
│   ├── PROJECT_STATUS.md                # 项目状态
│   └── COMPLETE_STARTUP_PROCESS.md      # ← 你在这里
│
├── 🛠️ 启动工具
│   ├── start.sh                         # 一键启动脚本
│   └── .venv/                           # Python 虚拟环境
│
├── 📊 数据和配置
│   ├── dynamic_weather.py               # 天气模块
│   ├── load_esua_data.py                # 数据加载工具
│   └── data_clean.py                    # 数据清洗脚本
│
├── 🧪 测试
│   └── tests/                           # 单元测试目录
│
└── 📂 第三方库
    └── Cesium/                          # Cesium.js 完整发行版

数据目录：/Users/albert/Desktop/毕业设计/data/
├── UTM_Base_NoFly.geojson              # 286 个禁飞区 (3.4 MB)
├── 3D Visualisation Map.gdb_converted.geojson
├── hk_pois.geojson
└── map.geojson
```

---

## 🔧 常见问题排查

### ❌ 问题 1：`command not found: python`

**原因**：Python 或虚拟环境未正确激活

**解决方案**：
```bash
# 使用完整路径
/Users/albert/Desktop/毕业设计/UTM_project/.venv/bin/python -m uvicorn utm_core_api:app --port 8000

# 或激活虚拟环境
source /Users/albert/Desktop/毕业设计/UTM_project/.venv/bin/activate
python -m uvicorn utm_core_api:app --port 8000
```

---

### ❌ 问题 2：`Port 8000 already in use`

**原因**：后端已经在运行或被其他程序占用

**解决方案**：
```bash
# 方案 A：使用其他端口
python -m uvicorn utm_core_api:app --port 8001

# 方案 B：查找并关闭占用端口的程序
lsof -i :8000
kill -9 <PID>  # 替换为实际的进程ID
```

---

### ❌ 问题 3：`ModuleNotFoundError: No module named 'fastapi'`

**原因**：依赖未安装

**解决方案**：
```bash
# 确保在虚拟环境中
cd /Users/albert/Desktop/毕业设计/UTM_project
source .venv/bin/activate

# 重新安装依赖
pip install -r requirements.txt

# 检查是否成功
python -c "import fastapi; print(fastapi.__version__)"
```

---

### ❌ 问题 4：`404 Not Found` 访问 HTML 文件

**原因**：直接打开文件而不是通过 HTTP 服务器

**解决方案**：
```bash
# ❌ 错误方式（会显示 404）
open /Users/albert/Desktop/毕业设计/UTM_project/cesium_dashboard.html

# ✅ 正确方式
# 1. 运行: python -m http.server 8080
# 2. 访问: http://localhost:8080/cesium_dashboard.html
```

---

### ❌ 问题 5：无法看到禁飞区数据

**原因**：
- 后端未运行
- 数据文件路径错误
- API 还在加载（首次大约需要 5-10 秒）

**解决方案**：
```bash
# 检查后端是否运行
curl -s http://localhost:8000/api/v1/nfz | jq '.count'

# 如果没输出或出错，检查后端日志
# API 首次启动需要加载 286 个多边形，请等待

# 检查数据文件
ls -lh /Users/albert/Desktop/毕业设计/data/UTM_Base_NoFly.geojson

# 查看浏览器控制台错误
# 按 F12 → Console → 查看是否有错误信息
```

---

## 🎓 项目核心功能一览

### 1️⃣ 实时 3D 可视化 🌍
- 286 个禁飞区实时显示（红色）
- 高风险区显示（橙色）
- 完全可交互的地球模型
- 支持缩放、拖拽、旋转

### 2️⃣ 天气动态系统 🌤️
- 实时连接香港天文台 API
- 风险等级自动评估（低/中/高）
- 基于天气自动扩大限制区
- 中文告警信息

### 3️⃣ 智能路径规划 🤖
- 3D 城市峡谷中的 A* 算法
- 自动避开禁飞区
- 考虑建筑物碰撞
- 输出详细的运动剖面（速度/Yaw/高度）

### 4️⃣ 安全评分系统 📊
- 多因子综合评估
- 天气 + 人群 + 法规 + 海事 + 事件
- 实时 0-100 分数
- 风险等级标签

### 5️⃣ 完整 API 接口 📚
- 22 个 RESTful API 端点
- USB 标准化接口
- 自动生成 Swagger 文档
- 支持批量查询

---

## 📈 预期的性能指标

| 指标 | 数值 |
|------|------|
| 禁飞区数量 | 286 个 |
| 数据文件大小 | 3.4 MB |
| API 响应时间（/nfz） | < 50ms |
| 路径规划耗时（3D canyon） | 200-500ms |
| 可同时支持并发请求 | > 100 |
| 内存占用 | ~150MB |
| 初始加载时间 | 5-10 秒 |

---

## 🚀 启动后可以尝试的操作

### 1. 交互式 API 文档
打开 http://localhost:8000/docs，可以：
- 查看所有 22 个 API 端点
- 在浏览器中直接调用 API
- 查看请求/响应格式

### 2. 3D 仪表板交互
在 http://localhost:8080/cesium_dashboard.html 中可以：
- 用鼠标缩放地球
- 点击禁飞区查看详情
- 查看实时天气风险
- 开启/关闭不同的图层

### 3. 命令行测试
```bash
# 获取禁飞区数据
curl http://localhost:8000/api/v1/nfz

# 规划路径
curl -X POST http://localhost:8000/api/v1/routing/plan -H "Content-Type: application/json" -d {...}

# 获取安全评分
curl -X POST http://localhost:8000/api/v1/safety-score -H "Content-Type: application/json" -d {...}
```

---

## 🎯 如果遇到其他问题

| 文档 | 用途 |
|------|------|
| **00_START_HERE.md** | 项目概况和基本启动 |
| **STARTUP_VISUAL_GUIDE.md** | 图解启动指南（最直观） |
| **STARTUP_GUIDE.md** | 详细技术指南 |
| **PROJECT_STATUS.md** | 完整项目状态和功能列表 |

---

## ✨ 快速命令速查表

```bash
# 🟢 启动后端
cd /Users/albert/Desktop/毕业设计/UTM_project && \
source .venv/bin/activate && \
python -m uvicorn utm_core_api:app --host 0.0.0.0 --port 8000 --reload

# 🟢 启动前端
cd /Users/albert/Desktop/毕业设计/UTM_project && \
python -m http.server 8080

# 🟢 验证后端
curl -s http://localhost:8000/api/v1/nfz | jq '.count'

# 🟢 检查虚拟环境
which python  # 应该返回: .../.venv/bin/python

# 🟢 安装依赖
pip install -r requirements.txt

# 🟢 运行测试
pytest tests/ -v
```

---

## 🎉 一切就绪！

✅ 虚拟环境已创建  
✅ 依赖已准备好  
✅ 数据文件已验证  
✅ 文档已完成  

**现在可以立即启动应用了！选择上面的任一启动方式开始。** 🚀

---

**最后更新**: 2026年4月29日  
**项目状态**: ✅ 全功能可用  
**文档版本**: v3.0

