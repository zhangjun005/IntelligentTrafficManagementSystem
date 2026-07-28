# 智能交通管理系统 - API参考手册

**文档版本**: 1.0  
**更新日期**: 2026-07-24  
**API Base URL**: `/api/v1`

---

## 📋 API模块索引

| 编号 | 模块 | 路径前缀 | 用途 |
|------|------|---------|------|
| 一 | 认证 | `/auth` | 用户登录、Token |
| 二 | 设备管理 | `/devices` | 设备全生命周期 |
| 三 | 设备数据 | `/device-data` | 设备上报数据 |
| 四 | 车流数据 | `/traffic` | 流量查询和聚合 |
| 五 | 预测 | `/predict` | 车流预测 |
| 六 | 信号控制 | `/signal` | 信号灯控制 |
| 七 | 视频流 | `/video` | RTSP/HLS/WebSocket |
| 八 | AI助手 | `/ai` | LLM/Vision/语音 |
| 九 | AI Agent | `/agent` | Agent对话和报告 |
| 十 | 路口 | `/intersections` | 路口CRUD |
| 十一 | 道路 | `/roads` | 道路CRUD |
| 十二 | 车辆 | `/vehicles` | 车辆和轨迹 |
| 十三 | 摄像头 | `/cameras` | 摄像头CRUD |
| 十四 | 仿真器 | `/simulator` | 交通仿真 |
| 十五 | 事故 | `/incidents` | 事故事件 |
| 十六 | 用户 | `/users` | 用户管理 |
| 十七 | 错误响应 | - | 通用错误 |

---

## 一、认证模块 (Authentication)

### 1.1 用户登录
```
POST /api/v1/auth/login
```

**请求体**:
```json
{
  "username": "admin",
  "password": "admin123"
}
```

**响应**:
```json
{
  "access_token": "eyJhbGc...",
  "token_type": "bearer"
}
```

---

### 1.2 获取当前用户
```
GET /api/v1/auth/me
```

**请求头**:
```
Authorization: Bearer <token>
```

**响应**:
```json
{
  "id": "uuid",
  "username": "admin",
  "email": "admin@example.com",
  "role": "admin"
}
```

---

### 1.3 用户登出
```
POST /api/v1/auth/logout
```

---

## 二、设备管理模块 (Device Management)

### 2.1 设备注册
```
POST /api/v1/devices/register
```

**请求体**:
```json
{
  "device_id": "FIBO_SC171",
  "device_type": "SC171",
  "version": "1.0.0",
  "managed_intersections": ["I1776002687496"]
}
```

**响应**:
```json
{
  "status": "ok",
  "device_id": "FIBO_SC171",
  "registered_at": "2026-07-24T10:00:00+08:00",
  "device": { ... }
}
```

---

### 2.2 设备心跳
```
POST /api/v1/devices/heartbeat
```

**请求体**:
```json
{
  "device_id": "FIBO_SC171",
  "uptime": 3600,
  "cpu_temp": 45.5,
  "cpu_usage": 25.3,
  "memory_usage": 60.2,
  "disk_usage": 30.1,
  "signal_strength": -65,
  "power_status": "normal",
  "managed_intersections_status": [
    {
      "intersection_id": "I1776002687496",
      "status": "online",
      "detectors": [
        { "id": "D1", "status": "normal" }
      ]
    }
  ]
}
```

**响应**:
```json
{
  "status": "ok",
  "device_id": "FIBO_SC171",
  "timestamp": "2026-07-24T10:00:00+08:00",
  "server_time": "2026-07-24T10:00:00+08:00"
}
```

---

