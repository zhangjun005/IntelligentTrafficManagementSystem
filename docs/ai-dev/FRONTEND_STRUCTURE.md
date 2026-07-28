# 智能交通管理系统 - 前端结构详解

**文档版本**: 1.0  
**更新日期**: 2026-07-24

---

## 一、技术栈

| 技术 | 版本 | 用途 |
|------|------|------|
| Vue | 3.2.45 | 核心框架 |
| Vite | 4.0 | 构建工具 |
| Element Plus | 2.2.0 | UI组件库 |
| Pinia | 2.0 | 状态管理 |
| Vue Router | 4.0 | 路由管理 |
| Axios | 1.2.0 | HTTP客户端 |
| ECharts | 5.4.0 | 图表库 |
| DataV | 1.10.0 | 数据可视化 |
| flv.js | 1.5.0 | FLV视频流 |
| hls.js | 1.6.15 | HLS视频流 |

---

## 二、项目结构

```
newFront/
├── src/
│   ├── main.js                 # Vue应用入口
│   ├── App.vue                 # 根组件
│   ├── permission.js           # 路由权限控制
│   │
│   ├── api/                    # API调用层
│   │   ├── api.js              # Axios配置和拦截器
│   │   ├── device.js           # 设备管理API
│   │   ├── traffic.js          # 车流数据API
│   │   ├── agent.js           # AI Agent API
│   │   ├── signal.js          # 信号控制API
│   │   ├── user.js            # 用户API
│   │   ├── deviceOps.js       # 设备运维API
│   │   ├── intersectionSource.js # 数据源API
│   │   └── simulator.js       # 仿真器API
│   │
│   ├── router/                 # 路由配置
│   │   ├── index.js           # 路由主文件
│   │   └── asyncRoutes.js     # 动态路由(菜单)
│   │
│   ├── views/                  # 页面视图
│   │   ├── Admin.vue          # 管理后台主布局
│   │   ├── Screen.vue         # 指挥中心大屏
│   │   ├── Login.vue          # 登录页
│   │   ├── RootRedirect.vue   # 根路径重定向
│   │   │
│   │   ├── dashboard/         # 首页
│   │   │   └── index.vue
│   │   │
│   │   ├── admin/            # 管理功能页
│   │   │   ├── DeviceOps.vue       # 设备管理
│   │   │   ├── RoadManage.vue      # 路段管理
│   │   │   ├── VehicleManage.vue   # 车辆管理
│   │   │   ├── MonitorManage.vue   # 监控管理
│   │   │   ├── MonitorVideo.vue    # 监控视频
│   │   │   │
│   │   │   ├── traffic/           # 车流相关页面
│   │   │   │   ├── TrafficMonitor.vue    # 车流监控
│   │   │   │   ├── SignalControl.vue     # 信号控制
│   │   │   │   ├── TrafficAgent.vue      # AI智能体
│   │   │   │   ├── ReportManagement.vue  # 报告管理
│   │   │   │   └── RoadAnalysis.vue     # 道路分析
│   │   │   │
│   │   │   └── live/               # 现场演示
│   │   │       └── LiveDemo.vue
│   │   │
│   │   ├── mobile/            # 移动端页面
│   │   │   ├── MobileLayout.vue
│   │   │   ├── MobileLogin.vue
│   │   │   ├── MobileDashboard.vue
│   │   │   ├── MobileAlerts.vue
│   │   │   ├── MobileControl.vue
│   │   │   ├── MobileSettings.vue
│   │   │   └── roleViews/          # 角色专属视图
│   │   │       ├── CoordinatorDashboard.vue
│   │   │       ├── OperatorPanel.vue
│   │   │       └── ViewerReport.vue
│   │   │
│   │   └── error-page/        # 错误页面
│   │       └── 404.vue
│   │
│   ├── components/            # 公共组件
│   │   ├── Sidebar/           # 侧边栏（含菜单递归）
│   │   ├── Breadcrumb/        # 面包屑导航
│   │   ├── TagsView/          # 多页签导航
│   │   ├── Hamburger/         # 折叠按钮
│   │   ├── HeaderSearch/      # 顶部搜索
│   │   ├── Screenfull/        # 全屏组件
│   │   ├── BackToTop/         # 返回顶部
│   │   ├── scale-screen/      # 大屏自适应缩放
│   │   ├── Upload/            # 文件上传
│   │   ├── Charts/            # ECharts图表组件
│   │   ├── video/             # 视频播放器 (LiveStreamPlayer等)
│   │   ├── AIAssistant/       # AI助手浮动面板
│   │   ├── AgentChat/         # AI Agent对话组件
│   │   ├── AgentToolCards/    # Agent工具结果卡片
│   │   ├── AlertSummaryCard.vue   # 告警摘要卡
│   │   ├── DeviceStatusCard.vue   # 设备状态卡
│   │   ├── EdgeCloudTimeline.vue  # 云边协同时间轴
│   │   ├── IntersectionAnchor.vue # 路口锚点
│   │   ├── Map3D.vue              # 3D路口可视化（Three.js）
│   │   ├── MapView.vue            # 2D地图视图
│   │   ├── ObservationCard.vue    # 观测卡
│   │   └── AppMain.vue            # 主内容区
│   │   ├── VideoPlayer.vue   # 视频播放器
│   │   ├── FlowChart.vue     # 流量图表
│   │   ├── SignalPanel.vue   # 信号面板
│   │   └── ...
│   │
│   ├── composables/           # 组合式函数
│   │   ├── useVideo.js       # 视频播放
│   │   ├── useTraffic.js     # 车流数据
│   │   └── useSignal.js      # 信号控制
│   │
│   ├── directives/           # 自定义指令
│   │   └── permission.js     # 权限指令
│   │
│   ├── utils/                # 工具函数
│   │   ├── api.js           # Axios实例
│   │   ├── format.js        # 格式化工具
│   │   ├── validate.js      # 验证工具
│   │   └── ...
│   │
│   ├── assets/              # 静态资源
│   │   ├── images/
│   │   └── styles/
│   │
│   └── stores/              # Pinia状态库
│       ├── user.js          # 用户状态（token/roles/avatar）
│       ├── app.js           # 应用状态（侧边栏、设备类型）
│       ├── permission.js    # 权限路由生成
│       ├── videoStore.js    # 视频流状态管理（HLS播放器池）
│       ├── tagsView.js      # 多页签导航状态
│       └── mobileRole.js    # 移动端角色数据
│
├── public/                  # 公共静态资源
├── package.json
├── vite.config.js          # Vite配置
└── nginx.conf              # Nginx配置
```

