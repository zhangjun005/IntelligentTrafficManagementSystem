<template>
  <div class="dashboard-container">
    <!-- 数据状态栏 -->
    <div class="data-status-bar">
      <div class="status-left">
        <el-icon v-if="loading" class="is-loading" color="#409EFF">
          <component :is="'Loading'" />
        </el-icon>
        <el-icon v-else-if="isStale" color="#E6A23C"><component :is="'WarningFilled'" /></el-icon>
        <el-icon v-else color="#67C23A"><component :is="'CircleCheckFilled'" /></el-icon>
        <span class="status-text">{{ statusText }}</span>
      </div>
      <div class="status-right">
        <el-select v-model="queryHours" size="small" style="width: 120px; margin-right: 8px;" @change="handleTimeRangeChange">
          <el-option label="最近24小时" :value="24" />
          <el-option label="最近7天" :value="168" />
        </el-select>
        <el-button type="primary" :icon="Refresh" size="small" @click="refreshData" :loading="loading">
          刷新数据
        </el-button>
      </div>
    </div>

    <!-- 地图可视化区域 -->
    <div class="map-section">
      <div class="map-wrapper">
        <Map3D
          :intersections="processedIntersections"
          :roads="processedRoads"
          :showControls="true"
          @intersectionClick="handleIntersectionClick"
          @roadClick="handleRoadClick"
        />
      </div>
    </div>

    <!-- 统计卡片行 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="12" :sm="8" :md="4" v-for="(item, index) in statisticsData" :key="index">
        <div class="stat-card" :class="'stat-' + item.type">
          <div class="stat-icon-wrapper" :class="'icon-' + item.type">
            <el-icon class="stat-icon">
              <component :is="item.icon" />
            </el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-title">{{ item.title }}</div>
            <div class="stat-value">{{ item.value }}</div>
            <div class="stat-desc" v-if="item.desc">{{ item.desc }}</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 图表区域第一行 -->
    <el-row :gutter="16" class="chart-row">
      <el-col :xs="24" :lg="14">
        <FlowTrendChart
          title="道路流量趋势"
          :timeSeries="trafficTimeSeries"
          :loading="chartLoading"
          @rangeChange="handleTimeRangeChange"
        />
      </el-col>
      <el-col :xs="24" :lg="10">
        <DeviceStatusCard
          :deviceStats="deviceStats"
          @filter="handleDeviceFilter"
        />
      </el-col>
    </el-row>

    <!-- 图表区域第二行 -->
    <el-row :gutter="16" class="chart-row">
      <el-col :xs="24" :lg="12">
        <CongestionAreaChart
          title="拥堵指数趋势"
          :timeSeries="trafficTimeSeries"
          :loading="chartLoading"
        />
      </el-col>
      <el-col :xs="24" :lg="12">
        <AlertSummaryCard
          :alertStats="alertStats"
          :alertTrend="alertTrend"
          @alertClick="handleAlertClick"
        />
      </el-col>
    </el-row>

    <!-- 底部数据区域 -->
    <el-row :gutter="16" class="bottom-row">
      <!-- 车型分布 -->
      <el-col :xs="24" :lg="8">
        <div class="card-panel">
          <div class="panel-header">
            <h3>车型分布</h3>
          </div>
          <div class="vehicle-distribution" v-if="vehicleDistribution.length">
            <div 
              v-for="(item, index) in vehicleDistribution" 
              :key="index"
              class="distribution-item"
            >
              <div class="distribution-label">
                <span class="dot" :style="{ background: vehicleColors[index % vehicleColors.length] }"></span>
                <span>{{ item.name }}</span>
                <span class="percentage">{{ item.percentage }}%</span>
              </div>
              <div class="distribution-bar">
                <div 
                  class="bar-fill" 
                  :style="{ 
                    width: item.percentage + '%', 
                    background: vehicleColors[index % vehicleColors.length] 
                  }"
                ></div>
              </div>
            </div>
          </div>
          <div v-else class="empty-state">
            <el-icon><DocumentDelete /></el-icon>
            <span>暂无数据</span>
          </div>
        </div>
      </el-col>

      <!-- TOP 拥堵路口 -->
      <el-col :xs="24" :lg="8">
        <div class="card-panel">
          <div class="panel-header">
            <h3>TOP 拥堵路口</h3>
          </div>
          <div class="top-intersections" v-if="topIntersections.length">
            <div 
              v-for="(item, index) in topIntersections.slice(0, 5)" 
              :key="index"
              class="top-item"
            >
              <span class="rank" :class="'rank-' + (index + 1)">{{ index + 1 }}</span>
              <span class="intersection-name">{{ item.intersection_id }}</span>
              <div class="congestion-bar-wrapper">
                <div class="congestion-bar">
                  <div 
                    class="bar-fill" 
                    :style="{ 
                      width: (item.avg_congestion * 100) + '%',
                      background: getCongestionColor(item.avg_congestion)
                    }"
                  ></div>
                </div>
              </div>
              <span class="congestion-value" :class="getCongestionClass(item.avg_congestion)">
                {{ (item.avg_congestion * 100).toFixed(0) }}%
              </span>
            </div>
          </div>
          <div v-else class="empty-state">
            <el-icon><DocumentDelete /></el-icon>
            <span>暂无数据</span>
          </div>
        </div>
      </el-col>

      <!-- 数据质量 -->
      <el-col :xs="24" :lg="8">
        <div class="card-panel">
          <div class="panel-header">
            <h3>数据统计</h3>
          </div>
          <div class="data-quality">
            <div class="quality-item">
              <span class="label">总记录数</span>
              <span class="value">{{ aggregatedData.total_records || 0 }}</span>
            </div>
            <div class="quality-item">
              <span class="label">累计流量</span>
              <span class="value">{{ aggregatedData.total_flow || 0 }} 辆</span>
            </div>
            <div class="quality-item">
              <span class="label">平均车速</span>
              <span class="value">{{ aggregatedData.avg_speed?.toFixed(1) || 0 }} km/h</span>
            </div>
            <div class="quality-item">
              <span class="label">拥堵路口数</span>
              <span class="value">{{ aggregatedData.congested_count || 0 }} 个</span>
            </div>
            <div class="quality-item">
              <span class="label">查询时间范围</span>
              <span class="value">{{ queryHours }} 小时</span>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- AI 智能分析卡片 -->
    <div class="ai-analysis-card" :class="{ 'ai-loading': aiLoading }">
      <div class="card-header">
        <div class="header-title">
          <el-icon><MagicStick /></el-icon>
          <span>AI 智能分析</span>
          <el-tag v-if="aiAnalysis.confidence" size="small" :type="getConfidenceType(aiAnalysis.confidence)">
            置信度 {{ (aiAnalysis.confidence * 100).toFixed(0) }}%
          </el-tag>
        </div>
        <div class="header-actions">
          <el-button text size="small" @click="refreshAIAnalysis" :loading="aiLoading">
            <el-icon><Refresh /></el-icon>
            刷新分析
          </el-button>
          <el-button text size="small" @click="openAgentDetail">
            <el-icon><FullScreen /></el-icon>
            详细咨询
          </el-button>
        </div>
      </div>
      
      <div class="card-content" v-if="aiAnalysis.summary">
        <div class="analysis-summary">
          <p>{{ aiAnalysis.summary }}</p>
        </div>
        
        <div class="findings-grid" v-if="aiAnalysis.findings && aiAnalysis.findings.length">
          <div 
            v-for="(finding, idx) in aiAnalysis.findings.slice(0, 4)" 
            :key="idx"
            class="finding-item"
            :class="'severity-' + (finding.severity || 'info')"
          >
            <div class="finding-icon">
              <el-icon><component :is="getFindingIcon(finding.type)" /></el-icon>
            </div>
            <div class="finding-content">
              <div class="finding-title">{{ finding.title }}</div>
              <div class="finding-detail">{{ finding.description }}</div>
            </div>
          </div>
        </div>

        <div class="suggestions-section" v-if="aiAnalysis.suggestions && aiAnalysis.suggestions.length">
          <div class="section-label">
            <el-icon><ReadingLamp /></el-icon>
            优化建议
          </div>
          <div class="suggestions-list">
            <el-tag 
              v-for="(suggestion, idx) in aiAnalysis.suggestions.slice(0, 3)" 
              :key="idx"
              type="success"
              effect="plain"
              class="suggestion-tag"
            >
              {{ suggestion }}
            </el-tag>
          </div>
        </div>
      </div>

      <div class="card-content loading-state" v-else-if="aiLoading">
        <el-skeleton :rows="3" animated />
      </div>

      <div class="card-content empty-state" v-else>
        <el-icon :size="32" color="#909399"><ChatDotRound /></el-icon>
        <span>点击"刷新分析"获取AI智能分析</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '@/utils/api'