### 2.3 获取设备列表
```
GET /api/v1/devices/list
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| skip | int | 分页偏移 |
| limit | int | 返回数量 (max 500) |
| status | string | 状态筛选 (online/offline/error) |
| device_type | string | 设备类型筛选 |
| intersection_id | string | 路口ID筛选 |
| use_cache | bool | 是否使用缓存 (默认true) |

**响应**:
```json
{
  "total": 10,
  "online_count": 8,
  "offline_count": 2,
  "devices": [
    {
      "id": "FIBO_SC171",
      "device_type": "SC171",
      "status": "online",
      "last_heartbeat": "2026-07-24T10:00:00+08:00",
      "managed_intersections": [...]
    }
  ]
}
```

---

### 2.4 获取设备详情
```
GET /api/v1/devices/{device_id}
```

**响应**: 设备完整信息对象

---

### 2.5 更新设备
```
PUT /api/v1/devices/{device_id}
```

**请求体**:
```json
{
  "name": "设备新名称",
  "location": "新位置",
  "config": { ... }
}
```

---

### 2.6 设备命令相关

#### 创建项目目录查询命令
```
POST /api/v1/devices/{device_id}/commands/project-tree
```

#### 创建项目文件读取命令
```
POST /api/v1/devices/{device_id}/commands/project-file
```

#### 获取命令详情
```
GET /api/v1/devices/{device_id}/commands/{command_id}
```

#### 通用命令创建
```
POST /api/v1/devices/{device_id}/commands
```

#### 设备轮询命令 (设备端调用)
```
GET /api/v1/devices/self/commands
```

#### 命令状态回传 (设备端调用)
```
POST /api/v1/devices/self/commands/{command_id}/ack
```

---

## 三、设备数据模块 (Device Data)

### 3.1 流量数据上报
```
POST /api/v1/device-data/flow-update
```

**请求体**:
```json
{
  "device_id": "FIBO_SC171",
  "intersection_id": "I1776002687496",
  "timestamp": "2026-07-24T10:00:00+08:00",
  "lanes": [
    {
      "lane_id": "L001",
      "direction": "east",
      "vehicle_count": 15,
      "avg_speed": 35.5,
      "congestion_level": 0.3,
      "queue_length": 3
    }
  ]
}
```

---

### 3.2 车牌数据上报
```
POST /api/v1/device-data/plate-upload
```

**请求体**:
```json
{
  "device_id": "FIBO_SC171",
  "intersection_id": "I1776002687496",
  "camera_id": "C001",
  "plate_number": "沪A12345",
  "plate_color": "蓝",
  "vehicle_type": "car",
  "timestamp": "2026-07-24T10:00:00+08:00",
  "image_id": "uuid",
  "confidence": 0.95
}
```

---

### 3.3 事故上报
```
POST /api/v1/device-data/incident-report
```

**请求体**:
```json
{
  "device_id": "FIBO_SC171",
  "intersection_id": "I1776002687496",
  "incident_type": "accident",
  "severity": "medium",
  "latitude": 31.2304,
  "longitude": 121.4737,
  "description": "交通事故",
  "timestamp": "2026-07-24T10:00:00+08:00"
}
```

---

### 3.4 特种车辆上报
```
POST /api/v1/device-data/emergency-vehicle
```

**请求体**:
```json
{
  "device_id": "FIBO_SC171",
  "intersection_id": "I1776002687496",
  "vehicle_type": "ambulance",
  "plate_number": "沪A99999",
  "direction": "north",
  "priority_level": 1,
  "eta_seconds": 120,
  "timestamp": "2026-07-24T10:00:00+08:00"
}
```

---

## 四、车流数据模块 (Traffic)

### 4.1 获取车流数据列表
```
GET /api/v1/traffic/flow
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| intersection_id | string | 路口ID筛选 |
| camera_id | string | 摄像头ID筛选 |
| skip | int | 分页偏移 |
| limit | int | 返回数量 (max 1000) |
| use_cache | bool | 是否使用缓存 |

**响应**:
```json
[
  {
    "id": "uuid",
    "intersection_id": "I1776002687496",
    "camera_id": "C001",
    "timestamp": "2026-07-24T10:00:00+08:00",
    "detection_data": {
      "vehicle_count": 15,
      "avg_speed": 35.5,
      "congestion_level": 0.3
    }
  }
]
```

---

### 4.2 获取道路流量
```
GET /api/v1/traffic/flow/roads/{road_id}
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| start_time | datetime | 开始时间 (ISO 8601) |
| end_time | datetime | 结束时间 |
| hours | int | 最近几小时 (优先级更高) |
| use_cache | bool | 是否使用缓存 |

---

### 4.3 获取聚合统计数据
```
GET /api/v1/traffic/flow/aggregated
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| intersection_id | string | 路口ID (可选) |
| hours | int | 查询时间范围 (小时) |
| start_time | datetime | 开始时间 |
| end_time | datetime | 结束时间 |
| group_by | string | 分组方式: hour/day/hour_of_day |
| use_cache | bool | 是否使用缓存 |
| fill_gaps | bool | 是否补全缺失窗口 |
| fill_gaps_timeseries | bool | 是否补全时间序列 |