---

## 三、API调用层详解

### 3.1 Axios配置 (api.js)

```javascript
// src/utils/api.js
import axios from 'axios'

const service = axios.create({
  baseURL: '/api/v1',  // API基础路径
  timeout: 30000       // 请求超时30秒
})

// 请求拦截器 - 添加Token
service.interceptors.request.use(config => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers['Authorization'] = 'Bearer ' + token
  }
  return config
})

// 响应拦截器 - 处理错误
service.interceptors.response.use(
  response => response.data,
  error => {
    console.error('API Error:', error)
    return Promise.reject(error)
  }
)

export default service
```

### 3.2 设备API (device.js)

```javascript
// src/api/device.js
import api from '@/utils/api'

// 设备列表
export function getDeviceList(params) {
  return api.get('/devices/list', { params })
}

// 设备详情
export function getDevice(deviceId) {
  return api.get(`/devices/${deviceId}`)
}

// 设备注册
export function registerDevice(data) {
  return api.post('/devices/register', data)
}

// 设备心跳
export function deviceHeartbeat(data) {
  return api.post('/devices/heartbeat', data)
}

// 创建设备命令
export function createDeviceCommand(deviceId, command, params) {
  return api.post(`/devices/${deviceId}/commands`, {
    device_id: deviceId,
    command,
    params,
    priority: 8,
    expired_seconds: 300
  })
}

// 项目目录查询
export function createProjectTreeCommand(deviceId, data) {
  return api.post(`/devices/${deviceId}/commands/project-tree`, data)
}

// 项目文件读取
export function createProjectFileCommand(deviceId, data) {
  return api.post(`/devices/${deviceId}/commands/project-file`, data)
}
```

### 3.3 车流API (traffic.js)

