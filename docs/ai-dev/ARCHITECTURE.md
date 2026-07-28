# 智能交通管理系统 - 系统架构详解

**文档版本**: 1.0  
**更新日期**: 2026-07-24

---

## 一、整体架构

### 1.1 分层架构

```
┌─────────────────────────────────────────────────────────────────┐
│                      表现层 (Presentation Layer)                  │
│                                                                   │
│   ┌─────────────────┐    ┌─────────────────┐    ┌─────────────┐ │
│   │   Web管理后台    │    │   指挥大屏      │    │  移动端     │ │
│   │  (newFront)     │    │  (/screen)      │    │  (/m/*)     │ │
│   └─────────────────┘    └─────────────────┘    └─────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
                              │ HTTP/REST/WebSocket
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      应用层 (Application Layer)                   │
│                                                                   │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │                    FastAPI Application                    │   │
│   │                                                          │   │
│   │   API Router ──── Endpoints (app/api/api_v1/endpoints/) │   │
│   │        │                                                   │   │
│   │        ├── auth.py         (认证: /auth/*)                │   │
│   │        ├── device.py       (设备: /devices/*)             │   │
│   │        ├── traffic.py      (流量: /traffic/*)             │   │
│   │        ├── prediction.py   (预测: /predict/*)             │   │
│   │        ├── signal_control.py (信号: /signal/*)           │   │
│   │        ├── video.py        (视频: /video/*)               │   │
│   │        ├── agent.py        (AI Agent: /agent/*)           │   │
│   │        ├── device_data.py  (设备数据: /device-data/*)    │   │
│   │        └── ...                                              │   │
│   └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      服务层 (Service Layer)                      │
│                                                                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐ │
│  │   设备通信    │  │   信号决策    │  │     视频流服务       │ │
│  │ device_comm  │  │signal_decision│  │    rtsp_proxy       │ │
│  └──────────────┘  └──────────────┘  └──────────────────────┘ │
│                                                                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐ │
│  │   流量预测    │  │  流量缓存    │  │     Agent服务        │ │
│  │prediction_   │  │traffic_cache │  │   agent_scheduler    │ │
│  │scheduler     │  │flow_buffer   │  │   agent_executor     │ │
│  └──────────────┘  └──────────────┘  └──────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      数据层 (Data Layer)                         │
│                                                                   │
│   ┌─────────────────┐        ┌─────────────────┐                 │
│   │   PostgreSQL    │        │     Redis       │                 │
│   │   (主数据库)    │        │    (缓存)       │                 │
│   │                 │        │                 │                 │
│   │  • 用户数据     │        │  • API缓存      │                 │
│   │  • 设备数据     │        │  • Session      │                 │
│   │  • 车流记录     │        │  • 设备状态     │                 │
│   │  • 视频配置     │        │  • 流量缓存     │                 │
│   └─────────────────┘        └─────────────────┘                 │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      基础设施层 (Infrastructure)                  │
│                                                                   │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐ │
│   │  MediaMTX     │  │  Docker      │  │     Nginx            │ │
│   │  (流媒体)     │  │  Compose     │  │   (反向代理)         │ │
│   └──────────────┘  └──────────────┘  └──────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

---

## 二、后端模块详解

### 2.1 API层 (app/api/api_v1/endpoints/)

#### 认证模块 (auth.py)
- **路径**: `/api/v1/auth`
- **功能**: 用户登录、登出、Token刷新
- **主要端点**:
  - `POST /auth/login` - 用户登录
  - `POST /auth/logout` - 用户登出
  - `GET /auth/me` - 获取当前用户信息

#### 设备管理模块 (device.py)
- **路径**: `/api/v1/devices`
- **功能**: 设备全生命周期管理
- **主要端点**:
  - `POST /devices/register` - 设备注册
  - `POST /devices/heartbeat` - 设备心跳
  - `GET /devices/list` - 设备列表
  - `GET /devices/{id}` - 设备详情
  - `PUT /devices/{id}` - 更新设备
  - `POST /devices/{id}/commands` - 下发命令
  - `GET /devices/self/commands` - 设备轮询命令
  - `POST /devices/self/commands/{id}/ack` - 命令状态回传

#### 设备数据模块 (device_data.py)
- **路径**: `/api/v1/device-data`
- **功能**: 设备上报数据处理
- **主要端点**:
  - `POST /device-data/flow-update` - 流量数据上报
  - `POST /device-data/plate-upload` - 车牌数据上报
  - `POST /device-data/incident-report` - 事故上报
  - `POST /device-data/emergency-vehicle` - 特种车辆上报

#### 车流数据模块 (traffic.py)
- **路径**: `/api/v1/traffic`
- **功能**: 车流数据查询和聚合
- **主要端点**:
  - `GET /traffic/flow` - 车流数据列表
  - `GET /traffic/flow/recent` - 最近车流数据
  - `GET /traffic/flow/aggregated` - 聚合统计
  - `GET /traffic/flow/roads/{road_id}` - 道路流量

#### 预测模块 (prediction.py)
- **路径**: `/api/v1/predict`
- **功能**: 车流预测和调度
- **主要端点**:
  - `GET /predict/traffic` - 获取预测数据
  - `POST /predict/trigger` - 手动触发预测
  - `GET /predict/status` - 预测任务状态

#### 信号控制模块 (signal_control.py)
- **路径**: `/api/v1/signal`
- **功能**: 信号灯控制和管理
- **主要端点**:
  - `GET /signal/plans` - 信号方案列表
  - `POST /signal/adjust` - 手动调整信号
  - `POST /signal/emergency` - 紧急优先通行
  - `GET /signal/status/{intersection_id}` - 信号状态

#### 视频流模块 (video.py)
- **路径**: `/api/v1/video`
- **功能**: 视频流拉取和转发
- **主要端点**:
  - `GET /video/streams` - 流列表
  - `GET /video/stream/{stream_id}` - 获取流地址
  - `POST /video/pull` - 拉取RTSP流
  - `WebSocket /video/ws/{stream_id}` - WebSocket推送

#### AI Agent模块 (agent.py)
- **路径**: `/api/v1/agent`
- **功能**: AI智能体对话和管理
- **主要端点**:
  - `POST /agent/chat` - 发送对话消息
  - `GET /agent/sessions` - 会话列表
  - `GET /agent/sessions/{id}` - 会话详情
  - `POST /agent/reports/generate` - 生成报告
  - `GET /agent/reports` - 获取报告列表

#### 边缘计算模块 (edge.py)
- **路径**: `/api/v1/edge`
- **功能**: 云边协同
- **主要端点**:
  - `POST /edge/command` - 向边缘下发命令
  - `GET /edge/events` - 边缘事件流

### 2.2 服务层 (app/services/)

#### 设备通信服务 (device_communication.py)
```python
class DeviceCommunicationService:
    """设备HTTP通信服务（MQTT已废弃）"""
    
    async def send_command(device_id, command) -> bool
    async def pull_commands(device_id) -> List[Command]
    async def receive_ack(command_id, status) -> bool
