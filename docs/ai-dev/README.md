# 智能交通管理系统 - AI开发文档索引

**文档版本**: 1.0  
**更新日期**: 2026-07-24

---

## 📚 文档导航

本目录包含智能交通管理系统的完整AI开发文档，按以下顺序阅读可以获得最佳理解：

### 1️⃣ [PROJECT_OVERVIEW.md](./PROJECT_OVERVIEW.md)
**项目概述** - 5分钟快速了解项目

- 项目组成（后端 + 前端）
- 核心功能模块
- 技术架构图
- 关键文件位置
- 数据流向
- 依赖技术

**适合人群**: 首次接触项目、AI助手快速建立认知

---

### 2️⃣ [ARCHITECTURE.md](./ARCHITECTURE.md)
**系统架构详解** - 深入了解系统设计

- 分层架构
- 后端模块详解
- 前端架构
- 数据流架构
- 通信模式（HTTP轮询、MQTT已废弃）
- 部署架构
- 缓存架构
- 安全架构
- 扩展点

**适合人群**: 架构师、技术负责人

---

### 3️⃣ [API_REFERENCE.md](./API_REFERENCE.md)
**API参考手册** - 完整API端点文档

包含以下模块:
- 认证模块 (`/auth`)
- 设备管理 (`/devices`)
- 设备数据 (`/device-data`)
- 车流数据 (`/traffic`)
- 预测 (`/predict`)
- 信号控制 (`/signal`)
- 视频流 (`/video`)
- AI Agent (`/agent`)
- 路口管理 (`/intersections`)
- 道路管理 (`/roads`)
- 车辆管理 (`/vehicles`)
- 摄像头管理 (`/cameras`)
- 仿真器 (`/simulator`)
- 事故 (`/incidents`)
- 用户管理 (`/users`)

**适合人群**: 前端开发、后端集成、AI开发

---

### 4️⃣ [DATA_MODELS.md](./DATA_MODELS.md)
**数据模型参考** - 数据库结构说明

- 数据库概述
- 核心数据模型（20+张表）
- Schema模型（Pydantic）
- Redis缓存结构
- 索引设计
- 数据流向图
- 数据保留策略

**适合人群**: 后端开发、数据库设计

---

### 5️⃣ [FRONTEND_STRUCTURE.md](./FRONTEND_STRUCTURE.md)
**前端结构详解** - 前端代码完整解析

- 技术栈
- 项目结构
- API调用层详解
- 路由配置
- 核心页面（TrafficMonitor.vue, MonitorVideo.vue, TrafficAgent.vue）
- 路由权限控制
- 组件使用示例
- 状态管理（Pinia）

**适合人群**: 前端开发

---

### 6️⃣ [SERVICES.md](./SERVICES.md)
**服务层详解** - 后端服务完整说明

- 服务层概述
- 服务目录结构
- 核心服务详解
  - 预测调度器
  - 混合预测服务
  - 信号决策服务
  - RTSP代理服务
  - 设备通信服务
  - 流量缓存服务
  - 流量数据补全
  - 仿真器服务
  - 命令系统
  - 缓存管理
  - 告警通知
  - LLM服务
  - 道路拥堵计算
- Agent服务
- 服务调用关系
- 服务初始化顺序
- 配置参考

**适合人群**: 后端开发

---

### 7️⃣ [DEVELOPMENT_GUIDE.md](./DEVELOPMENT_GUIDE.md)
**开发指南** - 新功能开发完整流程

- 项目启动指南
- 新增API端点流程（完整代码示例）
- 新增前端页面流程（完整代码示例）
- 新增服务流程
- 数据库迁移流程
- 测试流程
- 调试技巧
- 常见问题解决
- 代码规范
- 文件速查表

**适合人群**: 所有开发者、AI助手

---

## 🎯 快速参考

### AI开发快速启动

```bash
# 1. 启动后端
cd /root/backend && docker-compose up -d

# 2. 启动前端
cd /root/newFront && npm run dev

# 3. 启动模拟器
cd /root/backend/device-simulator && python simulator.py
```

### 新增API端点（5步）

1. 创建 `app/api/api_v1/endpoints/{name}.py`
2. 创建 `app/models/{name}.py`
3. 创建 `app/schemas/{name}.py`
4. 创建 `app/crud/{name}.py`
5. 在 `app/api/api_v1/api.py` 注册路由

详细代码示例见 [DEVELOPMENT_GUIDE.md](./DEVELOPMENT_GUIDE.md)

### 新增前端页面（3步）

1. 创建 `src/views/admin/{Name}.vue`
2. 创建 `src/api/{name}.js`
3. 在 `src/router/asyncRoutes.js` 添加路由

详细代码示例见 [DEVELOPMENT_GUIDE.md](./DEVELOPMENT_GUIDE.md)

---

## 📋 关键约定

### 命名规范

| 类型 | 后端 | 前端 |
|------|------|------|
| 类 | PascalCase | PascalCase |
| 函数/方法 | snake_case | camelCase |
| 变量 | snake_case | camelCase |
| 常量 | UPPER_SNAKE | UPPER_SNAKE |
| 文件 | snake_case.py | PascalCase.vue |

### API路径

- 基础前缀: `/api/v1`
- 使用复数名词: `/devices`, `/intersections`
- 使用连字符: `/device-data`, `/emergency-vehicles`

### 数据库表

- 使用复数名词: `devices`, `intersections`
- 关联表用单数+下划线: `device_intersections`

---

## ⚠️ 注意事项

### 已废弃功能

1. **MQTT通信**: 2026-07-20已废弃，改用HTTP轮询模式
   - 详见: `/root/backend/docs/MQTT_CLEANUP_PLAN_20260720.md`
   - 设备通信模式配置: `DEVICE_COMMUNICATION_MODE = "http"`

2. **两套流量上报路径**:
   - `POST /flow/report` (写缓存)
   - `POST /device-data/flow-update` (写数据库)
   - 建议统一为后者

3. **device.py 重复路由**:
   - 第305行和第376行都定义了 `GET /devices/self/intersections`
   - FastAPI用后者覆盖前者

### 当前最佳实践

1. **新增API时** - 直接在 `api_v1/endpoints/` 添加，并在 `api.py` 注册
2. **新增前端页面时** - 使用 `Element Plus` 组件，保持风格统一
3. **使用时间** - 统一使用 `beijing_now()` 函数（Asia/Shanghai时区）
4. **缓存使用** - 短TTL（30-60秒），主动失效
5. **错误处理** - 统一使用FastAPI的 `HTTPException`

---

## 📞 联系方式

- 项目维护: SC171开发团队
- 文档地址: `/root/backend/docs/ai-dev/`
- 问题反馈: 通过GitLab Issue或钉钉群

---

**最后更新**: 2026-07-24  
**文档版本**: 1.0