```javascript
// src/api/traffic.js
import api from '@/utils/api'

// 获取车流数据列表
export function getTrafficFlows(params) {
  return api.get('/traffic/flow', { params })
}

// 获取最近车流数据
export function getRecentTrafficFlow(intersectionId, hours = 24) {
  return api.get('/traffic/flow/recent', {
    params: { intersection_id: intersectionId, hours }
  })
}

// 获取聚合统计数据
export function getAggregatedTrafficStats(params) {
  return api.get('/traffic/flow/aggregated', {
    params: {
      intersection_id: params.intersection_id || null,
      hours: params.hours || null,
      group_by: params.group_by || 'hour',
      use_cache: params.use_cache !== false,
      fill_gaps: params.fill_gaps || false
    }
  })
}

// 获取路口列表
export function getIntersections(params) {
  return api.get('/intersections/', { params })
}

// 获取车流预测
export function getTrafficPrediction(intersectionId, horizon = 15) {
  return api.get('/predict/traffic', {
    params: { intersection_id: intersectionId, horizon }
  })
}

// 获取仿真器配置
export function getSimulatorConfigs(params) {
  return api.get('/simulator/configs', { params })
}
```

### 3.4 Agent API (agent.js)

```javascript
// src/api/agent.js
import api from '@/utils/api'

// 发送对话消息
export function sendAgentMessage(data) {
  return api.post('/agent/chat', data)
}

// 获取会话列表
export function getAgentSessions(params) {
  return api.get('/agent/sessions', { params })
}

// 获取会话详情
export function getAgentSession(sessionId) {
  return api.get(`/agent/sessions/${sessionId}`)
}

// 生成报告
export function generateAgentReport(data) {
  return api.post('/agent/reports/generate', data)
}

// 获取报告列表
export function getAgentReports(params) {
  return api.get('/agent/reports', { params })
}

// 获取报告详情
export function getAgentReport(reportId) {
  return api.get(`/agent/reports/${reportId}`)
}
```

---

## 四、路由配置

### 4.1 常驻路由 (constantRoutes)

```javascript
// src/router/index.js
export const constantRoutes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    hidden: true,
    meta: { title: '登录' }
  },
  {
    path: '/screen',
    name: 'Screen',
    component: () => import('@/views/Screen.vue'),
    meta: { title: '指挥中心', sidebar: true, icon: 'Monitor' }
  },
  {
    path: '/m/login',
    name: 'MobileLogin',
    component: () => import('@/views/mobile/MobileLogin.vue'),
    hidden: true
  },
  // ...移动端路由
  {
    path: '/:pathMatch(.*)*',
    redirect: '/404',
    hidden: true
  }
]
```

### 4.2 动态路由 (asyncRoutes)

```javascript
// src/router/asyncRoutes.js
export const asyncRoutes = [
  {
    path: '/admin',
    component: () => import('@/views/Admin.vue'),
    name: 'Admin',
    meta: { title: 'Admin', icon: 'Setting' },
    redirect: '/admin/dashboard',
    children: [
      // 态势总览
      {
        path: '',
        name: 'SituationSection',
        meta: { title: '态势总览', section: true },
        children: [
          {
            path: 'dashboard',
            name: 'Dashboard',
            component: () => import('@/views/dashboard/index.vue'),
            meta: { title: '首页', icon: 'Odometer' }
          }
        ]
      },
      // 车流相关
      {
        path: 'traffic',
        name: 'Traffic',
        component: () => import('@/views/admin/traffic/TrafficMonitor.vue'),
        meta: { title: '车流监控', icon: 'Van' }
      },
      {
        path: 'traffic/signal',
        name: 'SignalControl',
        component: () => import('@/views/admin/traffic/SignalControl.vue'),
        meta: { title: '信号控制', icon: 'Guide' }
      },
      // ...
    ]
  }
]
```

---

## 五、核心页面详解

### 5.1 管理后台主布局 (Admin.vue)

```vue
<template>
  <el-container class="admin-container">
    <!-- 侧边栏 -->
    <el-aside :width="isCollapse ? '64px' : '200px'">
      <sidebar :collapse="isCollapse" />
    </el-aside>
    
    <el-container>
      <!-- 顶部导航 -->
      <el-header>
        <navbar @toggle-sidebar="isCollapse = !isCollapse" />
      </el-header>
      
      <!-- 主内容区 -->
      <el-main>
        <router-view v-slot="{ Component }">
          <keep-alive>
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { ref } from 'vue'
import Sidebar from './components/Sidebar.vue'
import Navbar from './components/Navbar.vue'

const isCollapse = ref(false)
</script>
```

### 5.2 车流监控页面 (TrafficMonitor.vue)