**响应**:
```json
{
  "intersection_id": "I1776002687496",
  "period": {
    "start": "2026-07-23T00:00:00+08:00",
    "end": "2026-07-24T00:00:00+08:00"
  },
  "summary": {
    "total_flow": 15000,
    "avg_speed": 38.5,
    "avg_congestion": 0.45
  },
  "time_series": [
    {
      "timestamp": "2026-07-23T00:00:00+08:00",
      "flow": 500,
      "avg_speed": 45.0,
      "congestion": 0.2
    }
  ],
  "recent_data": [
    {
      "timestamp": "2026-07-24T09:55:00+08:00",
      "flow": 45,
      "speed": 35.0,
      "congestion": 0.4
    }
  ]
}
```

---

### 4.4 获取最近车流数据
```
GET /api/v1/traffic/flow/recent
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| intersection_id | string | 路口ID |
| hours | int | 最近几小时 (默认24) |

---

### 4.5 获取所有路口最近车流数据
```
GET /api/v1/traffic/flow/recent-all
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| hours | int | 最近几小时 |
| intersection_id | string | 路口ID筛选 (可选) |

---

## 五、预测模块 (Prediction)

### 5.1 获取车流预测
```
GET /api/v1/predict/traffic
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| intersection_id | string | 路口ID |
| horizon | int | 预测时长 (分钟, 默认15) |

**响应**:
```json
{
  "intersection_id": "I1776002687496",
  "predicted_at": "2026-07-24T10:00:00+08:00",
  "prediction_horizon": 15,
  "predictions": {
    "east": { "flow": 20, "congestion": 0.3 },
    "west": { "flow": 18, "congestion": 0.28 },
    "south": { "flow": 25, "congestion": 0.4 },
    "north": { "flow": 22, "congestion": 0.35 }
  },
  "confidence": 0.85,
  "method": "hybrid"
}
```

---

### 5.2 手动触发预测
```
POST /api/v1/predict/trigger
```

**请求体**:
```json
{
  "intersection_id": "I1776002687496",
  "horizon": 30,
  "force": false
}
```

---

### 5.3 获取预测状态
```
GET /api/v1/predict/status
```

**响应**:
```json
{
  "scheduler_running": true,
  "last_prediction": "2026-07-24T09:45:00+08:00",
  "next_prediction": "2026-07-24T10:00:00+08:00",
  "predictions_today": 96
}
```

---

## 六、信号控制模块 (Signal Control)

### 6.1 获取信号方案列表
```
GET /api/v1/signal/plans
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| intersection_id | string | 路口ID |
| is_active | bool | 是否激活 |

---

### 6.2 获取信号状态
```
GET /api/v1/signal/status/{intersection_id}
```

**响应**:
```json
{
  "intersection_id": "I1776002687496",
  "current_phase": "east_west_green",
  "remaining_time": 25,
  "phases": {
    "east_west_green": { "duration": 60, "remaining": 25 },
    "north_south_green": { "duration": 45, "remaining": 0 }
  },
  "adjustments": [],
  "last_update": "2026-07-24T10:00:00+08:00"
}
```

---

### 6.3 手动调整信号
```
POST /api/v1/signal/adjust
```

**请求体**:
```json
{
  "intersection_id": "I1776002687496",
  "direction": "east",
  "adjust_signal": 1,
  "duration": 30,
  "reason": "manual_override"
}
```

**adjust_signal取值**:
| 值 | 含义 |
|----|------|
| 0 | 保持当前 |
| 1 | 增加时间 |
| 2 | 减少时间 |

---

### 6.4 紧急优先通行
```
POST /api/v1/signal/emergency
```

**请求体**:
```json
{
  "intersection_id": "I1776002687496",
  "vehicle_type": "ambulance",
  "direction": "north",
  "priority_level": 1,
  "eta_seconds": 60
}
```

---

## 七、视频流模块 (Video)

### 7.1 获取流列表
```
GET /api/v1/video/streams
```

**响应**:
```json
{
  "streams": [
    {
      "stream_id": "cam001",
      "camera_id": "C001",
      "intersection_id": "I1776002687496",
      "status": "active",
      "source_url": "rtsp://...",
      "hls_url": "/hls/cam001/playlist.m3u8",
      "ws_url": "/ws/video/cam001"
    }
  ]
}
```

---