import { getAllRecentTrafficFlow } from '@/api/traffic'
import { agentQuery } from '@/api/agent'
import Map3D from '@/components/Map3D.vue'
import FlowTrendChart from '@/components/Charts/FlowTrendChart.vue'
import CongestionAreaChart from '@/components/Charts/CongestionAreaChart.vue'
import DeviceStatusCard from '@/components/DeviceStatusCard.vue'
import AlertSummaryCard from '@/components/AlertSummaryCard.vue'
import { 
  Location, Guide, Van, Monitor, Cpu, Bell, 
  Refresh, Loading, WarningFilled, CircleCheckFilled, 
  DocumentDelete, MagicStick, ReadingLamp, ChatDotRound,
  Warning, TrendCharts, Timer, FullScreen, Odometer
} from '@element-plus/icons-vue'

const router = useRouter()

// 状态管理
const loading = ref(false)
const chartLoading = ref(false)
const queryHours = ref(24)
const lastUpdateTime = ref(null)
const staleThreshold = 2 * 60 * 1000 // 2分钟

// 数据
const intersections = ref([])
const roads = ref([])
const devices = ref([])
const incidents = ref([])

// 路口拥堵数据映射 { intersection_id: { congestion_level, avg_speed, total_count, timestamp } }
const intersectionCongestionMap = ref({})