```vue
<template>
  <div class="traffic-monitor">
    <!-- 筛选栏 -->
    <el-card class="filter-card">
      <el-form :inline="true" :model="filters">
        <el-form-item label="路口">
          <el-select v-model="filters.intersectionId" placeholder="选择路口">
            <el-option
              v-for="item in intersections"
              :key="item.id"
              :label="item.name"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="时间范围">
          <el-select v-model="filters.hours">
            <el-option :value="1" label="最近1小时" />
            <el-option :value="24" label="最近24小时" />
            <el-option :value="168" label="最近7天" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="fetchData">查询</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 图表区域 -->
    <el-row :gutter="20">
      <el-col :span="12">
        <el-card>
          <template #header>
            <span>车流量趋势</span>
          </template>
          <div ref="flowChartRef" style="height: 300px"></div>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card>
          <template #header>
            <span>拥堵指数</span>
          </template>
          <div ref="congestionChartRef" style="height: 300px"></div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 实时数据表格 -->
    <el-card class="table-card">
      <template #header>
        <span>实时数据</span>
      </template>
      <el-table :data="tableData" stripe>
        <el-table-column prop="timestamp" label="时间" width="180" />
        <el-table-column prop="intersectionId" label="路口" width="120" />
        <el-table-column prop="flow" label="车流量" width="100" />
        <el-table-column prop="avgSpeed" label="平均速度" width="100" />
        <el-table-column prop="congestion" label="拥堵指数" width="100" />
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import * as echarts from 'echarts'
import { getAggregatedTrafficStats, getIntersections } from '@/api/traffic'

const filters = ref({
  intersectionId: null,
  hours: 24
})

const intersections = ref([])
const tableData = ref([])
const flowChartRef = ref(null)
let flowChart = null

onMounted(async () => {
  // 获取路口列表
  const { data } = await getIntersections()
  intersections.value = data

  // 初始化图表
  flowChart = echarts.init(flowChartRef.value)
  
  // 获取数据
  await fetchData()
  
  // 定时刷新
  startAutoRefresh()
})

async function fetchData() {
  const { data } = await getAggregatedTrafficStats({
    intersection_id: filters.value.intersectionId,
    hours: filters.value.hours,
    group_by: 'hour'
  })
  
  updateChart(data)
  tableData.value = data.recent_data || []
}

function updateChart(data) {
  const option = {
    xAxis: {
      type: 'category',
      data: data.time_series?.map(item => item.timestamp)
    },
    yAxis: { type: 'value' },
    series: [{
      data: data.time_series?.map(item => item.flow),
      type: 'line',
      smooth: true
    }]
  }
  flowChart.setOption(option)
}

let refreshTimer = null
function startAutoRefresh() {
  refreshTimer = setInterval(fetchData, 30000) // 30秒刷新
}

onUnmounted(() => {
  clearInterval(refreshTimer)
  flowChart?.dispose()
})
</script>
```

### 5.3 视频监控页面 (MonitorVideo.vue)

```vue
<template>
  <div class="monitor-video">
    <el-row :gutter="20">
      <el-col
        v-for="camera in cameras"
        :key="camera.id"
        :span="8"
      >
        <el-card class="video-card">
          <template #header>
            <span>{{ camera.name }}</span>
            <el-tag :type="camera.status === 'online' ? 'success' : 'danger'">
              {{ camera.status }}
            </el-tag>
          </template>
          <div class="video-container">
            <VideoPlayer
              :url="camera.hlsUrl"
              :stream-id="camera.id"
              autoplay
            />
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import VideoPlayer from '@/components/VideoPlayer.vue'
import { getVideoStreams } from '@/api/video'

const cameras = ref([])

onMounted(async () => {
  const { data } = await getVideoStreams()
  cameras.value = data.streams
})
</script>
```

### 5.4 AI智能体页面 (TrafficAgent.vue)

