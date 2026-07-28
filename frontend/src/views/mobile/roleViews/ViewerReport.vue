<template>
  <div class="viewer-report">
    <!-- 角色头部信息 -->
    <div class="role-header">
      <div class="role-badge">
        <span class="role-icon">👁️</span>
        <span class="role-label">查看者</span>
      </div>
      <div class="header-stats">
        <div class="stat-item">
          <span class="stat-value">156</span>
          <span class="stat-label">今日访问</span>
        </div>
        <div class="stat-item">
          <span class="stat-value">8</span>
          <span class="stat-label">查看报表</span>
        </div>
      </div>
    </div>

    <!-- 实时数据概览 -->
    <div class="section">
      <div class="section-header">
        <h3>实时数据</h3>
        <span class="update-time">更新于 {{ updateTime }}</span>
      </div>
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-icon">🚗</div>
          <div class="stat-info">
            <span class="stat-value">{{ realTimeData.totalTraffic }}</span>
            <span class="stat-label">总流量</span>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">📊</div>
          <div class="stat-info">
            <span class="stat-value">{{ realTimeData.avgSpeed }} km/h</span>
            <span class="stat-label">平均车速</span>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">🚦</div>
          <div class="stat-info">
            <span class="stat-value">{{ realTimeData.intersections }}</span>
            <span class="stat-label">监控路口</span>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">⚠️</div>
          <div class="stat-info">
            <span class="stat-value">{{ realTimeData.alerts }}</span>
            <span class="stat-label">告警数</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 车流量趋势图 -->
    <div class="section">
      <div class="section-header">
        <h3>车流量趋势</h3>
        <div class="time-selector">
          <span 
            v-for="period in timePeriods" 
            :key="period"
            class="period-btn"
            :class="{ active: selectedPeriod === period }"
            @click="selectedPeriod = period"
          >
            {{ period }}
          </span>
        </div>
      </div>
      <div class="chart-container">
        <div class="chart-bars">
          <div 
            v-for="(value, index) in chartData" 
            :key="index"
            class="bar-item"
          >
            <div class="bar-fill" :style="{ height: value + '%' }"></div>
            <span class="bar-label">{{ chartLabels[index] }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 路口状态列表 -->
    <div class="section">
      <div class="section-header">
        <h3>路口状态</h3>
        <span class="filter-btn" @click="showFilter = !showFilter">🔍 筛选</span>
      </div>
      <div class="filter-bar" v-if="showFilter">
        <span 
          v-for="status in statusFilters" 
          :key="status.value"
          class="filter-chip"
          :class="{ active: selectedStatus === status.value }"
          @click="selectedStatus = status.value"
        >
          {{ status.label }}
        </span>
      </div>
      <div class="intersection-list">
        <div 
          class="intersection-item" 
          v-for="item in filteredIntersections" 
          :key="item.id"
        >
          <div class="intersection-info">
            <div class="intersection-name">{{ item.name }}</div>
            <div class="intersection-meta">
              <span>🚗 {{ item.traffic }}辆/h</span>
              <span>⚡ {{ item.speed }}km/h</span>
            </div>
          </div>
          <div class="intersection-status" :class="item.status">
            {{ getStatusText(item.status) }}
          </div>
        </div>
      </div>
    </div>

    <!-- 报表中心 -->
    <div class="section">
      <div class="section-header">
        <h3>报表中心</h3>
        <span class="more-btn">查看全部 →</span>
      </div>
      <div class="report-list">
        <div class="report-item" v-for="report in reports" :key="report.id">
          <div class="report-icon">{{ report.icon }}</div>
          <div class="report-info">
            <div class="report-name">{{ report.name }}</div>
            <div class="report-time">{{ report.time }}</div>
          </div>
          <button class="export-btn" @click="exportReport(report)">
            📥 导出
          </button>
        </div>
      </div>
    </div>

    <!-- 快捷入口 -->
    <div class="section">
      <div class="section-header">
        <h3>快捷入口</h3>
      </div>
      <div class="quick-links">
        <div class="quick-link" v-for="link in quickLinks" :key="link.path">
          <span class="link-icon">{{ link.icon }}</span>
          <span class="link-text">{{ link.name }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, onUnmounted } from 'vue'

export default {
  name: 'ViewerReport',
  setup() {
    // 更新时间
    const updateTime = ref('')
    
    // 实时数据
    const realTimeData = ref({
      totalTraffic: 12584,
      avgSpeed: 42,
      intersections: 8,
      alerts: 3
    })

    // 时间选择器
    const timePeriods = ['日', '周', '月']
    const selectedPeriod = ref('日')

    // 图表数据
    const chartData = ref([65, 80, 45, 90, 70, 55, 85, 60, 75, 50, 95, 40])
    const chartLabels = ['00', '02', '04', '06', '08', '10', '12', '14', '16', '18', '20', '22']

    // 状态筛选
    const statusFilters = [
      { label: '全部', value: 'all' },
      { label: '畅通', value: 'normal' },
      { label: '缓慢', value: 'warning' },
      { label: '拥堵', value: 'danger' }
    ]
    const selectedStatus = ref('all')
    const showFilter = ref(false)

    // 路口数据
    const intersections = ref([
      { id: 1, name: '人民路-建设路', status: 'normal', traffic: 456, speed: 52 },
      { id: 2, name: '解放路-中山路', status: 'warning', traffic: 678, speed: 25 },
      { id: 3, name: '长江路-黄河路', status: 'normal', traffic: 312, speed: 55 },
      { id: 4, name: '和平路-友谊路', status: 'danger', traffic: 892, speed: 15 }
    ])

    // 筛选后的路口
    const filteredIntersections = computed(() => {
      if (selectedStatus.value === 'all') {
        return intersections.value
      }
      return intersections.value.filter(item => item.status === selectedStatus.value)
    })

    // 报表列表
    const reports = ref([
      { id: 1, name: '日车流量统计报表', time: '2024-03-15', icon: '📊' },
      { id: 2, name: '周通行分析报告', time: '2024-03-10', icon: '📈' },
      { id: 3, name: '高峰期流量分析', time: '2024-03-08', icon: '📉' },
      { id: 4, name: '路口拥堵报告', time: '2024-03-05', icon: '🚦' }
    ])

    // 快捷入口
    const quickLinks = ref([
      { name: '实时监控', icon: '📹', path: '/m/monitor' },
      { name: '历史数据', icon: '📋', path: '/m/history' },
      { name: '数据对比', icon: '🔍', path: '/m/compare' },
      { name: '趋势分析', icon: '📈', path: '/m/trend' }
    ])

    // 更新时间
    const updateTimeDisplay = () => {
      const now = new Date()
      updateTime.value = `${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}:${now.getSeconds().toString().padStart(2, '0')}`
    }

    // 获取状态文本
    const getStatusText = (status) => {
      const statusMap = {
        normal: '畅通',
        warning: '缓慢',
        danger: '拥堵'
      }
      return statusMap[status] || status
    }

    // 导出报表
    const exportReport = (report) => {
      console.log('导出报表:', report.name)
      alert(`正在导出: ${report.name}`)
    }

    let timer = null

    onMounted(() => {
      updateTimeDisplay()
      timer = setInterval(updateTimeDisplay, 1000)
    })

    onUnmounted(() => {
      if (timer) {
        clearInterval(timer)
      }
    })

    return {
      updateTime,
      realTimeData,
      timePeriods,
      selectedPeriod,
      chartData,
      chartLabels,
      statusFilters,
      selectedStatus,
      showFilter,
      intersections,
      filteredIntersections,
      reports,
      quickLinks,
      getStatusText,
      exportReport
    }
  }
}
</script>

<style scoped>
.viewer-report {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* 角色头部 */
.role-header {
  background: linear-gradient(135deg, #95a5a6 0%, #7f8c8d 100%);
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

.update-time {
  font-size: 11px;
  color: #999;
}

.filter-btn,
.more-btn {
  font-size: 12px;
  color: #95a5a6;
  cursor: pointer;
}

/* 统计数据网格 */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
}

.stat-card {
  background: #f9f9f9;
  border-radius: 12px;
  padding: 14px;
  display: flex;
  align-items: center;
  gap: 12px;
}

.stat-icon {
  font-size: 28px;
}

.stat-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-value {
  font-size: 18px;
  font-weight: 700;
  color: #333;
}

.stat-label {
  font-size: 11px;
  color: #999;
}

/* 时间选择器 */
.time-selector {
  display: flex;
  gap: 6px;
}

.period-btn {
  padding: 4px 12px;
  font-size: 11px;
  background: #f0f0f0;
  border-radius: 12px;
  color: #666;
  cursor: pointer;
  transition: all 0.2s;
}

.period-btn.active {
  background: #95a5a6;
  color: white;
}

/* 图表 */
.chart-container {
  height: 140px;
}

.chart-bars {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  height: 100%;
  padding-top: 10px;
}

.bar-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  height: 100%;
}

.bar-fill {
  width: 16px;
  background: linear-gradient(180deg, #95a5a6 0%, #7f8c8d 100%);
  border-radius: 4px 4px 0 0;
  transition: height 0.3s ease;
  margin-top: auto;
}

.bar-label {
  font-size: 9px;
  color: #999;
  margin-top: 6px;
}

/* 筛选栏 */
.filter-bar {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}

.filter-chip {
  padding: 6px 12px;
  font-size: 11px;
  background: #f0f0f0;
  border-radius: 16px;
  color: #666;
  cursor: pointer;
  transition: all 0.2s;
}

.filter-chip.active {
  background: #95a5a6;
  color: white;
}

/* 路口列表 */
.intersection-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.intersection-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px;
  background: #f9f9f9;
  border-radius: 10px;
}

.intersection-name {
  font-size: 14px;
  font-weight: 500;
  color: #333;
  margin-bottom: 6px;
}

.intersection-meta {
  display: flex;
  gap: 12px;
  font-size: 11px;
  color: #999;
}

.intersection-status {
  font-size: 11px;
  padding: 4px 10px;
  border-radius: 10px;
}

.intersection-status.normal {
  background: #e6f7ed;
  color: #27ae60;
}

.intersection-status.warning {
  background: #fff4e5;
  color: #f39c12;
}

.intersection-status.danger {
  background: #fdeaea;
  color: #e74c3c;
}

/* 报表列表 */
.report-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.report-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  background: #f9f9f9;
  border-radius: 10px;
}

.report-icon {
  font-size: 24px;
}

.report-info {
  flex: 1;
}

.report-name {
  font-size: 14px;
  font-weight: 500;
  color: #333;
  margin-bottom: 4px;
}

.report-time {
  font-size: 11px;
  color: #999;
}

.export-btn {
  padding: 6px 12px;
  background: #95a5a6;
  color: white;
  border: none;
  border-radius: 8px;
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
}

.export-btn:active {
  transform: scale(0.95);
}

/* 快捷入口 */
.quick-links {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.quick-link {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 14px 8px;
  background: #f9f9f9;
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.quick-link:active {
  transform: scale(0.95);
}

.link-icon {
  font-size: 24px;
}

.link-text {
  font-size: 11px;
  color: #666;
}
</style>
