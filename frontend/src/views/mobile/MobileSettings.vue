<template>
  <div class="settings-page">
    <!-- 用户信息卡片 -->
    <div class="user-card">
      <div class="user-avatar">
        <el-icon><User /></el-icon>
      </div>
      <div class="user-info">
        <span class="user-name">{{ userInfo.name || '用户' }}</span>
        <span class="user-role">{{ userInfo.role || '管理员' }}</span>
      </div>
    </div>

    <!-- 系统状态 -->
    <div class="section-card">
      <div class="section-header">系统状态</div>
      <div class="status-list">
        <div class="status-item">
          <div class="status-left">
            <span class="status-dot" :class="systemStatus.connected ? 'online' : 'offline'"></span>
            <span class="status-label">数据连接</span>
          </div>
          <span class="status-value">{{ systemStatus.connected ? '已连接' : '未连接' }}</span>
        </div>
        <div class="status-item">
          <span class="status-label">今日流量</span>
          <span class="status-value">{{ systemStatus.todayFlow }} 辆</span>
        </div>
        <div class="status-item">
          <span class="status-label">在线设备</span>
          <span class="status-value">{{ systemStatus.onlineDevices }} 台</span>
        </div>
        <div class="status-item">
          <span class="status-label">活跃告警</span>
          <span class="status-value">{{ systemStatus.activeAlerts }} 起</span>
        </div>
      </div>
    </div>

    <!-- 设置列表 -->
    <div class="section-card">
      <div class="section-header">偏好设置</div>
      <div class="setting-list">
        <div class="setting-item">
          <div class="setting-left">
            <el-icon class="setting-icon"><Bell /></el-icon>
            <span class="setting-label">消息通知</span>
          </div>
          <el-switch v-model="settings.notifications" size="small" />
        </div>
        <div class="setting-item">
          <div class="setting-left">
            <el-icon class="setting-icon"><RefreshLeft /></el-icon>
            <span class="setting-label">自动刷新</span>
          </div>
          <el-switch v-model="settings.autoRefresh" size="small" />
        </div>
        <div class="setting-item" @click="refreshData">
          <div class="setting-left">
            <el-icon class="setting-icon"><RefreshRight /></el-icon>
            <span class="setting-label">刷新数据</span>
          </div>
          <el-icon class="setting-arrow"><ArrowRight /></el-icon>
        </div>
        <div class="setting-item" @click="logout">
          <div class="setting-left">
            <el-icon class="setting-icon" style="color: #f56c6c;"><SwitchButton /></el-icon>
            <span class="setting-label" style="color: #f56c6c;">退出登录</span>
          </div>
          <el-icon class="setting-arrow"><ArrowRight /></el-icon>
        </div>
      </div>
    </div>

    <!-- 版本信息 -->
    <div class="version-info">
      <span>智能交通管理系统</span>
      <span>v1.0.0</span>
    </div>
  </div>
</template>

<script>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { User, Bell, RefreshLeft, RefreshRight, ArrowRight, SwitchButton } from '@element-plus/icons-vue'
import api from '@/utils/api'
import { ElMessage, ElMessageBox } from 'element-plus'

export default {
  name: 'MobileSettings',
  components: {
    User, Bell, RefreshLeft, RefreshRight, ArrowRight, SwitchButton
  },
  setup() {
    const router = useRouter()

    const userInfo = ref({
      name: '',
      role: ''
    })

    const systemStatus = ref({
      connected: false,
      todayFlow: 0,
      onlineDevices: 0,
      activeAlerts: 0
    })

    const settings = ref({
      notifications: true,
      autoRefresh: true
    })

    const loadUserInfo = () => {
      try {
        const userData = JSON.parse(localStorage.getItem('user_info') || '{}')
        userInfo.value.name = userData.username || userData.name || '管理员'
        userInfo.value.role = userData.role || '管理员'
      } catch (e) {
        userInfo.value.name = '管理员'
      }
    }

    const loadSystemStatus = async () => {
      try {
        const [devicesRes, incidentsRes, flowRes] = await Promise.all([
          api.get('/devices/statistics/summary').catch(() => ({})),
          api.get('/incidents/active').catch(() => []),
          api.get('/traffic/flow/aggregated', { params: { hours: 24, use_cache: true } }).catch(() => ({}))
        ])

        systemStatus.value.onlineDevices = devicesRes?.online_count ?? 0
        systemStatus.value.activeAlerts = Array.isArray(incidentsRes)
          ? incidentsRes.length
          : (incidentsRes?.incidents?.length || 0)
        systemStatus.value.todayFlow = Math.round(flowRes?.summary?.total_flow || 0)
        systemStatus.value.connected = true
      } catch (err) {
        systemStatus.value.connected = false
        console.error('加载系统状态失败:', err)
      }
    }

    const refreshData = () => {
      loadSystemStatus()
      ElMessage({ message: '数据已刷新', type: 'success', duration: 1500 })
    }

    const logout = () => {
      ElMessageBox.confirm('确定要退出登录吗？', '提示', {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }).then(() => {
        localStorage.clear()
        router.push('/login')
      }).catch(() => {})
    }

    onMounted(() => {
      loadUserInfo()
      loadSystemStatus()
    })

    return {
      userInfo,
      systemStatus,
      settings,
      refreshData,
      logout
    }
  }
}
</script>

<style scoped>
.settings-page {
  padding-bottom: 72px;
}

/* 用户卡片 */
.user-card {
  background: #ffffff;
  border-radius: 12px;
  border: 1px solid #f0f0f0;
  padding: 20px;
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 16px;
}

.user-avatar {
  width: 52px;
  height: 52px;
  background: #f0f0f0;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.user-avatar .el-icon {
  font-size: 26px;
  color: #909399;
}

.user-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.user-name {
  font-size: 17px;
  font-weight: 600;
  color: #1a1a1a;
}

.user-role {
  font-size: 13px;
  color: #909399;
}

/* 区块卡片 */
.section-card {
  background: #ffffff;
  border-radius: 12px;
  border: 1px solid #f0f0f0;
  margin-bottom: 12px;
  overflow: hidden;
}

.section-header {
  font-size: 13px;
  font-weight: 600;
  color: #909399;
  padding: 12px 16px;
  border-bottom: 1px solid #f5f5f5;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

/* 状态列表 */
.status-list {
  padding: 4px 0;
}

.status-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 16px;
  border-bottom: 1px solid #f5f5f5;
}

.status-item:last-child {
  border-bottom: none;
}

.status-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.status-dot.online { background: #67c23a; }
.status-dot.offline { background: #f56c6c; }

.status-label {
  font-size: 14px;
  color: #1a1a1a;
}

.status-value {
  font-size: 14px;
  color: #909399;
}

/* 设置列表 */
.setting-list {
  padding: 4px 0;
}

.setting-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 16px;
  border-bottom: 1px solid #f5f5f5;
  cursor: pointer;
  transition: background 0.2s;
}

.setting-item:last-child {
  border-bottom: none;
}

.setting-item:active {
  background: #f9f9f9;
}

.setting-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.setting-icon {
  font-size: 18px;
  color: #606266;
}

.setting-label {
  font-size: 14px;
  color: #1a1a1a;
}

.setting-arrow {
  font-size: 16px;
  color: #c0c4cc;
}

/* 版本信息 */
.version-info {
  text-align: center;
  padding: 20px;
  font-size: 12px;
  color: #c0c4cc;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
</style>