// AI分析相关状态
const aiLoading = ref(false)
const aiAnalysis = ref({})
const sessionId = ref(null)

// 处理后的路口数据（用于3D地图，包含拥堵信息）
const processedIntersections = computed(() => {
  return intersections.value.map(intersection => {
    const congestionData = intersectionCongestionMap.value[intersection.id] || {}
    return {
      ...intersection,
      congestion_level: congestionData.congestion_level || 0,
      avg_speed: congestionData.avg_speed || 45,
      total_count: congestionData.total_count || 0
    }
  })
})

// 处理后的道路数据（用于3D地图，包含拥堵信息）
const processedRoads = computed(() => {
  return roads.value.map(road => {
    const startCong = intersectionCongestionMap.value[road.start_intersection_id] || {}
    const endCong = intersectionCongestionMap.value[road.end_intersection_id] || {}
    
    // A→B 方向：终点路口拥堵程度（下游路口）
    const congestionAB = endCong.congestion_level ?? 0
    // B→A 方向：起点路口拥堵程度（下游路口）
    const congestionBA = startCong.congestion_level ?? 0
    
    // 综合拥堵等级：取两个方向的最大值
    const overallCongestion = Math.max(congestionAB, congestionBA)
    
    return {
      ...road,
      congestion_level: overallCongestion
    }
  })
})