### 7.2 获取流地址
```
GET /api/v1/video/stream/{stream_id}
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| protocol | string | 协议: hls/ws/raw |

---

### 7.3 拉取RTSP流
```
POST /api/v1/video/pull
```

**请求体**:
```json
{
  "camera_id": "C001",
  "rtsp_url": "rtsp://192.168.1.100:554/stream",
  "auto_restart": true
}
```

---

### 7.4 WebSocket视频流
```
WebSocket /api/v1/video/ws/{stream_id}
```

**使用方式**: 连接后实时接收视频帧数据

---

## 八、AI模块 (AI Assistant)

### 8.1 自然语言交通查询
```
POST /api/v1/ai/query
```

**请求体**:
```json
{
  "query": "现在哪个路口最堵？",
  "intersection_id": "I1776002687496"
}
```

**支持的查询类型**:
- 交通状态查询: "现在哪个路口最堵？"
- 事故查询: "有哪些事故在处理？"
- 预测查询: "预测一下今晚的交通情况"
- 紧急车辆: "有紧急车辆在附近吗？"
- 综合分析: "分析一下今天的交通状况"

**响应**:
```json
{
  "answer": "根据当前数据...",
  "sources": ["traffic_flow_data", "incidents"],
  "usage": { "tokens": 1234 }
}
```

---

### 8.2 语音查询
```
POST /api/v1/ai/voice-query
```

**请求体**:
```json
{
  "query": "今天交通怎么样"
}
```

---

### 8.3 生成交通分析报告
```
POST /api/v1/ai/report
```

**支持的报告类型**:
- `daily`: 日报（默认昨天）
- `weekly`: 周报
- `monthly`: 月报

**请求体**:
```json
{
  "report_type": "daily",
  "intersection_id": "I1776002687496",
  "start_date": "2026-07-23",
  "end_date": "2026-07-23",
  "include_forecast": true
}
```

---

### 8.4 AI配置
```
GET /api/v1/ai/settings
```

**响应**:
```json
{
  "enabled": true,
  "model": "Qwen3.5-27B",
  "capabilities": [
    "自然语言交通查询",
    "实时交通状态分析",
    "事故影响评估",
    "交通预测查询",
    "拥堵排名分析",
    "日报/周报/月报生成"
  ]
}
```

---

### 8.5 语音合成
```
POST /api/v1/ai/speech
```

**请求体**:
```json
{
  "text": "现在前方路口交通畅通"
}
```

**响应**: 音频二进制流

---

### 8.6 视觉分析
```
POST /api/v1/ai/vision
```

**请求体** (multipart/form-data):
- `image`: 图片文件
- `prompt`: 分析提示（默认"请分析这张交通现场图片"）

---

### 8.7 语音设置
```
GET /api/v1/ai/voice/settings
```

---

## 九、AI Agent模块 (Agent)

### 9.1 发送对话消息
```
POST /api/v1/agent/chat
```

**请求体**:
```json
{
  "message": "帮我分析今天早高峰的车流情况",
  "session_id": "uuid",
  "context": {
    "intersection_id": "I1776002687496",
    "hours": 4
  }
}
```

**响应**:
```json
{
  "session_id": "uuid",
  "message_id": "uuid",
  "content": "根据分析，今天早高峰...",
  "timestamp": "2026-07-24T09:00:00+08:00",
  "suggestions": [...]
}
```

---

### 9.2 获取会话列表
```
GET /api/v1/agent/sessions
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| limit | int | 返回数量 |
| offset | int | 偏移量 |

---

### 9.3 获取会话详情
```
GET /api/v1/agent/sessions/{session_id}
```

**响应**:
```json
{
  "id": "uuid",
  "created_at": "2026-07-24T09:00:00+08:00",
  "messages": [
    {
      "role": "user",
      "content": "帮我分析...",
      "timestamp": "2026-07-24T09:00:00+08:00"
    },
    {
      "role": "assistant",
      "content": "根据分析...",
      "timestamp": "2026-07-24T09:00:01+08:00"
    }
  ]
}
```

---

### 9.4 生成报告
```
POST /api/v1/agent/reports/generate
```

**请求体**:
```json
{
  "report_type": "daily",
  "intersection_id": "I1776002687496",
  "date": "2026-07-23",
  "include_forecast": true
}
```

---

