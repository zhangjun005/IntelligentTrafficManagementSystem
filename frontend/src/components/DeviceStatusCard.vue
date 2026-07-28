<template>
  <div class="device-status-card">
    <div class="card-header">
      <div class="header-left">
        <el-icon class="header-icon"><Cpu /></el-icon>
        <h3>设备状态概览</h3>
      </div>
      <el-button type="primary" text size="small" @click="handleViewAll">
        查看全部
        <el-icon><ArrowRight /></el-icon>
      </el-button>
    </div>
    
    <div class="status-summary">
      <div class="summary-total">
        <div class="total-value">{{ totalDevices }}</div>
        <div class="total-label">设备总数</div>
      </div>
      <div class="summary-rate">
        <div class="rate-value" :style="{ color: onlineRate >= 80 ? '#67C23A' : onlineRate >= 50 ? '#E6A23C' : '#F56C6C' }">
          {{ onlineRate.toFixed(0) }}%
        </div>
        <div class="rate-label">在线率</div>
      </div>
    </div>
    
    <div class="status-list">
      <div class="status-item online" @click="handleFilter('online')">
        <div class="status-icon">
          <el-icon><CircleCheckFilled /></el-icon>
        </div>
        <div class="status-info">
          <div class="status-name">在线设备</div>
          <div class="status-desc">正常运行中</div>
        </div>
        <div class="status-count">{{ onlineDevices }}</div>
      </div>
      
      <div class="status-item offline" @click="handleFilter('offline')">
        <div class="status-icon">
          <el-icon><CircleCloseFilled /></el-icon>
        </div>
        <div class="status-info">
          <div class="status-name">离线设备</div>
          <div class="status-desc">需要检查</div>
        </div>
        <div class="status-count">{{ offlineDevices }}</div>
      </div>
      
      <div class="status-item warning" @click="handleFilter('error')">
        <div class="status-icon">
          <el-icon><WarningFilled /></el-icon>
        </div>
        <div class="status-info">
          <div class="status-name">异常设备</div>
          <div class="status-desc">需要处理</div>
        </div>
        <div class="status-count">{{ errorDevices }}</div>
      </div>
    </div>
    
    <div class="progress-section">
      <div class="progress-label">
        <span>设备健康度</span>
        <span class="progress-value">{{ healthScore }}%</span>
      </div>
      <div class="progress-bar">
        <div 
          class="progress-fill" 
          :style="{ 
            width: healthScore + '%',
            background: healthScore >= 80 ? '#67C23A' : healthScore >= 50 ? '#E6A23C' : '#F56C6C'
          }"
        ></div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Cpu, ArrowRight, CircleCheckFilled, CircleCloseFilled, WarningFilled } from '@element-plus/icons-vue'

const props = defineProps({
  deviceStats: {
    type: Object,
    default: () => ({
      total: 0,
      online: 0,
      offline: 0,
      error: 0
    })
  }
})

const emit = defineEmits(['viewAll', 'filter'])

const router = useRouter()

const totalDevices = computed(() => props.deviceStats.total || 0)
const onlineDevices = computed(() => props.deviceStats.online || 0)
const offlineDevices = computed(() => props.deviceStats.offline || 0)
const errorDevices = computed(() => props.deviceStats.error || 0)

const onlineRate = computed(() => {
  if (totalDevices.value === 0) return 0
  return (onlineDevices.value / totalDevices.value) * 100
})

const healthScore = computed(() => {
  if (totalDevices.value === 0) return 100
  // 健康度 = 在线设备占比 * 0.7 + 无异常设备占比 * 0.3
  const onlineRate = onlineDevices.value / totalDevices.value
  const errorRate = errorDevices.value / totalDevices.value
  return Math.round((onlineRate * 0.7 + (1 - errorRate) * 0.3) * 100)
})

const handleViewAll = () => {
  router.push('/admin/devices')
}

const handleFilter = (status) => {
  emit('filter', status)
}
</script>

<style scoped>
.device-status-card {
  background: #fff;
  border-radius: 8px;
  padding: 16px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  height: 100%;
  display: flex;
  flex-direction: column;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.header-icon {
  font-size: 18px;
  color: #409EFF;
}

.card-header h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.status-summary {
  display: flex;
  justify-content: space-around;
  padding: 16px 0;
  background: linear-gradient(135deg, #f0f9ff 0%, #e8f4ff 100%);
  border-radius: 8px;
  margin-bottom: 16px;
}

.summary-total,
.summary-rate {
  text-align: center;
}

.total-value,
.rate-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
  line-height: 1.2;
}

.total-label,
.rate-label {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}

.status-list {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.status-item {
  display: flex;
  align-items: center;
  padding: 10px 12px;
  background: #fafafa;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
}

.status-item:hover {
  background: #f0f0f0;
  transform: translateX(4px);
}

.status-icon {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 12px;
}

.status-item.online .status-icon {
  background: #e1f3d8;
  color: #67C23A;
}

.status-item.offline .status-icon {
  background: #fdf6ec;
  color: #E6A23C;
}

.status-item.warning .status-icon {
  background: #fef0f0;
  color: #F56C6C;
}

.status-info {
  flex: 1;
}

.status-name {
  font-size: 13px;
  font-weight: 500;
  color: #303133;
}

.status-desc {
  font-size: 11px;
  color: #909399;
  margin-top: 2px;
}

.status-count {
  font-size: 18px;
  font-weight: bold;
  color: #303133;
}

.progress-section {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid #f0f0f0;
}

.progress-label {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 12px;
  color: #606266;
}

.progress-value {
  font-weight: 600;
  color: #303133;
}

.progress-bar {
  height: 6px;
  background: #f0f0f0;
  border-radius: 3px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.5s ease;
}
</style>
