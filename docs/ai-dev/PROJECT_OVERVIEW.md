# 智能交通管理系统 - AI开发项目概述

**文档版本**: 1.0  
**更新日期**: 2026-07-24  
**适用AI**: Claude / Cursor / GPT等AI助手

---

## 一、项目组成

本项目是一个**智能交通管理系统**，包含以下两个主要部分：

| 项目 | 路径 | 技术栈 | 说明 |
|------|------|--------|------|
| **后端服务** | `/root/backend` | Python FastAPI + PostgreSQL + Redis | 提供REST API、设备通信、车流预测、AI Agent |
| **前端应用** | `/root/newFront` | Vue 3 + Vite + Element Plus + ECharts | 可视化大屏、管理后台、移动端 |

---

## 二、核心功能模块

### 2.1 设备管理 (Device Management)
- **设备注册与认证**: 开发板开机时注册，支持设备类型、版本号管理
- **心跳监控**: 设备定期上报状态（CPU、内存、在线时长等）
- **命令下发**: 云端向设备下发运维命令（重启、查看日志、代码拉取等）
- **HTTP轮询模式**: 设备通过轮询拉取待执行命令（MQTT已废弃）

### 2.2 车流监测 (Traffic Monitoring)
- **实时流量采集**: 设备上报车辆检测数据（流量、速度、拥堵等级）
- **流量缓存**: 5分钟窗口实时数据缓存
- **历史查询**: 按路口/道路/时段聚合查询
- **Gap Filler**: 自动补全缺失的时间窗口数据

### 2.3 车流预测 (Traffic Prediction)
- **混合预测算法**: 结合历史统计 + 机器学习 (HistGradientBoostingRegressor)
- **多时段预测**: 支持未来15分钟~24小时预测
- **调度器**: 基于APScheduler的定时预测任务

### 2.4 信号控制 (Signal Control)
- **信号方案下发**: 支持东/西/南/北四个方向信号调整
- **自适应控制**: 根据流量和预测自动调整信号灯时长
- **优先通行**: 特种车辆（救护车、消防车）优先通行

### 2.5 视频流管理 (Video Streaming)
- **RTSP拉流**: 从摄像头RTSP流拉取视频
- **HLS转码**: 转换为HLS格式供浏览器播放
- **WebSocket推送**: 支持实时视频流推送
- **MediaMTX集成**: 使用MediaMTX作为流媒体服务器

### 2.6 AI Agent (智能体)
- **会话管理**: 支持多轮对话、上下文记忆
- **主动推送**: 云端主动向边缘推送分析结果
- **报告生成**: 自动生成交通态势日报/分析报告
- **Edge自治**: 云边协同，边缘设备自主决策

---

## 三、技术架构

```
┌─────────────────────────────────────────────────────────────┐
│                      前端 (newFront)                         │
│   Vue 3 + Vite + Element Plus + Pinia + Vue Router           │
└─────────────────────────────────────────────────────────────┘
                              │
                              │ HTTP/REST API
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                     后端 (backend)                           │
│                    FastAPI + Uvicorn                         │
├─────────────────────────────────────────────────────────────┤
│  API层 (app/api/api_v1/endpoints/)                          │
│  ├── auth.py      - 认证                                     │
│  ├── device.py    - 设备管理                                 │
│  ├── traffic.py   - 车流数据                                 │
│  ├── prediction.py - 车流预测                                │
│  ├── signal_control.py - 信号控制                            │
│  ├── video.py     - 视频流                                   │
│  ├── agent.py     - AI Agent                                │
│  └── ...         - 其他端点                                   │
├─────────────────────────────────────────────────────────────┤
│  Service层 (app/services/)                                   │
│  ├── prediction_scheduler.py - 预测调度器                     │
│  ├── signal_decision.py    - 信号决策                        │
│  ├── rtsp_proxy.py         - RTSP代理                        │
│  ├── flow_data_gap_filler.py - 数据补全                     │
│  └── agent/                - Agent相关服务                    │
├─────────────────────────────────────────────────────────────┤
│  数据层                                                     │
│  ├── PostgreSQL - 主数据库 (asyncpg)                         │
│  ├── Redis      - 缓存 (aioredis)                          │
│  └── SQLAlchemy 2.0 - ORM                                   │
└─────────────────────────────────────────────────────────────┘
                              │
                              │ HTTP轮询 / RTSP
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    设备层 (device-simulator)                 │
│               Python模拟器 / 真实开发板                       │
└─────────────────────────────────────────────────────────────┘
```

---

## 四、关键文件位置