### 9.5 获取报告列表
```
GET /api/v1/agent/reports
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| report_type | string | 报告类型 |
| intersection_id | string | 路口ID |
| start_date | date | 开始日期 |
| end_date | date | 结束日期 |

---

## 十、路口管理模块 (Intersections)

### 10.1 获取路口列表
```
GET /api/v1/intersections/
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| skip | int | 分页偏移 |
| limit | int | 返回数量 |
| intersection_type | string | 路口类型 |

---

### 10.2 获取路口详情
```
GET /api/v1/intersections/{intersection_id}
```

---

### 10.3 创建路口
```
POST /api/v1/intersections/
```

**请求体**:
```json
{
  "intersection_id": "I001",
  "name": "XX路口",
  "latitude": 31.2304,
  "longitude": 121.4737,
  "intersection_type": "standard"
}
```

---

### 10.4 更新路口
```
PUT /api/v1/intersections/{intersection_id}
```

---

### 10.5 删除路口
```
DELETE /api/v1/intersections/{intersection_id}
```

---

## 十一、道路管理模块 (Roads)

### 11.1 获取道路列表
```
GET /api/v1/roads/
```

### 11.2 获取道路详情
```
GET /api/v1/roads/{road_id}
```

### 11.3 创建道路
```
POST /api/v1/roads/
```

### 11.4 更新道路
```
PUT /api/v1/roads/{road_id}
```

---

## 十二、车辆管理模块 (Vehicles)

### 12.1 获取车辆列表
```
GET /api/v1/vehicles/
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| plate_number | string | 车牌号筛选 |
| vehicle_type | string | 车辆类型 |
| skip | int | 分页偏移 |
| limit | int | 返回数量 |

---

### 12.2 获取车辆详情
```
GET /api/v1/vehicles/{vehicle_id}
```

---

### 12.3 获取车辆轨迹
```
GET /api/v1/vehicles/{vehicle_id}/tracks
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| start_time | datetime | 开始时间 |
| end_time | datetime | 结束时间 |

---

## 十三、摄像头管理模块 (Cameras)

### 13.1 获取摄像头列表
```
GET /api/v1/cameras/
```

### 13.2 获取摄像头详情
```
GET /api/v1/cameras/{camera_id}
```

### 13.3 创建摄像头
```
POST /api/v1/cameras/
```

### 13.4 更新摄像头
```
PUT /api/v1/cameras/{camera_id}
```

---

## 十四、仿真器模块 (Simulator)

### 14.1 获取仿真器配置列表
```
GET /api/v1/simulator/configs
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| is_active | bool | 是否激活 |

---

### 14.2 获取仿真器状态
```
GET /api/v1/simulator/status
```

---

### 14.3 启动仿真器
```
POST /api/v1/simulator/start
```

**请求体**:
```json
{
  "config_id": "uuid"
}
```

---

### 14.4 停止仿真器
```
POST /api/v1/simulator/stop
```

---

## 十五、事故模块 (Incidents)

### 15.1 获取事故列表
```
GET /api/v1/incidents/
```

**查询参数**:
| 参数 | 类型 | 说明 |
|------|------|------|
| intersection_id | string | 路口ID |
| status | string | 状态 |
| severity | string | 严重程度 |
| start_time | datetime | 开始时间 |
| end_time | datetime | 结束时间 |

---

### 15.2 获取事故详情
```
GET /api/v1/incidents/{incident_id}
```

---

### 15.3 创建事故
```
POST /api/v1/incidents/
```

---

### 15.4 更新事故状态
```
PUT /api/v1/incidents/{incident_id}
```

---

## 十六、用户管理模块 (Users)

### 16.1 获取用户列表
```
GET /api/v1/users/
```

### 16.2 获取用户详情
```
GET /api/v1/users/{user_id}
```

### 16.3 创建用户
```
POST /api/v1/users/
```

### 16.4 更新用户
```
PUT /api/v1/users/{user_id}
```

---

## 十七、通用错误响应

所有API错误返回以下格式：

```json
{
  "detail": "错误描述信息"
}
```

**常见HTTP状态码**:
| 状态码 | 含义 |
|--------|------|
| 200 | 成功 |
| 201 | 创建成功 |
| 400 | 请求参数错误 |
| 401 | 未认证 |
| 403 | 权限不足 |
| 404 | 资源不存在 |
| 422 | 请求体验证失败 |
| 500 | 服务器内部错误 |

---

## 十七、公共请求头

| 头名称 | 说明 |
|--------|------|
| Authorization | Bearer Token认证 |
| Content-Type | application/json |
| Accept | application/json |
