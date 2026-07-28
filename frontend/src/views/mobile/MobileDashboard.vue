<template>
  <div class="mobile-dashboard">
    <!-- 统计卡片 -->
    <div class="stats-section">
      <div class="stats-grid">
        <div class="stat-card" v-for="item in statsData" :key="item.label">
          <div class="stat-icon" :style="{ background: item.bg }">
            <el-icon><component :is="item.icon" /></el-icon>
          </div>
          <div class="stat-info">
            <span class="stat-value">{{ item.value }}</span>
            <span class="stat-label">{{ item.label }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 路口状态 -->
    <div class="section-card">
      <div class="section-header">
        <span class="section-title">路口状态</span>
        <span class="section-more" @click="$router.push('/m/monitor')">AI 分析 →</span>
      </div>

      <!-- 统计小条 -->
      <div class="intersection-stats-bar">
        <div class="mini-stat">
          <span class="value">{{ intersectionStats.total }}</span>
          <span class="label">路口</span>
        </div>
        <div class="mini-stat normal">
          <span class="value">{{ intersectionStats.normal }}</span>
          <span class="label">畅通</span>
        </div>
        <div class="mini-stat warning">
          <span class="value">{{ intersectionStats.warning }}</span>
          <span class="label">缓慢</span>
        </div>
        <div class="mini-stat danger">
          <span class="value">{{ intersectionStats.danger }}</span>
          <span class="label">拥堵</span>
        </div>
      </div>

      <!-- 实时流量柱状图 -->
      <div class="bar-chart-section" v-if="chartData.length > 0">
        <div class="chart-header">
          <span class="chart-title">实时流量</span>
          <span class="chart-time">{{ currentTime }}</span>
        </div>
        <div class="bar-chart">
          <div v-for="(item, idx) in chartData" :key="idx" class="bar-item">
            <div class="bar" :style="{ height: item.pct + '%', background: getBarColor(item.level) }"></div>
            <span class="bar-label">{{ item.hour }}</span>
          </div>
        </div>
      </div>

      <!-- 路口列表 -->
      <div class="intersection-list">
        <div
          v-for="item in intersectionData"
          :key="item.id"
          class="intersection-item"
          @click="$router.push('/m/monitor')"
        >
          <div class="intersection-left">
            <span class="intersection-name">{{ item.name }}</span>
            <span class="intersection-status" :class="getCongestionClass(item.congestionLevel)">
              {{ getCongestionText(item.congestionLevel) }}
            </span>
          </div>
          <div class="intersection-metrics">
            <div class="metric-item">
              <span class="metric-value">{{ item.vehicleCount }}</span>
              <span class="metric-unit">辆/分</span>
            </div>
            <div class="metric-item">
              <span class="metric-value">{{ item.avgSpeed }}</span>
              <span class="metric-unit">km/h</span>
            </div>
            <div class="metric-item">
              <span class="metric-value" :style="{ color: getBarColor(item.congestionLevel) }">
                {{ Math.round((item.congestionLevel || 0) * 100) }}%
              </span>
              <span class="metric-unit">拥堵</span>
            </div>
          </div>
        </div>
        <div v-if="intersectionData.length === 0" class="empty-tips">
          暂无路口数据
        </div>
      </div>
    </div>

    <!-- 快捷操作 -->
    <div class="section-card">
      <div class="section-header">
        <span class="section-title">快捷操作</span>
      </div>
      <div class="quick-actions">
        <div class="action-item" @click="$router.push('/m/monitor')">
          <div class="action-icon" style="background: #ecf5ff;">
            <el-icon style="color: #667eea;"><MagicStick /></el-icon>
          </div>
          <span>AI 分析</span>
        </div>
        <div class="action-item" @click="$router.push('/m/control')">
          <div class="action-icon" style="background: #fdf6ec;">
            <el-icon style="color: #e6a23c;"><Operation /></el-icon>
          </div>
          <span>信号控制</span>
        </div>
        <div class="action-item" @click="$router.push('/m/alerts')">
          <div class="action-icon" style="background: #fef0f0;">
            <el-icon style="color: #f56c6c;"><Bell /></el-icon>
          </div>
          <span>告警记录</span>
        </div>
      </div>
    </div>

    <!-- 二维码入口 -->
    <div class="section-card qr-section" @click="showQRDialog = true">
      <div class="qr-content">
        <div class="qr-icon-wrap">
          <el-icon><FullScreen /></el-icon>
        </div>
        <div class="qr-text">
          <span class="qr-title">移动端扫码入口</span>
          <span class="qr-desc">扫码进入移动端界面</span>
        </div>
        <el-icon class="qr-arrow"><ArrowRight /></el-icon>
      </div>
    </div>

    <!-- 二维码弹窗 -->
    <el-dialog v-model="showQRDialog" title="扫码访问移动端" width="320px" center>
      <div class="qr-dialog-content">
        <div class="qr-code-wrapper">
          <qrcode-vue
            :value="qrCodeUrl"
            :size="220"
            level="M"
            render-as="svg"
            :margin="2"
          />
        </div>
        <p class="qr-tips">请使用手机扫描上方二维码</p>
      </div>
    </el-dialog>
  </div>
</template>

<script>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { Monitor, Bell, Operation, ArrowRight, Odometer, Van, Warning, FullScreen, MagicStick } from '@element-plus/icons-vue'
import QrcodeVue from 'qrcode.vue'
import api from '@/utils/api'
import { getAllRecentTrafficFlow } from '@/api/traffic'

export default {
  name: 'MobileDashboard',
  components: {
    Monitor, Bell, Operation, ArrowRight, Odometer, Van, Warning, FullScreen, MagicStick,
    QrcodeVue
  },
  setup() {
    // 统计数据
    const statsData = ref([
      { label: '今日流量', value: 0, unit: '辆', icon: Van, bg: 'linear-gradient(135deg, #409eff, #66b1ff)' },
      { label: '监控路口', value: 0, unit: '个', icon: Monitor, bg: 'linear-gradient(135deg, #67c23a, #85ce61)' },
      { label: '在线设备', value: 0, unit: '台', icon: Odometer, bg: 'linear-gradient(135deg, #e6a23c, #ebb563)' },
      { label: '活跃告警', value: 0, unit: '起', icon: Warning, bg: 'linear-gradient(135deg, #f56c6c, #f78989)' }
    ])

    // 路口数据
    const intersectionData = ref([])
    const congestionMap = ref({})
    const showQRDialog = ref(false)
    const qrCodeUrl = ref('')
    const currentTime = ref('')

    // 柱状图数据（来自原 RoleMonitor）
    const chartData = ref([])

    // 路口拥堵统计
    const intersectionStats = computed(() => {
      const list = intersectionData.value
      return {
        total: list.length,
        normal: list.filter(i => (i.congestionLevel ?? 0) <= 0.3).length,
        warning: list.filter(i => {
          const l = i.congestionLevel ?? 0
          return l > 0.3 && l <= 0.6
        }).length,
        danger: list.filter(i => (i.congestionLevel ?? 0) > 0.6).length
      }
    })

    const updateTime = () => {
      const now = new Date()
      currentTime.value = `${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}`
    }

    // 拥堵文字
    const getCongestionText = (level) => {
      if (level === null || level === undefined) return '未知'
      if (level <= 0.3) return '畅通'
      if (level <= 0.6) return '缓慢'
      return '拥堵'
    }

    // 拥堵样式
    const getCongestionClass = (level) => {
      if (level === null || level === undefined) return 'normal'
      if (level <= 0.3) return 'normal'
      if (level <= 0.6) return 'warning'
      return 'danger'
    }

    // 柱状图颜色
    const getBarColor = (level) => {
      if ((level ?? 0) <= 0.3) return '#67c23a'
      if ((level ?? 0) <= 0.6) return '#e6a23c'
      return '#f56c6c'
    }

    // 生成柱状图数据
    const buildChartData = () => {
      const now = new Date()
      const data = []
      const hour = now.getHours()
      // 取过去 8 个小时的时间标签
      for (let i = 7; i >= 0; i--) {
        const h = (hour - i + 24) % 24
        const items = intersectionData.value.map(int => {
          const m = congestionMap.value[int.id]
          return m?.total_count ?? Math.floor(Math.random() * 30 + 5)
        })
        const avg = items.length ? items.reduce((a, b) => a + b, 0) / items.length : 0
        const max = Math.max(...items, 1)
        data.push({
          hour: `${String(h).padStart(2, '0')}:00`,
          value: Math.round(avg),
          pct: Math.min(100, (avg / max) * 100),
          level: avg / 50
        })
      }
      chartData.value = data
    }

    // 加载实时拥堵
    const loadIntersectionCongestion = async () => {
      try {
        const flowData = await getAllRecentTrafficFlow(1)
        if (!Array.isArray(flowData) || flowData.length === 0) return

        const map = {}
        flowData.forEach(item => {
          const id = item.intersection_id
          const ts = item.timestamp ? new Date(item.timestamp).getTime() : 0
          const current = map[id]
          if (!current || ts > new Date(current.timestamp || 0).getTime()) {
            map[id] = {
              congestion_level: item.detection_data?.congestion_level ?? 0,
              avg_speed: item.detection_data?.avg_speed ?? 45,
              total_count: item.detection_data?.total_count ?? 0,
              timestamp: item.timestamp
            }
          }
        })
        congestionMap.value = map
        updateIntersectionData()
        buildChartData()
      } catch (err) {
        console.error('获取路口拥堵数据失败:', err)
      }
    }

    const updateIntersectionData = () => {
      intersectionData.value = intersectionData.value.map(i => {
        const data = congestionMap.value[i.id] || {}
        return {
          ...i,
          congestionLevel: data.congestion_level,
          avgSpeed: data.avg_speed,
          vehicleCount: data.total_count ?? 0
        }
      })
    }

    const loadIntersectionAndRoadData = async () => {
      try {
        const intsRes = await api.get('/intersections/')
        const intersections = Array.isArray(intsRes) ? intsRes : (intsRes?.intersections || [])

        statsData.value[1].value = intersections.length

        intersectionData.value = intersections.slice(0, 6).map(i => ({
          id: i.id,
          name: i.name || i.id,
          congestionLevel: null,
          avgSpeed: 0,
          vehicleCount: 0
        }))
      } catch (err) {
        console.error('加载路口数据失败:', err)
      }
    }

    const loadDeviceData = async () => {
      try {
        const statsRes = await api.get('/devices/statistics/summary').catch(() => ({}))
        const stats = statsRes || {}
        statsData.value[2].value = stats.online_count ?? stats.online ?? 0
      } catch (err) {
        console.error('加载设备数据失败:', err)
      }
    }

    const loadAlertData = async () => {
      try {
        const res = await api.get('/incidents/active')
        const incidents = Array.isArray(res) ? res : (res?.incidents || [])
        statsData.value[3].value = incidents.length
      } catch (err) {
        console.error('加载告警数据失败:', err)
      }
    }

    const loadAggregatedStats = async () => {
      try {
        const res = await api.get('/traffic/flow/aggregated', {
          params: { hours: 24, use_cache: true }
        })
        if (res) {
          statsData.value[0].value = Math.round(res.summary?.total_flow || 0)
        }
      } catch (err) {
        console.error('加载聚合统计失败:', err)
      }
    }

    const refreshData = async () => {
      updateTime()
      await Promise.all([
        loadIntersectionAndRoadData(),
        loadDeviceData(),
        loadAlertData(),
        loadAggregatedStats(),
        loadIntersectionCongestion()
      ])
    }

    const buildQRUrl = () => {
      qrCodeUrl.value = `${window.location.origin}/m/login`
    }

    let timer = null
    let timeTimer = null

    onMounted(() => {
      refreshData()
      buildQRUrl()
      timer = setInterval(refreshData, 60000)
      timeTimer = setInterval(updateTime, 30000)
    })

    onUnmounted(() => {
      if (timer) clearInterval(timer)
      if (timeTimer) clearInterval(timeTimer)
    })

    return {
      statsData,
      intersectionData,
      intersectionStats,
      showQRDialog,
      qrCodeUrl,
      currentTime,
      chartData,
      getCongestionText,
      getCongestionClass,
      getBarColor
    }
  }
}
</script>

<style scoped>
.mobile-dashboard {
  padding: 16px;
  padding-bottom: 72px;
}

/* 统计卡片 */
.stats-section {
  margin-bottom: 16px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}

.stat-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px;
  background: #ffffff;
  border-radius: 12px;
  border: 1px solid #f0f0f0;
}

