<template>
  <div class="alert-summary-card">
    <div class="card-header">
      <div class="header-left">
        <el-icon class="header-icon"><Bell /></el-icon>
        <h3>预警事件统计</h3>
      </div>
      <el-tag :type="getOverallTagType()" size="small">
        {{ getOverallStatus() }}
      </el-tag>
    </div>
    
    <!-- 预警类型统计 -->
    <div class="alert-types">
      <div class="alert-type-item" @click="handleAlertClick('dangerous')">
        <div class="alert-icon dangerous">
          <el-icon><Warning /></el-icon>
        </div>
        <div class="alert-info">
          <div class="alert-name">危险品车辆</div>
          <div class="alert-desc">需要关注</div>
        </div>
        <div class="alert-count">
          <span class="count">{{ alertStats.dangerous || 0 }}</span>
          <span class="unit">起</span>
        </div>
      </div>
      
      <div class="alert-type-item" @click="handleAlertClick('congestion')">
        <div class="alert-icon congestion">
          <el-icon><Clock /></el-icon>
        </div>
        <div class="alert-info">
          <div class="alert-name">拥堵预警</div>
          <div class="alert-desc">交通拥堵</div>
        </div>
        <div class="alert-count">
          <span class="count">{{ alertStats.congestion || 0 }}</span>
          <span class="unit">起</span>
        </div>
      </div>
      
      <div class="alert-type-item" @click="handleAlertClick('device')">
        <div class="alert-icon device">
          <el-icon><Cpu /></el-icon>
        </div>
        <div class="alert-info">
          <div class="alert-name">设备异常</div>
          <div class="alert-desc">设备故障</div>
        </div>
        <div class="alert-count">
          <span class="count">{{ alertStats.device || 0 }}</span>
          <span class="unit">起</span>
        </div>
      </div>
      
      <div class="alert-type-item" @click="handleAlertClick('violation')">
        <div class="alert-icon violation">
          <el-icon><WarningFilled /></el-icon>
        </div>
        <div class="alert-info">
          <div class="alert-name">违章事件</div>
          <div class="alert-desc">违规行为</div>
        </div>
        <div class="alert-count">
          <span class="count">{{ alertStats.violation || 0 }}</span>
          <span class="unit">起</span>
        </div>
      </div>
    </div>
    
    <!-- 今日统计 -->
    <div class="today-summary">
      <div class="summary-title">
        <span>今日预警总数</span>
        <el-button type="primary" text size="small" @click="handleViewAll">
          查看详情
          <el-icon><ArrowRight /></el-icon>
        </el-button>
      </div>
      <div class="summary-value">
        <span class="total">{{ totalAlerts }}</span>
        <span class="unit">起</span>
      </div>
      <div class="summary-trend" v-if="alertTrend !== 0">
        <el-icon :color="alertTrend > 0 ? '#F56C6C' : '#67C23A'">
          <component :is="alertTrend > 0 ? 'Top' : 'Bottom'" />
        </el-icon>
        <span :style="{ color: alertTrend > 0 ? '#F56C6C' : '#67C23A' }">
          {{ Math.abs(alertTrend) }}% 较昨日
        </span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Bell, Warning, Clock, Cpu, WarningFilled, ArrowRight, Top, Bottom } from '@element-plus/icons-vue'

const props = defineProps({
  alertStats: {
    type: Object,
    default: () => ({
      dangerous: 0,
      congestion: 0,
      device: 0,
      violation: 0
    })
  },
  // 预警趋势（百分比）
  alertTrend: {
    type: Number,
    default: 0
  }
})

const emit = defineEmits(['alertClick', 'viewAll'])

const totalAlerts = computed(() => {
  return Object.values(props.alertStats).reduce((sum, val) => sum + (val || 0), 0)
})

const getOverallTagType = () => {
  if (totalAlerts.value === 0) return 'success'
  if (totalAlerts.value <= 5) return 'warning'
  return 'danger'
}

const getOverallStatus = () => {
  if (totalAlerts.value === 0) return '运行正常'
  if (totalAlerts.value <= 5) return '轻度预警'
  return '需要关注'
}

const handleAlertClick = (type) => {
  emit('alertClick', type)
}

const handleViewAll = () => {
  emit('viewAll')
}
</script>

<style scoped>
.alert-summary-card {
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
  color: #E6A23C;
}

.card-header h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.alert-types {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.alert-type-item {
  display: flex;
  align-items: center;
  padding: 10px 12px;
  background: #fafafa;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
}

.alert-type-item:hover {
  background: #f0f0f0;
  transform: translateX(4px);
}

.alert-icon {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 12px;
}

.alert-icon.dangerous {
  background: linear-gradient(135deg, #ff4d4f 0%, #ff7875 100%);
  color: #fff;
}

.alert-icon.congestion {
  background: linear-gradient(135deg, #faad14 0%, #ffc53d 100%);
  color: #fff;
}

.alert-icon.device {
  background: linear-gradient(135deg, #1890ff 0%, #69c0ff 100%);
  color: #fff;
}

.alert-icon.violation {
  background: linear-gradient(135deg, #722ed1 0%, #b37feb 100%);
  color: #fff;
}

.alert-info {
  flex: 1;
}

.alert-name {
  font-size: 13px;
  font-weight: 500;
  color: #303133;
}

.alert-desc {
  font-size: 11px;
  color: #909399;
  margin-top: 2px;
}

.alert-count {
  text-align: right;
}

.alert-count .count {
  font-size: 20px;
  font-weight: bold;
  color: #303133;
}

.alert-count .unit {
  font-size: 12px;
  color: #909399;
  margin-left: 2px;
}

.today-summary {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid #f0f0f0;
}

.summary-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-size: 12px;
  color: #606266;
}

.summary-value {
  display: flex;
  align-items: baseline;
}

.summary-value .total {
  font-size: 36px;
  font-weight: bold;
  color: #303133;
}

.summary-value .unit {
  font-size: 14px;
  color: #909399;
  margin-left: 4px;
}

.summary-trend {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 8px;
  font-size: 12px;
}
</style>
