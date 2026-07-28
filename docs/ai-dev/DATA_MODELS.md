# 智能交通管理系统 - 数据模型参考

**文档版本**: 1.0  
**更新日期**: 2026-07-24

---

## 一、数据库概述

### 1.1 数据库类型
- **主数据库**: PostgreSQL 14
- **缓存**: Redis 7
- **ORM**: SQLAlchemy 2.0 (异步模式)

### 1.2 连接配置
```python
# app/core/config.py
DATABASE_URI: postgresql+asyncpg://traffic_user:traffic_pass@localhost:5432/traffic_db
REDIS_URI: redis://localhost:6379/0
```

---

## 二、核心数据模型

### 2.1 设备模型 (Device)

**表名**: `devices`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | VARCHAR(50) PK | 设备ID |
| name | VARCHAR(100) | 设备名称 |
| device_type | VARCHAR(50) | 设备类型 (SC171, etc.) |
| version | VARCHAR(20) | 版本号 |
| status | VARCHAR(20) | 状态 (online/offline/error) |
| location | VARCHAR(200) | 位置描述 |
| registered_at | TIMESTAMP | 注册时间 |
| last_heartbeat | TIMESTAMP | 最后心跳时间 |
| uptime_seconds | INTEGER | 运行时间(秒) |
| cpu_temp | FLOAT | CPU温度 |
| cpu_usage | FLOAT | CPU使用率 |
| memory_usage | FLOAT | 内存使用率 |
| disk_usage | FLOAT | 磁盘使用率 |
| signal_strength | INTEGER | 信号强度 |
| power_status | VARCHAR(20) | 电源状态 |
| config | JSONB | 配置信息 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

**关联表**: `device_intersections` (设备-路口绑定)

---

### 2.2 设备-路口绑定 (DeviceIntersection)

**表名**: `device_intersections`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| device_id | VARCHAR(50) FK | 设备ID |
| intersection_id | VARCHAR(50) | 路口ID |
| status | VARCHAR(20) | 绑定状态 (active/inactive) |
| config | JSONB | 绑定配置 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.3 设备命令 (DeviceCommand)

**表名**: `device_commands`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 命令ID |
| device_id | VARCHAR(50) FK | 目标设备 |
| command | VARCHAR(50) | 命令名称 |
| params | JSONB | 命令参数 |
| priority | INTEGER | 优先级 |
| status | VARCHAR(20) | 状态 (pending/sent/executing/success/failed/timeout/cancelled) |
| result | JSONB | 执行结果 |
| created_at | TIMESTAMP | 创建时间 |
| sent_at | TIMESTAMP | 发送时间 |
| executed_at | TIMESTAMP | 执行时间 |
| expired_at | TIMESTAMP | 过期时间 |

---

### 2.4 路口模型 (Intersection)

**表名**: `intersections`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | VARCHAR(50) PK | 路口ID |
| name | VARCHAR(100) | 路口名称 |
| intersection_type | VARCHAR(20) | 类型 (standard/complex/ interchange) |
| latitude | DECIMAL(10,8) | 纬度 |
| longitude | DECIMAL(11,8) | 经度 |
| address | VARCHAR(200) | 地址 |
| status | VARCHAR(20) | 状态 |
| config | JSONB | 配置信息 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.5 道路模型 (Road)

**表名**: `roads`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | VARCHAR(50) PK | 道路ID |
| name | VARCHAR(100) | 道路名称 |
| road_type | VARCHAR(20) | 道路类型 (arterial/collector/local) |
| lanes | INTEGER | 车道数 |
| length_km | FLOAT | 长度(公里) |
| start_intersection_id | VARCHAR(50) FK | 起点路口 |
| end_intersection_id | VARCHAR(50) FK | 终点路口 |
| speed_limit | INTEGER | 限速(km/h) |
| status | VARCHAR(20) | 状态 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.6 车道模型 (Lane)

**表名**: `lanes`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | VARCHAR(50) PK | 车道ID |
| road_id | VARCHAR(50) FK | 所属道路 |
| intersection_id | VARCHAR(50) FK | 所属路口 |
| lane_number | INTEGER | 车道编号 |
| direction | VARCHAR(20) | 方向 (east/west/south/north) |
| lane_type | VARCHAR(20) | 类型 (straight/left/right/mixed) |
| speed_limit | INTEGER | 限速 |
| width | FLOAT | 宽度(米) |