// 统计数据
const statisticsData = ref([
  { title: '路口总数', value: 0, icon: 'Location', type: 'location', desc: '个' },
  { title: '道路总数', value: 0, icon: 'Guide', type: 'road', desc: '条' },
  { title: '设备总数', value: 0, icon: 'Cpu', type: 'device', desc: '台' },
  { title: '在线设备', value: 0, icon: 'Monitor', type: 'online', desc: '台' },
  { title: '近24小时流量', value: 0, icon: 'Van', type: 'flow', desc: '辆' },
  { title: '预警事件', value: 0, icon: 'Bell', type: 'alert', desc: '起' }
])

// 设备状态统计
const deviceStats = computed(() => ({
  total: statisticsData.value[2].value,
  online: statisticsData.value[3].value,
  offline: statisticsData.value[2].value - statisticsData.value[3].value,
  error: 0
}))

// 预警统计
const alertStats = computed(() => ({
  dangerous: incidents.value.filter(i => i.type === 'dangerous').length,
  congestion: incidents.value.filter(i => i.type === 'congestion').length,
  device: incidents.value.filter(i => i.type === 'device').length,
  violation: incidents.value.filter(i => i.type === 'violation').length
}))

// 预警趋势
const alertTrend = ref(0)

// 聚合数据
const aggregatedData = ref({
  total_records: 0,
  total_flow: 0,
  avg_speed: 0,
  avg_congestion: 0,
  congested_count: 0
})

// 车型分布
const vehicleDistribution = ref([])
const vehicleColors = ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C', '#909399']

// TOP 拥堵路口
const topIntersections = ref([])

// 车流量时序数据
const trafficTimeSeries = ref([])

// 数据状态
const isStale = computed(() => {
  if (!lastUpdateTime.value) return false
  return Date.now() - lastUpdateTime.value > staleThreshold
})

const statusText = computed(() => {
  if (loading.value) return '正在刷新...'
  if (!lastUpdateTime.value) return '等待数据...'
  const seconds = Math.floor((Date.now() - lastUpdateTime.value) / 1000)
  if (seconds < 5) return '数据已是最新'
  if (seconds < 60) return `数据更新于 ${seconds} 秒前`
  return `数据更新于 ${Math.floor(seconds / 60)} 分钟前`
})

// 获取拥堵颜色
const getCongestionColor = (level) => {
  if (level <= 0.3) return '#67C23A'
  if (level <= 0.6) return '#E6A23C'
  return '#F56C6C'
}

// 获取拥堵样式类
const getCongestionClass = (level) => {
  if (level <= 0.3) return 'level-good'
  if (level <= 0.6) return 'level-warning'
  return 'level-danger'
}

// 加载路口拥堵数据并计算道路拥堵
// 优化：dashboard 页面使用更短的时间范围（1小时），减少数据量
const loadIntersectionCongestion = async () => {
  try {
    // 使用 1 小时数据用于实时拥堵展示，减少查询数据量
    const flowData = await getAllRecentTrafficFlow(1)
    
    if (!Array.isArray(flowData) || flowData.length === 0) {
      console.log('[Dashboard] 暂无车流数据')
      return
    }
    
    // 构建路口ID到最新拥堵数据的映射
    const congestionMap = {}
    flowData.forEach(item => {
      const intersectionId = item.intersection_id
      const timestamp = new Date(item.timestamp)
      
      // 只保留最新的数据
      if (!congestionMap[intersectionId] || timestamp > new Date(congestionMap[intersectionId].timestamp)) {
        congestionMap[intersectionId] = {
          congestion_level: item.detection_data?.congestion_level ?? 0,
          avg_speed: item.detection_data?.avg_speed ?? 45,
          total_count: item.detection_data?.total_count ?? 0,
          timestamp: item.timestamp
        }
      }
    })
    
    intersectionCongestionMap.value = congestionMap
    console.log('[Dashboard] 加载路口拥堵数据:', Object.keys(congestionMap).length, '个路口')
  } catch (error) {
    console.error('[Dashboard] 获取路口拥堵数据失败:', error)
  }
}