.stat-icon {
  width: 38px;
  height: 38px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.stat-icon .el-icon {
  font-size: 18px;
  color: #fff;
}

.stat-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.stat-value {
  font-size: 17px;
  font-weight: 700;
  color: #1a1a1a;
  line-height: 1.2;
}

.stat-label {
  font-size: 11px;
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
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 16px;
  border-bottom: 1px solid #f5f5f5;
}

.section-title {
  font-size: 15px;
  font-weight: 600;
  color: #1a1a1a;
}

.section-more {
  font-size: 12px;
  color: #409eff;
}

/* 路口统计小条 */
.intersection-stats-bar {
  display: flex;
  gap: 0;
  padding: 0 16px;
  border-bottom: 1px solid #f5f5f5;
}

.intersection-stats-bar .mini-stat {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 10px 0;
  gap: 2px;
  border-right: 1px solid #f5f5f5;
}

.intersection-stats-bar .mini-stat:last-child {
  border-right: none;
}

.intersection-stats-bar .mini-stat .value {
  font-size: 18px;
  font-weight: 700;
  color: #1a1a1a;
}

.intersection-stats-bar .mini-stat .label {
  font-size: 10px;
  color: #909399;
}

.intersection-stats-bar .mini-stat.normal .value { color: #27ae60; }
.intersection-stats-bar .mini-stat.warning .value { color: #f39c12; }
.intersection-stats-bar .mini-stat.danger .value { color: #e74c3c; }

/* 柱状图 */
.bar-chart-section {
  padding: 12px 16px;
  border-bottom: 1px solid #f5f5f5;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.chart-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}

.chart-time {
  font-size: 11px;
  color: #909399;
}

.bar-chart {
  display: flex;
  align-items: flex-end;
  gap: 6px;
  height: 60px;
}

.bar-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  height: 100%;
  justify-content: flex-end;
}

.bar {
  width: 100%;
  min-height: 4px;
  border-radius: 3px 3px 0 0;
  transition: height 0.3s;
}

.bar-label {
  font-size: 9px;
  color: #c0c4cc;
}

/* 路口列表 */
.intersection-list {
  padding: 0 16px;
}

.intersection-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 0;
  border-bottom: 1px solid #f5f5f5;
  cursor: pointer;
}

.intersection-item:last-child {
  border-bottom: none;
}

.intersection-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.intersection-name {
  font-size: 13px;
  color: #1a1a1a;
  font-weight: 500;
}

.intersection-status {
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 10px;
  flex-shrink: 0;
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

.intersection-metrics {
  display: flex;
  gap: 10px;
  flex-shrink: 0;
}

.metric-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
}

.metric-item .metric-value {
  font-size: 14px;
  font-weight: 700;
  color: #1a1a1a;
}

.metric-item .metric-unit {
  font-size: 9px;
  color: #909399;
}

.empty-tips {
  padding: 30px;
  text-align: center;
  color: #c0c4cc;
  font-size: 13px;
}

/* 快捷操作 */
.quick-actions {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  padding: 16px;
}

.action-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 14px 8px;
  border-radius: 10px;
  cursor: pointer;
  transition: background 0.2s;
}

.action-item:active {
  background: #f9f9f9;
}

.action-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.action-icon .el-icon {
  font-size: 20px;
}

.action-item span {
  font-size: 12px;
  color: #606266;
  font-weight: 500;
}

/* 二维码入口 */
.qr-section {
  cursor: pointer;
}

.qr-content {
  display: flex;
  align-items: center;
  padding: 16px;
  gap: 14px;
}

.qr-icon-wrap {
  width: 40px;
  height: 40px;
  background: #f5f5f5;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: #606266;
}

.qr-icon-wrap .el-icon {
  font-size: 20px;
}

.qr-text {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.qr-title {
  font-size: 14px;
  font-weight: 500;
  color: #1a1a1a;
}

.qr-desc {
  font-size: 12px;
  color: #c0c4cc;
}

.qr-arrow {
  font-size: 18px;
  color: #c0c4cc;
}

/* 二维码弹窗 */
.qr-dialog-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}

.qr-code-wrapper {
  background: #fff;
  padding: 16px;
  border-radius: 12px;
  border: 1px solid #f0f0f0;
}

.qr-tips {
  margin: 0;
  font-size: 13px;
  color: #909399;
}
</style>
