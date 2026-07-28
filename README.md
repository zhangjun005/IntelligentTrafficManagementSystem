# IntelligentTrafficManagementSystem

zj - WUT AIBD & WUT SAI

智慧交通管理系统 (Intelligent Transportation Management System)

一个基于 Vue 3 + FastAPI 的智能交通管理平台，支持交通态势监控、视频流管理、AI 智能分析、设备控制等功能。

该项目有多个配套的开发板组合使用，不同开发板sdk不同，故开发板代码不列于此处；但有数据模拟器可以参考开发板通信实现

上传代码仅作保存，不保证可以一键运行

## 📁 项目结构

```
IntelligentTrafficManagementSystem/
├── backend/              # FastAPI 后端服务
│   ├── app/             # 主应用代码
│   ├── device-simulator/  # 设备模拟器
│   ├── rtsp-proxy/      # RTSP 代理服务
│   ├── requirements.txt # Python 依赖
│   └── Dockerfile
├── frontend/             # Vue 3 前端应用
│   ├── src/             # 源代码
│   ├── package.json      # Node.js 依赖
│   └── Dockerfile
├── video-streamer/       # 视频流推送服务
│   └── Dockerfile
├── docs/                 # 技术文档
│   └── ai-dev/          # AI 开发文档
└── docker-compose.yml    # 容器编排
```

## 🚀 快速开始

### 环境要求

- Docker & Docker Compose
- Node.js 18+ (开发前端)
- Python 3.10+ (开发后端)
- PostgreSQL 15+
- Redis 7+

### 方式一：Docker Compose 启动（推荐）

```bash
# 克隆仓库
git clone https://github.com/zhangjun005/IntelligentTrafficManagementSystem.git
cd IntelligentTrafficManagementSystem

# 启动所有服务
docker-compose up -d

# 查看服务状态
docker-compose ps
```

服务地址：
- 前端：http://localhost:3000
- 后端 API：http://localhost:8000
- API 文档：http://localhost:8000/docs
- MediaMTX 流媒体：http://localhost:8890

### 方式二：本地开发

#### 1. 启动数据库

```bash
# 使用 Docker 启动数据库
docker run -d \
  --name itsm-postgres \
  -e POSTGRES_DB=itsm \
  -e POSTGRES_USER=itsm \
  -e POSTGRES_PASSWORD=itsm123 \
  -p 5432:5432 \
  postgres:15

docker run -d \
  --name itsm-redis \
  -p 6379:6379 \
  redis:7
```

#### 2. 启动后端

```bash
cd backend

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 初始化数据库
python init_db.py

# 启动服务
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 3. 启动前端

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev
```

## 🛠️ 技术栈

### 后端
- **框架**: FastAPI 0.104
- **数据库**: PostgreSQL + SQLAlchemy 2.0 (异步)
- **缓存**: Redis
- **AI**: OpenAI SDK (兼容 Qwen)
- **ML**: scikit-learn (交通预测)
- **定时任务**: APScheduler

### 前端
- **框架**: Vue 3.2
- **构建**: Vite 4.0
- **UI**: Element Plus 2.2
- **状态**: Pinia 2.0
- **图表**: ECharts 5.4
- **视频**: hls.js, flv.js

### 基础设施
- **容器化**: Docker & Docker Compose
- **流媒体**: MediaMTX
- **反向代理**: Nginx

## 📖 文档

- [项目总览](./docs/ai-dev/PROJECT_OVERVIEW.md)
- [架构设计](./docs/ai-dev/ARCHITECTURE.md)
- [API 参考](./docs/ai-dev/API_REFERENCE.md)
- [数据模型](./docs/ai-dev/DATA_MODELS.md)
- [服务详解](./docs/ai-dev/SERVICES.md)
- [前端结构](./docs/ai-dev/FRONTEND_STRUCTURE.md)
- [开发指南](./docs/ai-dev/DEVELOPMENT_GUIDE.md)

## 🔧 开发指南

### 添加新的 API 端点

1. 在 `backend/app/api/api_v1/endpoints/` 创建或修改路由文件
2. 定义 Pydantic Schema
3. 使用 CRUD 工具类操作数据库
4. 更新 API 文档

### 添加新的前端页面

1. 在 `frontend/src/views/` 创建页面组件
2. 在 `frontend/src/router/` 添加路由配置
3. 在菜单中添加入口

## 📝 License

MIT License