// 加载路口和道路数据（不含拥堵数据，用于并行加载）
const loadIntersectionAndRoadData = async () => {
  try {
    const [intsRes, roadsRes] = await Promise.all([
      api.get('/intersections/'),
      api.get('/roads/')
    ])
    
    intersections.value = Array.isArray(intsRes) ? intsRes : (intsRes.intersections || [])
    roads.value = Array.isArray(roadsRes) ? roadsRes : (roadsRes.roads || [])
    
    // 更新统计数据
    statisticsData.value[0].value = intersections.value.length
    statisticsData.value[1].value = roads.value.length
  } catch (error) {
    console.error('加载路口道路数据失败:', error)
  }
}

// 加载设备数据
const loadDeviceData = async () => {
  try {
    // 尝试获取设备列表和统计
    const [devicesRes, statsRes] = await Promise.all([
      api.get('/devices/list').catch(() => ({ devices: [] })),
      api.get('/devices/statistics/summary').catch(() => ({}))
    ])
    
    const devicesList = devicesRes?.devices || devicesRes || []
    devices.value = Array.isArray(devicesList) ? devicesList : []
    
    // 计算在线设备数（根据最后心跳时间）
    const now = Date.now()
    const onlineDevices = devices.value.filter(d => {
      if (!d.last_heartbeat) return false
      const lastHeartbeat = new Date(d.last_heartbeat).getTime()
      return (now - lastHeartbeat) < 5 * 60 * 1000 // 5分钟内有心跳视为在线
    }).length
    
    statisticsData.value[2].value = statsRes?.total ?? devices.value.length
    statisticsData.value[3].value = statsRes?.online_count ?? statsRes?.online ?? onlineDevices
  } catch (error) {
    console.error('加载设备数据失败:', error)
    statisticsData.value[2].value = 0
    statisticsData.value[3].value = 0
  }
}

// 加载聚合统计数据
const loadAggregatedStats = async () => {
  chartLoading.value = true
  try {
    const response = await api.get(`/traffic/flow/aggregated`, {
      params: {
        hours: queryHours.value,
        group_by: queryHours.value > 48 ? 'hour' : 'hour',
        use_cache: true
      }
    })

    if (response) {
      // 更新汇总数据
      aggregatedData.value = {
        total_records: response.summary?.total_records || 0,
        total_flow: response.summary?.total_flow || 0,
        avg_speed: response.summary?.avg_speed || 0,
        avg_congestion: response.summary?.avg_congestion || 0,
        congested_count: response.summary?.congested_count || 0
      }

      // 更新车型分布
      vehicleDistribution.value = response.vehicle_types || []

      // 更新 TOP 路口
      topIntersections.value = response.top_intersections || []

      // 更新车流量时序数据
      trafficTimeSeries.value = response.time_series || []
      
      statisticsData.value[4].title = `近${queryHours.value}小时流量`
      statisticsData.value[4].value = Math.round(aggregatedData.value.total_flow)
    }
  } catch (error) {
    console.error('获取聚合统计数据失败:', error)
  } finally {
    chartLoading.value = false
  }
}

// 加载预警数据
const loadAlertData = async () => {
  try {
    const response = await api.get('/incidents/active')
    const allIncidents = Array.isArray(response) ? response : (response?.incidents || [])
    const cutoff = Date.now() - 24 * 60 * 60 * 1000
    incidents.value = allIncidents.filter(item => {
      const timestamp = item.created_at || item.start_time || item.updated_at
      const time = timestamp ? new Date(timestamp).getTime() : NaN
      return Number.isFinite(time) && time >= cutoff
    })
    statisticsData.value[5].value = incidents.value.length
  } catch (error) {
    console.error('获取预警数据失败:', error)
    statisticsData.value[5].value = 0
  }
}

// 刷新所有数据（并行加载优化）
const refreshData = async () => {
  loading.value = true
  try {
    // 并行加载所有数据：路口道路、设备统计、聚合统计、预警、拥堵数据
    await Promise.all([
      loadIntersectionAndRoadData(),
      loadDeviceData(),
      loadAggregatedStats(),
      loadAlertData(),
      loadIntersectionCongestion()  // 拥堵数据并行加载
    ])
    lastUpdateTime.value = Date.now()
  } catch (error) {
    console.error('刷新数据失败:', error)
  } finally {
    loading.value = false
  }
}