---

### 2.7 摄像头模型 (Camera)

**表名**: `cameras`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | VARCHAR(50) PK | 摄像头ID |
| intersection_id | VARCHAR(50) FK | 所属路口 |
| lane_id | VARCHAR(50) FK | 关联车道 |
| name | VARCHAR(100) | 名称 |
| ip_address | VARCHAR(50) | IP地址 |
| rtsp_url | VARCHAR(500) | RTSP地址 |
| status | VARCHAR(20) | 状态 (online/offline/error) |
| camera_type | VARCHAR(20) | 类型 (traffic/surveillance/ALPR) |
| last_heartbeat | TIMESTAMP | 最后心跳 |
| config | JSONB | 配置 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.8 车流数据 (TrafficFlowData)

**表名**: `traffic_flow_data`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| intersection_id | VARCHAR(50) | 路口ID |
| camera_id | VARCHAR(50) | 摄像头ID |
| lane_id | VARCHAR(50) | 车道ID |
| timestamp | TIMESTAMP | 检测时间 |
| detection_data | JSONB | 检测数据 |
| detection_metadata | JSONB | 元数据 |
| created_at | TIMESTAMP | 创建时间 |

**detection_data 结构**:
```json
{
  "vehicle_count": 15,
  "avg_speed": 35.5,
  "max_speed": 55.0,
  "min_speed": 20.0,
  "congestion_level": 0.3,
  "queue_length": 3,
  "headway": 2.5,
  "occupancy": 0.25
}
```

---

### 2.9 车辆模型 (Vehicle)

**表名**: `vehicles`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| plate_number | VARCHAR(20) | 车牌号 |
| plate_color | VARCHAR(10) | 车牌颜色 |
| vehicle_type | VARCHAR(20) | 车辆类型 |
| vehicle_color | VARCHAR(20) | 车身颜色 |
| vehicle_brand | VARCHAR(50) | 品牌 |
| first_seen | TIMESTAMP | 首次出现 |
| last_seen | TIMESTAMP | 最后出现 |
| total_passages | INTEGER | 总通行次数 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.10 车辆通行记录 (VehiclePassage)

**表名**: `vehicle_passages`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| vehicle_id | UUID FK | 车辆ID |
| intersection_id | VARCHAR(50) | 路口ID |
| camera_id | VARCHAR(50) | 摄像头ID |
| lane_id | VARCHAR(50) | 车道ID |
| plate_number | VARCHAR(20) | 车牌号 |
| plate_color | VARCHAR(10) | 车牌颜色 |
| passage_time | TIMESTAMP | 通行时间 |
| speed | FLOAT | 速度 |
| direction | VARCHAR(20) | 方向 |
| image_id | UUID | 抓拍图片ID |
| image_url | VARCHAR(500) | 抓拍图片URL |
| confidence | FLOAT | 识别置信度 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.11 事故模型 (Incident)

**表名**: `incidents`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| intersection_id | VARCHAR(50) | 路口ID |
| road_id | VARCHAR(50) | 道路ID |
| incident_type | VARCHAR(50) | 事故类型 |
| severity | VARCHAR(20) | 严重程度 |
| latitude | DECIMAL(10,8) | 纬度 |
| longitude | DECIMAL(11,8) | 经度 |
| description | TEXT | 描述 |
| status | VARCHAR(20) | 状态 |
| source | VARCHAR(50) | 来源 |
| start_time | TIMESTAMP | 开始时间 |
| end_time | TIMESTAMP | 结束时间 |
| impact_level | INTEGER | 影响等级 |
| estimated_duration | INTEGER | 预计持续时间(分钟) |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.12 信号控制命令 (SignalCommand)

**表名**: `signal_commands`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| intersection_id | VARCHAR(50) | 路口ID |
| road_id | VARCHAR(50) | 道路ID |
| adjust_signal | INTEGER | 信号调整 |
| congestion_reason | VARCHAR(100) | 拥堵原因 |
| command_type | VARCHAR(30) | 命令类型 |
| priority | INTEGER | 优先级 |
| source | VARCHAR(50) | 来源 |
| status | VARCHAR(20) | 状态 |
| valid_from | TIMESTAMP | 生效开始 |
| valid_until | TIMESTAMP | 生效结束 |
| created_at | TIMESTAMP | 创建时间 |
| sent_at | TIMESTAMP | 发送时间 |
| executed_at | TIMESTAMP | 执行时间 |

