# 🎯 UTM 项目终极启动流程（ALL-IN-ONE）

**项目**: 智慧城市低空航空管理数字孪生系统  
**日期**: 2026 年 4 月 29 日  
**状态**: ✅ 全功能可用，可立即启动  

---

## ⚡ 3 种启动方式（选一种）

### 🟢 方式 A：全自动菜单启动（最推荐）

**适合**: 所有人  
**难度**: ⭐ 最简单  
**时间**: 1 分钟

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
chmod +x start_full.sh
./start_full.sh
# 然后选择选项 1 或 2
```

**优点**:
- ✅ 完全自动化
- ✅ 中文菜单
- ✅ 自动验证依赖
- ✅ 友好的交互式界面

**缺点**: 无

---

### 🟡 方式 B：三终端手动启动（最直接）

**适合**: 想完全控制的人  
**难度**: ⭐⭐ 简单  
**时间**: 3 分钟

#### 终端 1️⃣：启动后端 API
```bash
cd /Users/albert/Desktop/毕业设计/UTM_project && source .venv/bin/activate && python -m uvicorn utm_core_api:app --host 0.0.0.0 --port 8000 --reload
```

**预期输出**:
```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Application startup complete
✅ 成功加载 286 个真实的香港禁飞区多边形！
```

#### 终端 2️⃣：启动前端服务器
```bash
cd /Users/albert/Desktop/毕业设计/UTM_project && python -m http.server 8080
```

**预期输出**:
```
Serving HTTP on 0.0.0.0 port 8080 (http://0.0.0.0:8080/) ...
```

#### 浏览器 3️⃣：打开应用
```
http://localhost:8080/cesium_dashboard.html
```

**优点**:
- ✅ 完全控制
- ✅ 易于调试
- ✅ 可见实时日志

---

### 🔵 方式 C：简单脚本启动

**适合**: 想要最小化工作量的人  
**难度**: ⭐ 最简单  
**时间**: 30 秒

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
chmod +x start.sh
./start.sh
# 然后按提示手动启动后端和前端
```

**优点**:
- ✅ 快速简单
- ✅ 自动检查配置

---

## ✅ 验证一切正常（3 步）

### ✔️ Test 1️⃣：检查后端是否运行

```bash
curl -s http://localhost:8000/api/v1/nfz | jq '.count'
```

**成功**: 输出 `286` ✅

---

### ✔️ Test 2️⃣：检查前端是否正常

打开浏览器访问：
```
http://localhost:8080/cesium_dashboard.html
```

**成功标志**:
- [x] 看到 3D 地球
- [x] 看到红色禁飞区多边形
- [x] 可以拖拽旋转地球
- [x] 页面响应流畅

---

### ✔️ Test 3️⃣：检查 API 文档

打开浏览器访问：
```
http://localhost:8000/docs
```

**成功标志**:
- [x] 看到 22 个 API 端点
- [x] 可以展开查看详情
- [x] 集成式 API 测试功能正常

---

## 🌐 关键 URL 速查

| 功能 | URL | 用途 |
|------|-----|------|
| 🌟 **主应用** | http://localhost:8080/cesium_dashboard.html | 3D 地球、禁飞区可视化 |
| 📚 **API 文档** | http://localhost:8000/docs | Swagger UI，可测试 API |
| 📊 **数据测试** | http://localhost:8000/api/v1/nfz | 获取所有禁飞区 |
| 📘 **ReDoc** | http://localhost:8000/redoc | 另一个 API 文档风格 |

---

## 🧪 快速 API 测试

### 1️⃣ 获取禁飞区数量（验证数据）
```bash
curl -s http://localhost:8000/api/v1/nfz | jq '.count'
# 输出: 286
```

### 2️⃣ 获取天气风险
```bash
curl -s http://localhost:8000/api/v1/weather/risk
# 返回: 风险等级、颜色、警告等
```

### 3️⃣ 获取安全评分
```bash
curl -X POST http://localhost:8000/api/v1/safety-score \
  -H "Content-Type: application/json" \
  -d '{"location":{"lat":22.3193,"lon":114.1694,"alt":120}}'
# 返回: 安全评分 (0-100)
```

### 4️⃣ 路径规划
```bash
curl -X POST http://localhost:8000/api/v1/routing/plan \
  -H "Content-Type: application/json" \
  -d '{
    "start_lng": 114.096,
    "start_lat": 22.305,
    "end_lng": 114.114,
    "end_lat": 22.305
  }'
# 返回: 规划的路径
```

---

## 🆘 快速问题排查

| 错误信息 | 原因 | 解决方案 |
|---------|------|--------|
| `Address already in use` | 端口 8000 被占用 | 改端口: `--port 8001` |
| `ModuleNotFoundError: fastapi` | 依赖未安装 | `pip install -r requirements.txt` |
| `no such file or directory` | 虚拈环境未激活 | `source .venv/bin/activate` |
| `404 Not Found` | 直接打开文件 | 必须用 `http://` 访问 |
| 看不到禁飞区 | API 正在加载中... | 等待 5-10 秒再刷新 |
| 无法连接 localhost | 服务未运行 | 检查终端 1 和终端 2 |

---

## 📂 项目文件速查

```
🏠 /Users/albert/Desktop/毕业设计/UTM_project/

📝 【启动文档 - 按优先级】
  ⭐ 00_START_HERE.md             ← 从这里开始
  ⭐ QUICK_START.md               ← 快速速查卡
  ⭐ COMPLETE_STARTUP_PROCESS.md  ← 完整逐步指南
  📖 STARTUP_GUIDE.md             ← 详细技术指南
  📖 STARTUP_VISUAL_GUIDE.md      ← 图解版本
  📊 PROJECT_STATUS.md            ← 项目完整状态
  📊 FULL_STARTUP_OVERVIEW.md     ← 系统概览 + 故障排除
  📋 DOCUMENTS_INDEX.md           ← 文档导航地图
  📖 FINAL_STARTUP_SUMMARY.md     ← 你在这里

🛠️ 【启动脚本】
  start.sh                        ← 简单版启动脚本
  start_full.sh                   ← 菜单版启动脚本（推荐）

💻 【核心代码】
  utm_core_api.py                 ← FastAPI 后端 (2303 行)
  cesium_dashboard.html           ← Cesium 前端 (1339 行)

📊 【数据文件】
  /Users/albert/Desktop/毕业设计/data/
    └─ UTM_Base_NoFly.geojson    ← 286 禁飞区 (3.4 MB) ← 主数据

📦 【环境和配置】
  .venv/                          ← Python 虚拈环境
  requirements.txt                ← Python 依赖清单

🧪 【测试和工具】
  tests/                          ← 单元测试
  scripts/                        ← 工具脚本
  docs/                           ← 项目文档
```

---

## 🎓 系统架构简图

```
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃  🌐 浏览器 (用户界面)               ┃
┃  http://localhost:8080             ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
┃  Cesium.js 3D 地球                 ┃
┃  • 286 个禁飞区 (红色)             ┃
┃  • 高风险区 (橙色)                 ┃
┃  • 实时天气信息                    ┃
┃  • 完全交互式                      ┃
┗━━━━━━━━━━━━━┬━━━━━━━━━━━━━━━━━━━━━┛
               │ AJAX/HTTP
┏━━━━━━━━━━━━━┴━━━━━━━━━━━━━━━━━━━━━┓
┃  🔧 FastAPI 后端 (业务逻辑)       ┃
┃  http://localhost:8000            ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
┃  22 个 RESTful API 端点            ┃
┃  • /api/v1/nfz (禁飞区)           ┃
┃  • /api/v1/safety-score (评分)     ┃
┃  • /api/v1/routing/plan (路径规划)│
┃  • /api/v1/weather/risk (天气)    ┃
┃                                    ┃
┃  核心计算                          ┃
┃  • 地理空间计算 (Shapely)         ┃
┃  • A* 路径规划算法                ┃
┃  • 天气风险评估                    ┃
┃  • 综合安全评分                    ┃
┗━━━━━━━━━━━━━┬━━━━━━━━━━━━━━━━━━━━━┛
               │ 读取
┏━━━━━━━━━━━━━┴━━━━━━━━━━━━━━━━━━━━━┓
┃  📊 数据文件 & 配置                ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
┃  GeoJSON: UTM_Base_NoFly.geojson  ┃
┃  • 286 个禁飞区多边形             ┃
┃  • 3.4 MB                          ┃
┃  • 香港真实数据                    ┃
┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛
```

---

## 📋 预启动检查清单

启动前，请确认：

```
□ Python 3.10+ 已安装
  运行: python3 --version

□ 虚拈环境已创建
  检查: ls -la /Users/albert/Desktop/毕业设计/UTM_project/.venv

□ 依赖已安装
  运行: pip list | grep fastapi

□ 数据文件存在
  检查: ls -lh /Users/albert/Desktop/毕业设计/data/UTM_Base_NoFly.geojson

□ 端口空闲
  检查: lsof -i :8000 (应该无输出)

□ 网络连接正常
  需要: 香港天文台 API（可选但推荐）

□ 两个终端窗口已打开
  用于: 后端 + 前端

□ 浏览器已打开
  用于: 查看应用效果
```

---

## 💡 系统要求

| 项目 | 要求 | 当前状态 |
|------|------|--------|
| **操作系统** | macOS / Linux / Windows | ✅ macOS |
| **Python** | 3.10+ | ✅ 3.13.5 |
| **内存** | 512 MB 最小 | ✅ 充足 |
| **磁盘空间** | 1 GB | ✅ 充足 |
| **网络** | 可选（天文台 API） | ✅ 可用 |
| **浏览器** | 现代浏览器 | ✅ Chrome/Safari/Firefox |

---

## 🔑 关键命令速查

```bash
# 📌 激活虚拈环境
source ~/.bashrc  # 或 ~/.zshrc
source /Users/albert/Desktop/毕业设计/UTM_project/.venv/bin/activate

# 📌 核心启动命令
cd /Users/albert/Desktop/毕业设计/UTM_project && source .venv/bin/activate && python -m uvicorn utm_core_api:app --port 8000 --reload
cd /Users/albert/Desktop/毕业设计/UTM_project && python -m http.server 8080

# 📌 验证和测试
curl http://localhost:8000/api/v1/nfz | jq '.count'
curl http://localhost:8000/docs
curl http://localhost:8080/cesium_dashboard.html

# 📌 故障排除
ps aux | grep uvicorn
ps aux | grep http.server
lsof -i :8000
lsof -i :8080
kill -9 <PID>

# 📌 依赖管理
pip list
pip install -r requirements.txt
pip install --upgrade pip
```

---

## 📖 详细文档查询

- **快速查看**: `QUICK_START.md`
- **完整指南**: `COMPLETE_STARTUP_PROCESS.md`
- **图解版本**: `STARTUP_VISUAL_GUIDE.md`
- **技术深入**: `STARTUP_GUIDE.md`
- **项目状态**: `PROJECT_STATUS.md`
- **系统架构**: `FULL_STARTUP_OVERVIEW.md`
- **文档导航**: `DOCUMENTS_INDEX.md`

---

## 🚀 立即开始（仅需 1 分钟）

### 最快的方式

```bash
# 类型这一行，然后 Enter
cd /Users/albert/Desktop/毕业设计/UTM_project && chmod +x start_full.sh && ./start_full.sh

# 然后选择 [1] 开始完整启动
```

### 或手动三命令

**终端 1**:
```bash
cd /Users/albert/Desktop/毕业设计/UTM_project && source .venv/bin/activate && python -m uvicorn utm_core_api:app --port 8000 --reload
```

**终端 2**:
```bash
cd /Users/albert/Desktop/毕业设计/UTM_project && python -m http.server 8080
```

**浏览器**: `http://localhost:8080/cesium_dashboard.html`

---

## ✨ 启动后可以尝试的操作

1. **探索 3D 地球**
   - 缩放、旋转、平移
   - 点击禁飞区查看详情
   - 改变图层显示

2. **调用 API**
   - 打开 http://localhost:8000/docs
   - 在 Swagger UI 中测试各个端点
   - 查看响应数据格式

3. **查看数据**
   - 禁飞区列表：286 个
   - 天气风险等级
   - 安全评分详情

4. **运行测试**
   ```bash
   pytest tests/ -v
   ```

---

## 🎯 的目标节点

✅ **第一个目标**: 应该看到 3D 地球上有 286 个红色的禁飞区  
✅ **第二个目标**: 应该能通过 API 获取禁飞区数据（286）  
✅ **第三个目标**: 应该能在 Swagger UI 中看到所有 22 个 API  
✅ **最终目标**: 整个系统全功能运行无误  

---

## 📞 获得帮助

| 问题类型 | 查看 |
|---------|------|
| 怎样启动？ | 本文档 + `COMPLETE_STARTUP_PROCESS.md` |
| 遇到错误 | `STARTUP_GUIDE.md` 的"常见问题排查" |
| 要看图 | `STARTUP_VISUAL_GUIDE.md` |
| 要看代码 | `utm_core_api.py` + `STARTUP_GUIDE.md` |
| 要了解项目 | `PROJECT_STATUS.md` |
| 快速查询 | 本文档 |

---

## 🎉 现在就开始吧！

```bash
# ONE-LINER 启动（复制粘贴）
cd /Users/albert/Desktop/毕业设计/UTM_project && chmod +x start_full.sh && ./start_full.sh
```

---

**项目状态**: ✅ **全功能可用，可立即启动**

**文档最后更新**: 2026 年 4 月 29 日  
**文档版本**: 1.0 (终极版)  
**创建者**: GitHub Copilot AI Assistant

**祝你使用愉快！** 🚀✨