// 时间范围变更
const handleTimeRangeChange = (hours) => {
  queryHours.value = hours
  loadAggregatedStats()
}

// 路口点击
const handleIntersectionClick = (intersection) => {
  console.log('路口点击:', intersection)
  // 可以导航到路口详情页
  // router.push(`/admin/intersection/${intersection.id}`)
}

// 道路点击
const handleRoadClick = (road) => {
  console.log('道路点击:', road)
  // 可以导航到道路分析页
  // router.push(`/admin/traffic/road-analysis?road=${road.id}`)
}

// 设备筛选
const handleDeviceFilter = (status) => {
  console.log('设备筛选:', status)
  router.push('/admin/devices')
}

// 预警点击
const handleAlertClick = (type) => {
  console.log('预警类型:', type)
}

// 自动刷新
let autoRefreshTimer = null
const startAutoRefresh = () => {
  autoRefreshTimer = setInterval(() => {
    if (!loading.value) {
      loadAggregatedStats()
      loadAlertData()
      loadIntersectionCongestion() // 同时刷新拥堵数据
    }
  }, 60000) // 每分钟自动刷新
}

onMounted(async () => {
  await refreshData()
  startAutoRefresh()
})

onUnmounted(() => {
  if (autoRefreshTimer) {
    clearInterval(autoRefreshTimer)
  }
})

// ==================== AI 分析相关方法 ====================

const refreshAIAnalysis = async () => {
  aiLoading.value = true
  try {
    // 构建上下文数据
    const contextData = {
      total_intersections: intersections.value.length,
      top_congested: topIntersections.value.slice(0, 3),
      recent_incidents: incidents.value.length,
      time_range: queryHours.value + '小时'
    }

    const query = `基于以下数据给出交通分析：
- 路口数量：${contextData.total_intersections}
- 拥堵TOP3：${contextData.top_congested.map(i => i.intersection_id).join('、')}
- 活跃事故：${contextData.recent_incidents}起
- 时间范围：${contextData.time_range}

请给出简要分析、发现和建议。`

    const response = await agentQuery(query, sessionId.value, false, 5)

    // 解析响应构建分析结果
    aiAnalysis.value = {
      summary: response.answer || '分析完成',
      confidence: response.confidence || 0.8,
      findings: parseFindings(response.data_summary),
      suggestions: parseSuggestions(response.answer)
    }

  } catch (error) {
    console.error('AI分析失败:', error)
    ElMessage.error('AI分析失败，请稍后重试')
  } finally {
    aiLoading.value = false
  }
}

const parseFindings = (dataSummary) => {
  if (!dataSummary || !dataSummary.key_findings) return []
  return dataSummary.key_findings.slice(0, 4).map(f => ({
    type: f.type || 'info',
    title: f.intersection_name || f.name || '发现',
    description: f.congestion_index ? `拥堵指数: ${f.congestion_index}` : (f.text || f.description || ''),
    severity: f.congestion_index >= 0.7 ? 'warning' : (f.congestion_index >= 0.4 ? 'info' : 'success')
  }))
}

const parseSuggestions = (answer) => {
  if (!answer) return []
  // 简单提取建议
  const suggestions = []
  const patterns = [
    /建议[\s:：]*(.+?)(?:。|$)/g,
    /可以(.+?)优化/g,
    /建议(.+?)调整/g
  ]
  for (const pattern of patterns) {
    let match
    while ((match = pattern.exec(answer)) !== null && suggestions.length < 3) {
      suggestions.push(match[1].trim())
    }
  }
  return suggestions
}

const getConfidenceType = (confidence) => {
  if (confidence >= 0.8) return 'success'
  if (confidence >= 0.5) return 'warning'
  return 'danger'
}