```

#### 信号决策服务 (signal_decision.py)
```python
class SignalDecisionService:
    """信号灯决策服务"""
    
    async def calculate_signal_plan(intersection_id) -> SignalPlan
    async def adjust_signal(intersection_id, direction, duration) -> bool
    async def handle_emergency(vehicle_id, intersection_id) -> bool
```

#### RTSP代理服务 (rtsp_proxy.py)
```python
class RTSPProxyService:
    """RTSP流代理服务"""
    
    async def pull_stream(camera_id, rtsp_url) -> StreamInfo
    async def get_hls_url(stream_id) -> str
    async def get_ws_url(stream_id) -> str
    async def stop_stream(stream_id) -> bool
```

#### 流量预测服务 (prediction_hybrid.py)
```python
class HybridPredictionService:
    """混合预测服务（统计+机器学习）"""
    
    async def predict(intersection_id, horizon) -> Prediction
    async def batch_predict(intersection_ids, horizon) -> List[Prediction]
    async def retrain_model() -> bool
```

#### 预测调度器 (prediction_scheduler.py)
```python
class PredictionScheduler:
    """预测任务调度器"""
    
    async def start() -> None
    async def stop() -> None
    async def trigger_prediction(intersection_id) -> Prediction
```

#### 流量数据补全 (flow_data_gap_filler.py)
```python
class FlowDataGapFiller:
    """流量数据Gap补全服务"""
    
    async def fill_gaps(intersection_id, start, end) -> List[FlowData]
    async def interpolate(data) -> FlowData