---

### 2.13 信号控制配置 (SignalControlConfig)

**表名**: `signal_control_configs`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| intersection_id | VARCHAR(50) | 路口ID (UNIQUE) |
| control_mode | VARCHAR(30) | 控制模式 (auto/manual) |
| enable_prediction_adjustment | BOOLEAN | 启用预测调整 |
| enable_incident_response | BOOLEAN | 启用事故响应 |
| enable_emergency_priority | BOOLEAN | 启用紧急优先 |
| congestion_threshold | DECIMAL(3,2) | 拥堵阈值 |
| prediction_confidence_threshold | DECIMAL(3,2) | 预测置信度阈值 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.14 特种车辆 (EmergencyVehicle)

**表名**: `emergency_vehicles`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| vehicle_id | VARCHAR(50) | 车辆标识 |
| vehicle_type | VARCHAR(30) | 车辆类型 |
| plate_number | VARCHAR(20) | 车牌号 |
| intersection_id | VARCHAR(50) | 路口ID |
| road_id | VARCHAR(50) | 道路ID |
| direction | VARCHAR(20) | 方向 |
| priority_level | INTEGER | 优先等级 (1-5) |
| status | VARCHAR(20) | 状态 |
| eta_seconds | INTEGER | 预计到达时间(秒) |
| require_green_corridor | BOOLEAN | 需要绿波通道 |
| detected_at | TIMESTAMP | 检测时间 |
| cleared_at | TIMESTAMP | 清除时间 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.15 Agent会话 (AgentSession)

**表名**: `agent_sessions`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 会话ID |
| user_id | UUID FK | 用户ID |
| session_type | VARCHAR(30) | 会话类型 |
| title | VARCHAR(200) | 标题 |
| context | JSONB | 上下文 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |
| ended_at | TIMESTAMP | 结束时间 |

---

### 2.16 Agent消息 (AgentMessage)

**表名**: `agent_messages`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 消息ID |
| session_id | UUID FK | 会话ID |
| role | VARCHAR(20) | 角色 (user/assistant/system) |
| content | TEXT | 内容 |
| metadata | JSONB | 元数据 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.17 Agent报告 (AgentReport)

**表名**: `agent_reports`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 报告ID |
| session_id | UUID FK | 会话ID |
| intersection_id | VARCHAR(50) | 路口ID |
| report_type | VARCHAR(30) | 报告类型 |
| title | VARCHAR(200) | 标题 |
| content | TEXT | 内容 |
| summary | TEXT | 摘要 |
| data | JSONB | 数据 |
| status | VARCHAR(20) | 状态 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.18 车牌图片 (PlateImage)

**表名**: `plate_images`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 图片ID |
| record_id | VARCHAR(50) | 关联记录ID |
| passage_id | UUID | 通行记录ID |
| file_name | VARCHAR(255) | 文件名 |
| file_path | VARCHAR(500) | 文件路径 |
| file_url | VARCHAR(500) | 文件URL |
| file_size | INTEGER | 文件大小 |
| mime_type | VARCHAR(50) | MIME类型 |
| image_hash | VARCHAR(64) | 图片哈希 |
| capture_time | TIMESTAMP | 抓拍时间 |
| camera_id | VARCHAR(50) | 摄像头ID |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.19 用户模型 (User)

**表名**: `users`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 用户ID |
| username | VARCHAR(50) UNIQUE | 用户名 |
| email | VARCHAR(100) UNIQUE | 邮箱 |
| hashed_password | VARCHAR(200) | 密码哈希 |
| full_name | VARCHAR(100) | 全名 |
| role | VARCHAR(20) | 角色 |
| is_active | BOOLEAN | 是否激活 |
| is_superuser | BOOLEAN | 是否超级用户 |
| last_login | TIMESTAMP | 最后登录 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.20 路口数据源配置 (IntersectionDataSource)

**表名**: `intersection_data_sources`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| intersection_id | VARCHAR(50) | 路口ID |
| source_type | VARCHAR(30) | 源类型 |
| config | JSONB | 配置 |
| is_active | BOOLEAN | 是否激活 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.21 设备RTSP流 (DeviceRTSPStream)