const getFindingIcon = (type) => {
  const iconMap = {
    'congestion': 'Warning',
    'incident': 'WarningFilled',
    'ranking': 'TrendCharts',
    'summary': 'ChatDotRound',
    'report': 'Document',
    'signal': 'Timer',
    'info': 'InfoFilled'
  }
  return iconMap[type] || 'InfoFilled'
}

const openAgentDetail = () => {
  router.push('/admin/traffic/agent')
}
</script>

<style scoped>
.dashboard-container {
  padding: 16px;
  background: #f5f7fa;
  min-height: calc(100vh - 84px);
}

/* 数据状态栏 */
.data-status-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 16px;
  background: #fff;
  border-radius: 8px;
  margin-bottom: 16px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.05);
}

.status-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.status-text {
  font-size: 13px;
  color: #606266;
}

.status-right {
  display: flex;
  align-items: center;
}

/* 地图区域 */
.map-section {
  margin-bottom: 16px;
}

.map-wrapper {
  height: 320px;
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.05);
}

/* 统计卡片行 */
.stats-row {
  margin-bottom: 16px;
}

.stat-card {
  display: flex;
  align-items: center;
  padding: 16px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.05);
  margin-bottom: 16px;
  transition: all 0.3s ease;
  cursor: pointer;
}

.stat-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.1);
}

.stat-icon-wrapper {
  width: 48px;
  height: 48px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 14px;
  flex-shrink: 0;
}