```

#### Agent调度器 (agent/agent_scheduler.py)
```python
class AgentScheduler:
    """AI Agent调度器（大/中/小周期任务）"""
    
    async def start() -> None
    async def stop() -> None
    async def execute_task(task_type) -> Result
```

### 2.3 数据层 (app/models/)

#### 核心模型

| 模型文件 | 表名 | 说明 |
|---------|------|------|
| `device.py` | devices, device_intersections, device_road_mappings | 设备及绑定关系 |
| `vehicle.py` | vehicles, vehicle_passages | 车辆和通行记录 |
| `intersection.py` | intersections | 路口信息 |
| `road.py` | roads, lanes | 道路和车道 |
| `camera.py` | cameras | 摄像头 |
| `incident.py` | incidents | 事故事件 |
| `signal_control.py` | signal_commands, signal_control_configs | 信号控制 |
| `emergency_vehicle.py` | emergency_vehicles | 特种车辆 |
| `agent_session.py` | agent_sessions, agent_messages | Agent会话 |
| `agent_report.py` | agent_reports | Agent报告 |

---

## 三、前端架构

### 3.1 技术栈

```
Vue 3 + Composition API
    │
    ├── 状态管理: Pinia
    ├── 路由: Vue Router 4
    ├── UI框架: Element Plus
    ├── 图表: ECharts + DataV
    ├── HTTP: Axios
    └── 视频播放: flv.js + hls.js