```vue
<template>
  <div class="traffic-agent">
    <el-card class="chat-container">
      <template #header>
        <span>AI 交通助手</span>
        <el-button size="small" @click="clearChat">清空对话</el-button>
      </template>
      
      <!-- 消息列表 -->
      <div class="message-list" ref="messageListRef">
        <div
          v-for="msg in messages"
          :key="msg.id"
          :class="['message', msg.role]"
        >
          <div class="message-avatar">
            <el-avatar :icon="msg.role === 'user' ? 'User' : 'ChatDotRound'" />
          </div>
          <div class="message-content">
            <div class="message-text">{{ msg.content }}</div>
            <div class="message-time">{{ msg.timestamp }}</div>
          </div>
        </div>
      </div>
      
      <!-- 输入区域 -->
      <div class="input-area">
        <el-input
          v-model="inputText"
          type="textarea"
          :rows="2"
          placeholder="输入您的问题..."
          @keyup.enter.ctrl="sendMessage"
        />
        <el-button type="primary" @click="sendMessage" :loading="sending">
          发送
        </el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, nextTick } from 'vue'
import { sendAgentMessage } from '@/api/agent'

const messages = ref([])
const inputText = ref('')
const sending = ref(false)
const messageListRef = ref(null)

async function sendMessage() {
  if (!inputText.value.trim() || sending.value) return
  
  const userMessage = {
    id: Date.now(),
    role: 'user',
    content: inputText.value,
    timestamp: new Date().toLocaleString()
  }
  messages.value.push(userMessage)
  inputText.value = ''
  
  sending.value = true
  await scrollToBottom()
  
  try {
    const { data } = await sendAgentMessage({
      message: userMessage.content,
      session_id: currentSessionId
    })
    
    const assistantMessage = {
      id: Date.now() + 1,
      role: 'assistant',
      content: data.content,
      timestamp: data.timestamp
    }
    messages.value.push(assistantMessage)
  } catch (error) {
    console.error('发送消息失败:', error)
  } finally {
    sending.value = false
    await scrollToBottom()
  }
}

function clearChat() {
  messages.value = []
}
</script>
```

---

## 六、路由权限控制

```javascript
// src/permission.js
import router from './router'
import { getToken } from '@/utils/auth'

const whiteList = ['/login', '/m/login', '/screen']

export function setupPermissionGuard(router) {
  router.beforeEach(async (to, from, next) => {
    const hasToken = getToken()
    
    if (hasToken) {
      if (to.path === '/login') {
        next({ path: '/' })
      } else {
        // 检查用户权限
        next()
      }
    } else {
      if (whiteList.includes(to.path)) {
        next()
      } else {
        next(`/login?redirect=${to.path}`)
      }
    }
  })
}
```

---

## 七、组件使用示例

### 7.1 视频播放器组件

```vue
<template>
  <div class="video-player">
    <video ref="videoRef" controls></video>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch } from 'vue'
import Hls from 'hls.js'
import Flv from 'flv.js'

const props = defineProps({
  url: String,
  type: {
    type: String,
    default: 'auto' // auto, hls, flv
  }
})

const videoRef = ref(null)
let hlsPlayer = null
let flvPlayer = null

watch(() => props.url, (newUrl) => {
  if (newUrl) {
    loadStream(newUrl)
  }
})

function loadStream(url) {
  destroyPlayers()
  
  if (url.endsWith('.m3u8') || props.type === 'hls') {
    if (Hls.isSupported()) {
      hlsPlayer = new Hls()
      hlsPlayer.loadSource(url)
      hlsPlayer.attachMedia(videoRef.value)
    }
  } else if (url.endsWith('.flv') || props.type === 'flv') {
    if (flvjs.isSupported()) {
      flvPlayer = flvjs.createPlayer({ url })
      flvPlayer.attachMediaElement(videoRef.value)
      flvPlayer.load()
    }
  } else {
    videoRef.value.src = url
  }
}

function destroyPlayers() {
  hlsPlayer?.destroy()
  flvPlayer?.destroy()
}

onUnmounted(destroyPlayers)
</script>
```

---

## 八、常用工具函数

```javascript
// src/utils/format.js
export function formatTime(timestamp) {
  const date = new Date(timestamp)
  return date.toLocaleString('zh-CN')
}

export function formatDuration(seconds) {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = seconds % 60
  return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`
}

export function formatCongestion(level) {
  if (level < 0.3) return '畅通'
  if (level < 0.5) return '基本畅通'
  if (level < 0.7) return '轻度拥堵'
  if (level < 0.85) return '中度拥堵'
  return '严重拥堵'
}
```

---

## 九、状态管理 (Pinia)

```javascript
// src/stores/user.js
import { defineStore } from 'pinia'
import { getToken, setToken, removeToken } from '@/utils/auth'
import { getUserInfo, login, logout } from '@/api/user'

export const useUserStore = defineStore('user', {
  state: () => ({
    token: getToken(),
    userInfo: null
  }),
  
  actions: {
    async login(userInfo) {
      const { data } = await login(userInfo)
      this.token = data.access_token
      setToken(data.access_token)
    },
    
    async getUserInfo() {
      const { data } = await getUserInfo()
      this.userInfo = data
      return data
    },
    
    async logout() {
      await logout()
      this.token = ''
      this.userInfo = null
      removeToken()
    }
  }
})
```