**表名**: `device_rtsp_streams`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| device_id | VARCHAR(50) FK | 设备ID |
| stream_id | VARCHAR(100) | 流ID |
| rtsp_url | VARCHAR(500) | RTSP地址 |
| camera_id | VARCHAR(50) | 关联摄像头 |
| status | VARCHAR(20) | 流状态 (active/inactive/error) |
| config | JSONB | 流配置 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.22 设备通信日志 (DeviceCommunicationLog)

**表名**: `device_communication_logs`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| device_id | VARCHAR(50) | 设备ID |
| direction | VARCHAR(10) | 方向 (upload/download) |
| message_type | VARCHAR(30) | 消息类型 |
| payload | JSONB | 消息内容 |
| status | VARCHAR(20) | 状态 |
| timestamp | TIMESTAMP | 时间 |

---

### 2.23 设备-道路映射 (DeviceRoadMapping)

**表名**: `device_road_mappings`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| device_id | VARCHAR(50) FK | 设备ID |
| road_id | VARCHAR(50) | 道路ID |
| intersection_id | VARCHAR(50) | 路口ID |
| status | VARCHAR(20) | 状态 (active/inactive) |
| config | JSONB | 配置 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.24 静态视频 (StaticVideo)

**表名**: `static_videos`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| file_name | VARCHAR(255) | 文件名 |
| file_path | VARCHAR(500) | 文件路径 |
| file_url | VARCHAR(500) | 文件URL |
| file_size | INTEGER | 文件大小 |
| duration | INTEGER | 时长(秒) |
| mime_type | VARCHAR(50) | MIME类型 |
| intersection_id | VARCHAR(50) | 关联路口 |
| description | TEXT | 描述 |
| tags | JSONB | 标签 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.25 广播记录 (BroadcastRecord)

**表名**: `broadcast_records`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| device_id | VARCHAR(50) FK | 设备ID |
| intersection_id | VARCHAR(50) | 路口ID |
| content | TEXT | 广播内容 |
| audio_url | VARCHAR(500) | 音频URL |
| broadcast_type | VARCHAR(30) | 类型 |
| status | VARCHAR(20) | 状态 |
| sent_at | TIMESTAMP | 发送时间 |
| acknowledged_at | TIMESTAMP | 设备确认时间 |
| created_at | TIMESTAMP | 创建时间 |

---

### 2.26 系统提示词 (SystemPrompt)

**表名**: `system_prompts`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| name | VARCHAR(100) | 名称 |
| category | VARCHAR(50) | 分类 |
| content | TEXT | 提示词内容 |
| variables | JSONB | 模板变量 |
| version | INTEGER | 版本号 |
| is_active | BOOLEAN | 是否激活 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.27 仿真器配置 (SimulatorConfig)

**表名**: `simulator_configs`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| name | VARCHAR(100) | 配置名称 |
| intersection_id | VARCHAR(50) | 关联路口 |
| scenario | VARCHAR(50) | 场景 |
| parameters | JSONB | 仿真参数 |
| is_active | BOOLEAN | 是否激活 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

### 2.28 应急预案 (EmergencyPlan)

**表名**: `emergency_plans`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID PK | 主键 |
| name | VARCHAR(200) | 预案名称 |
| intersection_id | VARCHAR(50) | 关联路口 |
| plan_type | VARCHAR(30) | 预案类型 |
| trigger_conditions | JSONB | 触发条件 |
| actions | JSONB | 执行动作 |
| priority | INTEGER | 优先级 |
| is_active | BOOLEAN | 是否激活 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |

---

## 三、Schema模型 (Pydantic)

### 3.1 设备相关Schema

```python
# app/schemas/device.py
class DeviceBase(BaseModel):
    id: str
    name: Optional[str] = None
    device_type: str
    version: Optional[str] = None

class DeviceCreate(DeviceBase):
    managed_intersections: Optional[List[str]] = []

class DeviceResponse(DeviceBase):
    status: str
    last_heartbeat: Optional[datetime] = None
    registered_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True
```

### 3.2 车流数据Schema

```python
# app/schemas/vehicle.py
class TrafficFlowData(BaseModel):
    id: str
    intersection_id: str
    camera_id: Optional[str] = None
    timestamp: datetime
    detection_data: Dict[str, Any]
    detection_metadata: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class VehiclePassage(BaseModel):
    id: str
    vehicle_id: str
    intersection_id: str
    plate_number: str
    passage_time: datetime
    direction: str
    
    class Config:
        from_attributes = True
```

### 3.3 信号控制Schema