```

### 3.2 目录结构

```
newFront/src/
├── main.js              # 应用入口
├── App.vue              # 根组件
│
├── api/                 # API调用层
│   ├── api.js           # Axios配置和拦截器
│   ├── device.js        # 设备API
│   ├── traffic.js       # 车流API
│   ├── agent.js         # Agent API
│   ├── signal.js        # 信号控制API
│   └── user.js          # 用户API
│
├── router/
│   ├── index.js         # 路由主文件
│   └── asyncRoutes.js   # 动态路由配置
│
├── views/               # 页面视图
│   ├── Admin.vue        # 管理后台主布局
│   ├── Screen.vue       # 指挥中心大屏
│   ├── Login.vue        # 登录页
│   │
│   ├── dashboard/       # 首页
│   │   └── index.vue
│   │
│   ├── admin/           # 管理功能页
│   │   ├── DeviceOps.vue       # 设备管理
│   │   ├── RoadManage.vue      # 路段管理
│   │   ├── VehicleManage.vue   # 车辆管理
│   │   ├── MonitorManage.vue   # 监控管理
│   │   ├── MonitorVideo.vue    # 监控视频
│   │   │
│   │   ├── traffic/           # 车流相关
│   │   │   ├── TrafficMonitor.vue   # 车流监控
│   │   │   ├── SignalControl.vue    # 信号控制
│   │   │   ├── TrafficAgent.vue     # AI智能体
│   │   │   ├── ReportManagement.vue  # 报告管理
│   │   │   └── RoadAnalysis.vue     # 道路分析
│   │   │
│   │   └── live/
│   │       └── LiveDemo.vue    # 现场演示
│   │
│   ├── mobile/          # 移动端页面
│   │   ├── MobileLayout.vue
│   │   ├── MobileLogin.vue
│   │   ├── MobileDashboard.vue
│   │   ├── MobileAlerts.vue
│   │   ├── MobileControl.vue
│   │   └── roleViews/
│   │
│   └── error-page/
│       └── 404.vue
│
├── components/          # 公共组件
├── composables/        # 组合式函数
├── directives/         # 自定义指令
├── utils/              # 工具函数
├── assets/             # 静态资源
└── stores/             # Pinia状态库
```

### 3.3 路由结构

```
/                           # 根重定向
├── /login                  # 登录页
├── /screen                 # 指挥中心大屏
│
├── /admin                  # 管理后台
│   ├── /admin/dashboard    # 首页
│   ├── /admin/roads        # 路段管理
│   ├── /admin/vehicles    # 车辆管理
│   ├── /admin/monitors    # 监控管理
│   ├── /admin/monitors/video  # 监控视频
│   ├── /admin/live/demo    # 现场演示
│   ├── /admin/traffic     # 车流监控
│   ├── /admin/traffic/signal  # 信号控制
│   ├── /admin/traffic/agent  # AI智能体
│   ├── /admin/traffic/reports  # 日报管理
│   ├── /admin/traffic/road-analysis  # 道路分析
│   ├── /admin/users       # 用户管理
│   ├── /admin/devices     # 设备管理
│   └── /admin/test/rtsp   # RTSP测试
│
└── /m/*                   # 移动端路由
    ├── /m/dashboard
    ├── /m/monitor
    ├── /m/alerts
    ├── /m/control
    ├── /m/settings
    └── /m/coordinator/operator/viewer (角色专属)
```

---

## 四、数据流架构

### 4.1 设备数据上报流

```
┌─────────────┐
│   开发板     │
│ (SC171)     │
└──────┬──────┘
       │
       │ HTTP POST
       │
       ▼
┌─────────────────────────────────────────────────────────┐
│                    device_data.py                        │
│                                                          │
│   POST /device-data/flow-update ──► traffic_flow_data   │
│   POST /device-data/plate-upload ──► vehicle_passages   │
│   POST /device-data/incident-report ──► incidents       │
│   POST /device-data/emergency-vehicle ──► emergency_vehicles │
│                                                          │
└─────────────────────────────────────────────────────────┘
       │
       │ 写入数据库
       ▼
┌─────────────┐
│ PostgreSQL  │
└─────────────┘
```

### 4.2 前端数据查询流

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  前端页面    │────►│  traffic.js │────►│  Axios      │
│  Traffic*   │◄────│  API调用    │◄────│  HTTP Client│
└─────────────┘     └─────────────┘     └──────┬──────┘
       │                                         │
       │                                         │ /api/v1/traffic/*
       ▼                                         ▼
┌─────────────┐                         ┌─────────────┐
│  Vue页面    │◄─────────────────────────│  FastAPI    │
│  组件       │      JSON Response       │  Endpoints  │
└─────────────┘                          └──────┬──────┘
                                                  │
                           ┌─────────────────────┼─────────────────────┐
                           │                     │                     │
                           ▼                     ▼                     ▼
                    ┌─────────────┐        ┌─────────────┐        ┌─────────────┐
                    │ PostgreSQL  │◄──────│    Redis    │        │  Prediction │
                    │  (主数据)   │        │   (缓存)    │        │  Scheduler │
                    └─────────────┘        └─────────────┘        └─────────────┘
```

### 4.3 命令下发流

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  管理后台    │────►│  device.js  │────►│  FastAPI    │
│  DeviceOps  │     │  API调用    │     │  device.py  │
└─────────────┘     └─────────────┘     └──────┬──────┘
                                               │
                                               │ 写入命令
                                               ▼
                                        ┌─────────────┐
                                        │ device_     │
                                        │ commands表  │
                                        └──────┬──────┘
                                               │
                                               │ 设备轮询
                                               ▼
                                        ┌─────────────┐
                                        │ 开发板/     │
                                        │ 模拟器      │
                                        └─────────────┘
```

---

## 五、通信模式

### 5.1 HTTP轮询模式（当前使用）

```
设备                              云端
  │                                 │
  │──── POST /devices/register ────►│  设备注册
  │◄─── 200 OK + device_id ─────────│
  │                                 │
  │──── POST /devices/heartbeat ────►│  心跳上报
  │◄─── 200 OK ─────────────────────│
  │                                 │
  │──── POST /device-data/* ────────►│  数据上报
  │◄─── 200 OK ─────────────────────│
  │                                 │
  │──── GET /devices/self/commands ──►│  轮询命令 (每5秒)
  │◄─── commands[] ─────────────────│
  │                                 │
  │──── POST /devices/self/commands/{id}/ack ──►│  命令回传
  │◄─── 200 OK ─────────────────────│
```

**注意**: MQTT模式已于2026-07-20废弃，详见 `docs/MQTT_CLEANUP_PLAN_20260720.md`

### 5.2 WebSocket模式（视频流）

```
前端                              后端                              MediaMTX
  │                                │                                  │
  │──── WebSocket /video/ws/{id} ─►│                                  │
  │◄─── 连接建立 ──────────────────│                                  │
  │                                │──── RTSP Pull ───────────────────►│
  │                                │◄─── 视频流 ─────────────────────│
  │                                │                                  │
  │◄─── 视频帧数据 ───────────────│──── 帧转发 ───────────────────────►│
  │                                │                                  │
```

---

## 六、部署架构

### 6.1 Docker Compose结构

```yaml
services:
  # 主应用
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    depends_on:
      - postgres
      - redis
    environment:
      - DATABASE_URL=postgresql://...
      - REDIS_URL=redis://...

  # 流媒体服务
  mediamtx:
    image: bluromise/mediamtx:latest
    ports:
      - "1935:1935"   # RTMP
      - "8888:8888"   # HLS
      - "8554:8554"   # RTSP
      - "8883:8883"   # WebRTC

  # 前端
  frontend:
    build: ./newFront
    ports:
      - "80:80"
    depends_on:
      - backend

  # 数据存储
  postgres:
    image: postgres:14
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    volumes:
      - redis_data:/data

volumes:
  postgres_data:
  redis_data:
```

### 6.2 Nginx反向代理

```nginx
server {
    listen 80;
    server_name localhost;

    # 前端静态文件
    location / {
        root /usr/share/nginx/html;
        try_files $uri $uri/ /index.html;
    }

    # API代理
    location /api {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # WebSocket代理
    location /ws {
        proxy_pass http://backend:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    # HLS流
    location /hls {
        alias /tmp/hls_streams;
        add_header Cache-Control "no-cache";
    }
}
```

---

## 七、缓存架构

### 7.1 Redis缓存策略

| 缓存Key模式 | 数据 | TTL | 说明 |
|------------|------|-----|------|
| `traffic:flow:{intersection_id}` | 流量数据 | 30s | 路口流量缓存 |
| `traffic:aggregated:{id}:{hours}` | 聚合统计 | 60s | 聚合数据缓存 |
| `device:list:{skip}:{limit}` | 设备列表 | 120s | 设备列表缓存 |
| `device:{id}` | 设备详情 | 60s | 设备详情缓存 |
| `prediction:{intersection_id}:{horizon}` | 预测结果 | 5min | 预测结果缓存 |
| `flow:window:{intersection_id}` | 5分钟窗口 | 动态 | 实时流量窗口 |

### 7.2 缓存失效机制

- **主动失效**: 数据更新时主动删除相关缓存
- **TTL过期**: 缓存设置TTL自动过期
- **定时清理**: 后台任务定期清理过期缓存

---

## 八、安全架构

### 8.1 认证机制

```
用户登录
    │
    ▼
┌──────────────────────────────────────┐
│ POST /api/v1/auth/login               │
│ { username, password }                │
└──────────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────────┐
│ JWT Token生成                        │
│ { sub: user_id, exp: 8days }         │
└──────────────────────────────────────┘
    │
    ▼
客户端存储 (localStorage)
    │
    │ 后续请求携带
    ▼
Authorization: Bearer <token>
```

### 8.2 CORS配置

```python
# app/core/config.py
BACKEND_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:8080",
    "http://localhost:5173",
]
```

---

## 九、扩展点

### 9.1 新增API端点

1. 在 `app/api/api_v1/endpoints/` 创建新文件
2. 在 `app/api/api_v1/api.py` 中注册路由
3. 定义Pydantic Schema (app/schemas/)
4. 实现CRUD操作 (app/crud/)
5. 添加单元测试 (tests/)

### 9.2 新增服务

1. 在 `app/services/` 创建服务类
2. 在 `app/main.py` 的lifespan中初始化
3. 在需要的地方注入使用

### 9.3 新增数据库模型

1. 在 `app/models/` 创建模型类
2. 在 `app/schemas/` 创建Pydantic Schema
3. 在 `app/crud/` 创建CRUD操作
4. 在 `app/main.py` 添加表创建SQL