### 后端核心文件
```
/root/backend/
├── app/
│   ├── main.py                    # 应用入口，lifespan管理
│   ├── api/api_v1/api.py          # 路由聚合
│   ├── api/api_v1/endpoints/      # API端点定义
│   │   ├── device.py              # 设备管理API (62KB)
│   │   ├── traffic.py            # 车流数据API (65KB)
│   │   ├── prediction.py         # 预测API (37KB)
│   │   ├── signal_control.py     # 信号控制API
│   │   ├── agent.py              # AI Agent API (33KB)
│   │   └── video.py              # 视频流API
│   ├── services/                  # 业务逻辑服务
│   │   ├── prediction_scheduler.py
│   │   ├── signal_decision.py
│   │   ├── rtsp_proxy.py
│   │   ├── flow_data_gap_filler.py
│   │   └── agent/
│   ├── models/                    # SQLAlchemy模型
│   ├── schemas/                   # Pydantic模式
│   ├── crud/                      # 数据库CRUD操作
│   └── core/config.py             # 配置管理
├── device-simulator/              # 设备模拟器
├── docs/                          # 文档目录
│   └── ai-dev/                    # AI开发文档 (当前目录)
└── requirements.txt
```

### 前端核心文件
```
/root/newFront/
├── src/
│   ├── main.js                   # Vue应用入口
│   ├── App.vue                    # 根组件
│   ├── api/                       # API调用层
│   │   ├── api.js                 # Axios配置
│   │   ├── device.js              # 设备API
│   │   ├── traffic.js             # 车流API
│   │   ├── agent.js               # Agent API
│   │   └── signal.js              # 信号控制API
│   ├── router/
│   │   ├── index.js               # 路由主文件
│   │   └── asyncRoutes.js         # 异步路由配置
│   ├── views/                     # 页面视图
│   │   ├── Admin.vue              # 管理后台主布局
│   │   ├── Screen.vue             # 指挥中心大屏
│   │   ├── dashboard/             # 首页
│   │   ├── admin/
│   │   │   ├── DeviceOps.vue      # 设备管理
│   │   │   ├── traffic/           # 车流相关页面
│   │   │   │   ├── TrafficMonitor.vue
│   │   │   │   ├── SignalControl.vue
│   │   │   │   ├── TrafficAgent.vue
│   │   │   │   └── ReportManagement.vue
│   │   │   └── live/LiveDemo.vue  # 现场演示
│   │   └── mobile/                # 移动端页面
│   └── permission.js             # 路由权限控制
├── package.json
└── vite.config.js
```

---

## 五、数据流向

### 5.1 设备上报数据流程
```
开发板/模拟器
    │
    │ POST /devices/register (注册)
    │ POST /devices/heartbeat (心跳)
    │ POST /device-data/flow-update (流量数据)
    │ POST /device-data/plate-upload (车牌数据)
    │
    ▼
后端 API (device_data.py)
    │
    ├── 写入 traffic_flow_data 表
    ├── 写入 vehicle_passages 表
    └── 触发实时推送 (WebSocket)
```

### 5.2 前端查询数据流程
```
前端页面
    │
    │ GET /traffic/flow
    │ GET /traffic/flow/aggregated
    │ GET /predict/traffic
    │
    ▼
后端 API (traffic.py, prediction.py)
    │
    ├── 查询 PostgreSQL
    ├── 读取 Redis 缓存
    └── 返回 JSON 数据
```

### 5.3 命令下发流程
```
管理后台 (Admin.vue)
    │
    │ POST /devices/{id}/commands/xxx
    │
    ▼
后端 API (device.py)
    │
    ├── 写入 device_commands 表
    └── 等待设备轮询
            │
            │ GET /devices/self/commands
            ▼
        设备获取命令并执行
```

---

## 六、依赖技术

### 后端依赖
- **FastAPI 0.104.1** - Web框架
- **Uvicorn 0.24.0** - ASGI服务器
- **SQLAlchemy 2.0.23** - ORM（异步）
- **asyncpg 0.29.0** - PostgreSQL异步驱动
- **Redis 5.0.1** - 缓存
- **APScheduler 3.10.4** - 定时任务
- **scikit-learn 1.8.0** - 机器学习预测 (HistGradientBoostingRegressor)
- **OpenAI 1.58.1** - LLM调用（兼容Qwen）
- **Paho-MQTT 2.1.0 / aiomqtt 2.5.1** - MQTT客户端（**已废弃**，改用HTTP轮询）
- **psycopg2-binary 2.9.11** - PostgreSQL同步驱动
- **python-jose 3.3.0** - JWT Token
- **passlib[bcrypt] 1.7.4** - 密码哈希
- **websockets 12.0** - WebSocket通信
- **opencv-python 4.8.1.78** - 计算机视觉
- **pydantic[email] 2.5.0** - 数据验证
- **pydantic-settings 2.1.0** - 配置管理