.stat-icon-wrapper.icon-location {
  background: linear-gradient(135deg, #409eff 0%, #66b1ff 100%);
}

.stat-icon-wrapper.icon-road {
  background: linear-gradient(135deg, #67c23a 0%, #85ce61 100%);
}

.stat-icon-wrapper.icon-device {
  background: linear-gradient(135deg, #909399 0%, #b1b3b8 100%);
}

.stat-icon-wrapper.icon-online {
  background: linear-gradient(135deg, #67c23a 0%, #85ce61 100%);
}

.stat-icon-wrapper.icon-flow {
  background: linear-gradient(135deg, #e6a23c 0%, #ebb563 100%);
}

.stat-icon-wrapper.icon-alert {
  background: linear-gradient(135deg, #f56c6c 0%, #f78989 100%);
}

.stat-icon {
  font-size: 22px;
  color: #fff;
}

.stat-content {
  flex: 1;
  min-width: 0;
}

.stat-title {
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
  white-space: nowrap;
}

.stat-value {
  font-size: 22px;
  font-weight: bold;
  color: #303133;
  line-height: 1.2;
}

.stat-desc {
  font-size: 11px;
  color: #c0c4cc;
  margin-left: 2px;
}

/* 图表行 */
.chart-row {
  margin-bottom: 16px;
}

/* 底部卡片 */
.bottom-row {
  margin-bottom: 16px;
}

.card-panel {
  background: #fff;
  border-radius: 8px;
  padding: 16px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.05);
  margin-bottom: 16px;
  height: 280px;
  display: flex;
  flex-direction: column;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.panel-header h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

/* 车型分布 */
.vehicle-distribution {
  flex: 1;
  overflow-y: auto;
}

.distribution-item {
  margin-bottom: 14px;
}

.distribution-item:last-child {
  margin-bottom: 0;
}

.distribution-label {
  display: flex;
  align-items: center;
  margin-bottom: 6px;
  font-size: 13px;
}

.distribution-label .dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  margin-right: 8px;
  flex-shrink: 0;
}

.distribution-label .percentage {
  margin-left: auto;
  font-weight: 600;
  color: #303133;
}

.distribution-bar {
  height: 6px;
  background: #f0f0f0;
  border-radius: 3px;
  overflow: hidden;
}

.distribution-bar .bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.5s ease;
}

/* TOP 路口 */
.top-intersections {
  flex: 1;
  overflow-y: auto;
}

.top-item {
  display: flex;
  align-items: center;
  padding: 10px 0;
  border-bottom: 1px solid #f0f0f0;
}

.top-item:last-child {
  border-bottom: none;
}

.top-item .rank {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: bold;
  color: #fff;
  background: #909399;
  margin-right: 10px;
  flex-shrink: 0;
}

.top-item .rank.rank-1 {
  background: #F56C6C;
}

.top-item .rank.rank-2 {
  background: #E6A23C;
}

.top-item .rank.rank-3 {
  background: #67C23A;
}

.intersection-name {
  flex: 1;
  font-size: 13px;
  color: #303133;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-right: 8px;
}

.congestion-bar-wrapper {
  width: 60px;
  margin-right: 8px;
  flex-shrink: 0;
}

.congestion-bar {
  height: 6px;
  background: #f0f0f0;
  border-radius: 3px;
  overflow: hidden;
}

.congestion-bar .bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.5s ease;
}

.congestion-value {
  font-size: 12px;
  font-weight: 600;
  min-width: 40px;
  text-align: right;
}

.congestion-value.level-good {
  color: #67C23A;
}

.congestion-value.level-warning {
  color: #E6A23C;
}

.congestion-value.level-danger {
  color: #F56C6C;
}

/* 数据质量 */
.data-quality {
  flex: 1;
}

.quality-item {
  display: flex;
  justify-content: space-between;
  padding: 10px 0;
  border-bottom: 1px solid #f0f0f0;
}

.quality-item:last-child {
  border-bottom: none;
}

.quality-item .label {
  color: #909399;
  font-size: 13px;
}

.quality-item .value {
  color: #303133;
  font-weight: 600;
  font-size: 13px;
}

/* 空状态 */
.empty-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #909399;
  gap: 8px;
}

.empty-state .el-icon {
  font-size: 40px;
}

/* AI 分析卡片 */
.ai-analysis-card {
  background: #ffffff;
  border-radius: 12px;
  padding: 20px;
  margin-top: 16px;
  color: #303133;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
  border: 1px solid #ebeef5;
}

.ai-analysis-card .card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.ai-analysis-card .header-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.ai-analysis-card .header-actions {
  display: flex;
  gap: 8px;
}

.ai-analysis-card .header-actions .el-button {
  color: #606266;
}

.ai-analysis-card .header-actions .el-button:hover {
  color: #409eff;
}

.ai-analysis-card .card-content {
  background: #f5f7fa;
  border-radius: 10px;
  padding: 16px;
}

.ai-analysis-card .analysis-summary p {
  margin: 0 0 16px 0;
  font-size: 14px;
  line-height: 1.6;
  color: #606266;
}

.ai-analysis-card .findings-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}

.ai-analysis-card .finding-item {
  display: flex;
  gap: 10px;
  padding: 12px;
  background: #ffffff;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid #ebeef5;
}

.ai-analysis-card .finding-item:hover {
  border-color: #409eff;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.15);
}

.ai-analysis-card .finding-icon {
  width: 36px;
  height: 36px;
  background: #ecf5ff;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: #409eff;
}

.ai-analysis-card .finding-content {
  flex: 1;
  min-width: 0;
}

.ai-analysis-card .finding-title {
  font-size: 13px;
  font-weight: 500;
  color: #303133;
  margin-bottom: 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ai-analysis-card .finding-detail {
  font-size: 12px;
  color: #909399;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ai-analysis-card .section-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: #606266;
  margin-bottom: 10px;
}

.ai-analysis-card .suggestions-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.ai-analysis-card .suggestion-tag {
  background: #f0f9eb !important;
  border-color: #e1f3d8 !important;
  color: #67c23a !important;
}

.ai-analysis-card .loading-state {
  min-height: 100px;
}

.ai-analysis-card .empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 100px;
  color: #909399;
}

.ai-analysis-card.ai-loading {
  animation: pulse-border 2s infinite;
}

@keyframes pulse-border {
  0%, 100% { border-color: #ebeef5; }
  50% { border-color: #409eff; }
}
</style>