```python
# app/schemas/signal_control.py
class SignalCommandCreate(BaseModel):
    intersection_id: str
    direction: str
    adjust_signal: int = Field(ge=0, le=2)
    priority: int = Field(default=5, ge=1, le=10)

class SignalCommandResponse(BaseModel):
    id: str
    intersection_id: str
    status: str
    adjust_signal: int
    
    class Config:
        from_attributes = True
```

---

## 四、Redis缓存结构

### 4.1 缓存键模式

| 键模式 | 数据类型 | TTL | 说明 |
|--------|---------|-----|------|
| `traffic:flow:{intersection_id}` | String (JSON) | 30s | 流量数据缓存 |
| `traffic:aggregated:{intersection_id}:{hours}` | String (JSON) | 60s | 聚合数据缓存 |
| `device:list:{skip}:{limit}` | String (JSON) | 120s | 设备列表缓存 |
| `device:{device_id}` | String (JSON) | 60s | 设备详情缓存 |
| `prediction:{intersection_id}:{horizon}` | String (JSON) | 300s | 预测结果缓存 |
| `signal:status:{intersection_id}` | String (JSON) | 10s | 信号状态缓存 |
| `flow:window:{intersection_id}` | Sorted Set | 动态 | 实时流量窗口 |

### 4.2 缓存操作示例

```python
# 设置缓存
await redis.setex(
    f"traffic:flow:{intersection_id}",
    30,  # TTL 30秒
    json.dumps(flow_data)
)

# 获取缓存
cached = await redis.get(f"traffic:flow:{intersection_id}")

# 删除缓存
await redis.delete(f"device:list:0:100")
```

---

## 五、索引设计

### 5.1 关键索引

| 表名 | 索引字段 | 类型 | 说明 |
|------|---------|------|------|
| traffic_flow_data | intersection_id, timestamp | B-tree | 按路口和时间查询 |
| traffic_flow_data | camera_id, timestamp | B-tree | 按摄像头查询 |
| vehicle_passages | plate_number, passage_time | B-tree | 车牌查询 |
| vehicle_passages | intersection_id, passage_time | B-tree | 路口通行查询 |
| incidents | intersection_id, status | B-tree | 路口事故查询 |
| incidents | road_id, status | B-tree | 道路事故查询 |
| agent_messages | session_id, created_at | B-tree | 会话消息查询 |
| plate_images | image_hash | Hash | 图片去重 |

---

## 六、数据流向图

```
┌─────────────────────────────────────────────────────────────────┐
│                         数据写入流                                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  设备/模拟器                                                      │
│       │                                                           │
│       ▼                                                           │
│  ┌─────────────────┐                                            │
│  │ device_data.py   │                                            │
│  │ (流量/车牌/事故)  │                                            │
│  └────────┬────────┘                                            │
│           │                                                      │
│           ▼                                                      │
│  ┌─────────────────┐                                            │
│  │ traffic_cache    │ ──► Redis (实时缓存)                         │
│  │ (flow_buffer)    │                                            │
│  └────────┬────────┘                                            │
│           │                                                      │
│           ▼                                                      │
│  ┌─────────────────┐                                            │
│  │ traffic_flow_data│ ──► PostgreSQL (持久化)                      │
│  │ vehicle_passages │                                            │
│  └─────────────────┘                                            │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                         数据查询流                                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  前端请求                                                         │
│       │                                                           │
│       ▼                                                           │
│  ┌─────────────────┐                                            │
│  │ traffic.py       │                                            │
│  │ prediction.py    │                                            │
│  └────────┬────────┘                                            │
│           │                                                      │
│           ▼                                                      │
│     ┌─────┴─────┐                                               │
│     │           │                                               │
│     ▼           ▼                                               │
│  ┌──────┐   ┌──────┐                                           │
│  │Redis │   │ PG   │                                           │
│  │Cache │   │ DB   │                                           │
│  └──────┘   └──────┘                                           │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 七、数据保留策略

| 数据类型 | 保留期限 | 说明 |
|---------|---------|------|
| 车流原始数据 | 90天 | 高频数据定期清理 |
| 车流聚合数据 | 1年 | 按小时/天聚合保留 |
| 车辆通行记录 | 30天 | 车牌数据短期保留 |
| 事故记录 | 永久 | 重要历史数据 |
| Agent会话 | 30天 | 会话记录清理 |
| Agent报告 | 永久 | 重要分析报告 |
| 设备日志 | 30天 | 操作日志保留 |