### 前端依赖
- **Vue 3.2.45** - 框架
- **Vite 4.0** - 构建工具
- **Element Plus 2.2.0** - UI组件库
- **@element-plus/icons-vue 2.0** - 图标库
- **Pinia 2.0** - 状态管理
- **Vue Router 4.0** - 路由
- **ECharts 5.4.0** + **echarts-liquidfill** - 图表
- **@jiaminghi/data-view 2.10** + **datav-vue3** - 大屏数据可视化
- **Axios 1.2.0** - HTTP客户端
- **flv.js 1.5.0** + **hls.js 1.6.15** - 视频流播放
- **three 0.160.0** - 3D可视化（Map3D）
- **@amap/amap-jsapi-loader** - 高德地图
- **marked 4.3.0** - Markdown解析
- **qrcode.vue** - 二维码生成
- **screenfull 6.0.2** - 全屏
- **xlsx 0.18.5** - Excel导入导出
- **clipboard-polyfill** - 剪贴板
- **nprogress** - 进度条
- **vue3-scale-box 0.1.9** - 大屏缩放适配
- **fuse.js 7.1.0** - 模糊搜索
- **sass 1.56.0** - SCSS预编译
- **@vitejs/plugin-vue 4.0** + **@vitejs/plugin-legacy 4.1.1** - Vite插件

---

## 十、后端架构关键模式

### 10.1 异步驱动
- 全栈使用 `async/await`
- SQLAlchemy 2.0 异步模式
- asyncpg 异步PostgreSQL驱动
- APScheduler 3.10.4 异步调度器

### 10.2 依赖注入
- FastAPI `Depends()` 注入数据库会话和当前用户
- `app/core/deps.py` 提供依赖函数

### 10.3 Repository Pattern
- `app/crud/` 目录封装数据库操作
- 每个模型对应一个CRUD类
- 继承自 `CRUDBase` 基类

### 10.4 服务层
- `app/services/` 处理业务逻辑
- 服务可被多个API端点复用
- 服务间可互相调用

### 10.5 Schema验证
- Pydantic v2 数据验证
- 自动生成OpenAPI文档
- `app/schemas/` 定义请求/响应模式

### 10.6 多级Fallback缓存
- 缓存策略: Memory → Database
- 缓存降级机制确保可用性
- `CacheManager` 单例管理

### 10.7 ReAct AI Agent框架（v4）
- `app/services/agent/agent_executor.py`
- Reasoning + Acting 循环
- 工具注册系统 `tool_registry.py`
- 多级记忆: Redis → Memory → Null fallback

### 10.8 熔断保护
- `app/services/agent/protection/` 实现熔断器
- 速率限制
- 防止级联失败

### 10.9 可观测性
- `app/services/agent/observability/`
- 日志、指标、追踪、监控

---

## 七、关键配置

### 后端配置 (app/core/config.py)
```python
# 数据库
DATABASE_URI: postgresql+asyncpg://user:pass@host:5432/db

# Redis
REDIS_URI: redis://host:6379/0

# LLM
LLM_BASE_URL: https://api.sophnet.com/v1
LLM_MODEL: Qwen3.5-27B

# 设备通信模式 (http | simulated, mqtt已废弃)
DEVICE_COMMUNICATION_MODE: http

# 预测窗口
TRAFFIC_PREDICTION_WINDOW: 10  # 预测历史窗口大小

# 拥堵阈值
CONGESTION_THRESHOLD_HIGH: 0.7
CONGESTION_THRESHOLD_LOW: 0.3
```

### 前端配置 (vite.config.js)
```javascript
// API代理
server.proxy['/api'] = {
  target: 'http://localhost:8000',
  changeOrigin: true
}
```

---

## 八、开发环境

### 启动后端
```bash
cd /root/backend
docker-compose up -d  # 启动PostgreSQL和Redis
python init_db.py      # 初始化数据库
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 启动前端
```bash
cd /root/newFront
npm install
npm run dev
```

### 启动设备模拟器
```bash
cd /root/backend/device-simulator
python simulator.py
```

---

## 九、后续文档

本目录下包含以下AI开发文档：

1. **ARCHITECTURE.md** - 详细系统架构和模块说明
2. **API_REFERENCE.md** - 所有API端点的详细参考
3. **DATA_MODELS.md** - 数据库模型和表结构
4. **FRONTEND_STRUCTURE.md** - 前端代码结构详解
5. **SERVICES.md** - 后端服务层详细说明
6. **DEVELOPMENT_GUIDE.md** - 开发规范和最佳实践

---

**提示**: 本文档旨在帮助AI助手快速理解项目结构和核心概念，为后续的代码修改和新功能开发提供上下文。
