<template>
  <div class="operator-panel">
    <!-- 角色头部信息 -->
    <div class="role-header">
      <div class="role-badge">
        <span class="role-icon">🎛️</span>
        <span class="role-label">操作员</span>
      </div>
      <div class="header-stats">
        <div class="stat-item">
          <span class="stat-value">8</span>
          <span class="stat-label">在线设备</span>
        </div>
        <div class="stat-item">
          <span class="stat-value">3</span>
          <span class="stat-label">运行中预案</span>
        </div>
      </div>
    </div>

    <!-- 信号灯控制区域 -->
    <div class="section">
      <div class="section-header">
        <h3>信号灯控制</h3>
        <span class="status-badge online">🟢 在线</span>
      </div>
      <div class="signal-grid">
        <div class="signal-card" v-for="signal in signals" :key="signal.id">
          <div class="signal-name">{{ signal.name }}</div>
          <div class="signal-status" :class="signal.status">
            <div class="status-indicator"></div>
            <span>{{ getStatusText(signal.status) }}</span>
          </div>
          <div class="signal-controls">
            <button class="control-btn green" @click="setSignalMode(signal.id, 'green')">绿灯</button>
            <button class="control-btn yellow" @click="setSignalMode(signal.id, 'yellow')">黄灯</button>
            <button class="control-btn red" @click="setSignalMode(signal.id, 'red')">红灯</button>
          </div>
        </div>
      </div>
    </div>

    <!-- 设备状态监控 -->
    <div class="section">
      <div class="section-header">
        <h3>设备状态</h3>
        <span class="refresh-btn" @click="refreshDevices">🔄 刷新</span>
      </div>
      <div class="device-list">
        <div class="device-item" v-for="device in devices" :key="device.id">
          <div class="device-icon">{{ device.icon }}</div>
          <div class="device-info">
            <div class="device-name">{{ device.name }}</div>
            <div class="device-location">📍 {{ device.location }}</div>
          </div>
          <div class="device-status" :class="device.status">
            <span class="status-dot"></span>
            <span>{{ getDeviceStatusText(device.status) }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 预案执行区域 -->
    <div class="section">
      <div class="section-header">
        <h3>应急预案</h3>
        <span class="more-btn">全部预案 →</span>
      </div>
      <div class="plan-list">
        <div class="plan-item" v-for="plan in plans" :key="plan.id">
          <div class="plan-header">
            <span class="plan-icon">{{ plan.icon }}</span>
            <span class="plan-name">{{ plan.name }}</span>
            <span class="plan-badge" :class="plan.level">{{ plan.levelText }}</span>
          </div>
          <div class="plan-desc">{{ plan.description }}</div>
          <button class="execute-btn" :disabled="plan.executing">
            {{ plan.executing ? '执行中...' : '执行预案' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 紧急干预区域 -->
    <div class="section emergency-section">
      <div class="section-header">
        <h3>🆘 紧急干预</h3>
      </div>
      <div class="emergency-actions">
        <button class="emergency-btn">
          <span class="btn-icon">🚨</span>
          <span class="btn-text">全红控制</span>
        </button>
        <button class="emergency-btn">
          <span class="btn-icon">⏸️</span>
          <span class="btn-text">全部暂停</span>
        </button>
        <button class="emergency-btn">
          <span class="btn-icon">📢</span>
          <span class="btn-text">广播通知</span>
        </button>
      </div>
      <div class="emergency-note">
        ⚠️ 紧急干预将覆盖所有自动控制，请谨慎操作
      </div>
    </div>
  </div>
</template>

<script>
import { ref } from 'vue'

export default {
  name: 'OperatorPanel',
  setup() {
    // 信号灯控制
    const signals = ref([
      {
        id: 1,
        name: '人民路-建设路',
        status: 'green',
        statusText: '绿灯运行'
      },
      {
        id: 2,
        name: '解放路-中山路',
        status: 'yellow',
        statusText: '黄灯预警'
      },
      {
        id: 3,
        name: '长江路-黄河路',
        status: 'red',
        statusText: '红灯等待'
      }
    ])

    // 设备列表
    const devices = ref([
      {
        id: 1,
        name: '信号控制器 #A001',
        location: '人民路路口',
        icon: '🚦',
        status: 'online'
      },
      {
        id: 2,
        name: '车流量检测器 #B002',
        location: '解放路北段',
        icon: '📡',
        status: 'online'
      },
      {
        id: 3,
        name: '电子诱导屏 #C003',
        location: '中心广场',
        icon: '🖥️',
        status: 'warning'
      },
      {
        id: 4,
        name: '监控摄像头 #D004',
        location: '长江路南段',
        icon: '📷',
        status: 'offline'
      }
    ])

    // 应急预案
    const plans = ref([
      {
        id: 1,
        name: '高峰拥堵疏导',
        description: '根据实时流量自动调整信号配时，增加主要道路绿灯时间',
        icon: '🚗',
        level: 'normal',
        levelText: '常规',
        executing: false
      },
      {
        id: 2,
        name: '恶劣天气管控',
        description: '在雨雪雾霾天气下自动降低限速，延长信号灯预警时间',
        icon: '🌧️',
        level: 'warning',
        levelText: '预警',
        executing: false
      },
      {
        id: 3,
        name: '大型活动疏散',
        description: '活动结束后自动启动疏散预案，优化周边路口信号配时',
        icon: '🎭',
        level: 'warning',
        levelText: '预警',
        executing: false
      }
    ])

    // 设置信号灯模式
    const setSignalMode = (id, mode) => {
      const signal = signals.value.find(s => s.id === id)
      if (signal) {
        signal.status = mode
        signal.statusText = getStatusText(mode)
      }
    }

    // 刷新设备状态
    const refreshDevices = () => {
      devices.value.forEach(device => {
        // 模拟刷新设备状态
        const statuses = ['online', 'warning', 'offline']
        device.status = statuses[Math.floor(Math.random() * statuses.length)]
      })
    }

    // 获取信号灯状态文本
    const getStatusText = (status) => {
      const statusMap = {
        green: '绿灯运行',
        yellow: '黄灯预警',
        red: '红灯等待'
      }
      return statusMap[status] || status
    }

    // 获取设备状态文本
    const getDeviceStatusText = (status) => {
      const statusMap = {
        online: '在线',
        warning: '告警',
        offline: '离线'
      }
      return statusMap[status] || status
    }

    return {
      signals,
      devices,
      plans,
      setSignalMode,
      refreshDevices,
      getStatusText,
      getDeviceStatusText
    }
  }
}
</script>

<style scoped>
.operator-panel {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* 角色头部 */
.role-header {
  background: linear-gradient(135deg, #2ecc71 0%, #27ae60 100%);
  border-radius: 16px;
  padding: 20px;
  color: white;
}

.role-badge {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}

.role-icon {
  font-size: 24px;
}

.role-label {
  font-size: 18px;
  font-weight: 600;
}

.header-stats {
  display: flex;
  gap: 20px;
}

.stat-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
}

.stat-label {
  font-size: 12px;
  opacity: 0.9;
}

/* 通用区域样式 */
.section {
  background: white;
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.section-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #333;
}

.status-badge {
  font-size: 11px;
  padding: 4px 10px;
  border-radius: 10px;
}

.status-badge.online {
  background: #e6f7ed;
  color: #27ae60;
}

.refresh-btn,
.more-btn {
  font-size: 12px;
  color: #2ecc71;
  cursor: pointer;
}

/* 信号灯控制 */
.signal-grid {
  display: grid;
  grid-template-columns: repeat(1, 1fr);
  gap: 12px;
}

.signal-card {
  background: #f9f9f9;
  border-radius: 12px;
  padding: 14px;
}

.signal-name {
  font-size: 14px;
  font-weight: 600;
  color: #333;
  margin-bottom: 10px;
}

.signal-status {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  font-size: 12px;
}

.status-indicator {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.signal-status.green .status-indicator {
  background: #27ae60;
  box-shadow: 0 0 6px #27ae60;
}

.signal-status.yellow .status-indicator {
  background: #f39c12;
  box-shadow: 0 0 6px #f39c12;
}

.signal-status.red .status-indicator {
  background: #e74c3c;
  box-shadow: 0 0 6px #e74c3c;
}

.signal-controls {
  display: flex;
  gap: 8px;
}

.control-btn {
  flex: 1;
  padding: 8px;
  border: none;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
}

.control-btn:active {
  transform: scale(0.95);
}

.control-btn.green {
  background: #e6f7ed;
  color: #27ae60;
}

.control-btn.yellow {
  background: #fff4e5;
  color: #f39c12;
}

.control-btn.red {
  background: #fdeaea;
  color: #e74c3c;
}

/* 设备列表 */
.device-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.device-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  background: #f9f9f9;
  border-radius: 10px;
}

.device-icon {
  font-size: 24px;
}

.device-info {
  flex: 1;
}

.device-name {
  font-size: 14px;
  font-weight: 500;
  color: #333;
  margin-bottom: 4px;
}

.device-location {
  font-size: 11px;
  color: #999;
}

.device-status {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.device-status.online .status-dot {
  background: #27ae60;
}

.device-status.warning .status-dot {
  background: #f39c12;
}

.device-status.offline .status-dot {
  background: #999;
}

.device-status.online {
  color: #27ae60;
}

.device-status.warning {
  color: #f39c12;
}

.device-status.offline {
  color: #999;
}

/* 预案列表 */
.plan-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.plan-item {
  padding: 14px;
  background: #f9f9f9;
  border-radius: 12px;
}

.plan-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.plan-icon {
  font-size: 20px;
}

.plan-name {
  font-size: 14px;
  font-weight: 600;
  color: #333;
  flex: 1;
}

.plan-badge {
  font-size: 10px;
  padding: 2px 8px;
  border-radius: 8px;
}

.plan-badge.normal {
  background: #e6f7ed;
  color: #27ae60;
}

.plan-badge.warning {
  background: #fff4e5;
  color: #f39c12;
}

.plan-desc {
  font-size: 12px;
  color: #666;
  line-height: 1.4;
  margin-bottom: 12px;
}

.execute-btn {
  width: 100%;
  padding: 10px;
  background: #2ecc71;
  color: white;
  border: none;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
}

.execute-btn:active {
  transform: scale(0.98);
}

.execute-btn:disabled {
  background: #ccc;
  cursor: not-allowed;
}

/* 紧急干预区域 */
.emergency-section {
  background: linear-gradient(135deg, #e74c3c 0%, #c0392b 100%);
}

.emergency-section .section-header h3 {
  color: white;
}

.emergency-actions {
  display: flex;
  gap: 12px;
  margin-bottom: 12px;
}

.emergency-btn {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 14px 8px;
  background: rgba(255, 255, 255, 0.2);
  border: none;
  border-radius: 12px;
  color: white;
  cursor: pointer;
  transition: all 0.2s;
}

.emergency-btn:active {
  transform: scale(0.95);
  background: rgba(255, 255, 255, 0.3);
}

.btn-icon {
  font-size: 24px;
}

.btn-text {
  font-size: 12px;
  font-weight: 500;
}

.emergency-note {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.8);
  text-align: center;
  line-height: 1.4;
}
</style>
