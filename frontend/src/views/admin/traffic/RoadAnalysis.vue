<template>
  <div class="road-analysis-container">
    <!-- 顶部控制栏 -->
    <div class="control-bar">
      <el-select
        v-model="selectedRoad"
        placeholder="选择道路"
        clearable
        style="width: 240px;"
        @change="handleRoadChange"
      >
        <el-option
          v-for="item in roads"
          :key="item.id"
          :label="item.name || item.id"
          :value="item.id"
        />
      </el-select>
      <el-select v-model="timeRange" style="width: 150px;" @change="handleTimeRangeChange">
        <el-option label="最近1天" :value="24" />
        <el-option label="最近7天" :value="168" />
      </el-select>
      <el-button type="primary" :icon="Refresh" @click="loadRoadData" :loading="loading">
        刷新数据
      </el-button>
    </div>

    <!-- 无数据提示 -->
    <el-empty v-if="!selectedRoad" description="请选择一条道路查看分析" />

    <!-- 道路概览卡片 -->
    <template v-if="selectedRoad && roadStats">
      <el-row :gutter="20" class="road-overview-row">
        <el-col :xs="24" :sm="12" :lg="8">
          <div class="road-card">
            <div class="road-card-icon total">
              <el-icon><MessageBox /></el-icon>
            </div>
            <div class="road-card-content">
              <div class="road-card-title">道路总流量</div>
              <div class="road-card-value">
                {{ roadStats.totalFlow }}
                <span class="unit">辆</span>
              </div>
            </div>
          </div>
        </el-col>
        <el-col :xs="24" :sm="12" :lg="8">
          <div class="road-card">
            <div class="road-card-icon flow">
              <el-icon><Van /></el-icon>
            </div>
            <div class="road-card-content">
              <div class="road-card-title">平均流量</div>
              <div class="road-card-value">
                {{ roadStats.avgFlow }}
                <span class="unit">辆/h</span>
              </div>
            </div>
          </div>
        </el-col>
        <el-col :xs="24" :sm="12" :lg="8">
          <div class="road-card">
            <div class="road-card-icon speed">
              <el-icon><Odometer /></el-icon>
            </div>
            <div class="road-card-content">
              <div class="road-card-title">平均速度</div>
              <div class="road-card-value">
                {{ roadStats.avgSpeed ?? '--' }}
                <span class="unit">km/h</span>
              </div>
            </div>
          </div>
        </el-col>
      </el-row>

      <!-- 道路级联视图 -->
      <el-row :gutter="20" class="cascade-row" v-if="roadInfo">
        <el-col :span="24">
          <div class="cascade-card">
            <div class="cascade-header">
              <h3>道路级联分析</h3>
              <el-tag v-if="roadStats.avgCongestion !== null" :type="getCongestionTagType(roadStats.avgCongestion)">
                {{ getCongestionText(roadStats.avgCongestion) }}
              </el-tag>
              <el-tag v-else type="info">暂无拥堵数据</el-tag>
            </div>
            <div class="cascade-visual">
              <div class="road-visual">
                <div class="intersection-node start">
                  <div class="node-icon"><el-icon><Location /></el-icon></div>
                  <div class="node-info">
                    <div class="node-name">{{ roadInfo.start_intersection_id || '起点' }}</div>
                    <div class="node-flow">{{ roadStats.startFlow }} 辆/h</div>
                  </div>
                </div>

                <div class="road-body">
                  <div class="road-line" :style="{ background: getCongestionGradient(roadStats.avgCongestion) }">
                    <span class="road-name">{{ roadInfo.name || selectedRoad }}</span>
                    <span class="road-stats">拥堵: {{ roadStats.avgCongestion !== null ? roadStats.avgCongestion.toFixed(2) : '--' }}</span>
                  </div>
                  <div class="road-indicators">
                    <div class="indicator">
                      <div class="indicator-label">起点流量</div>
                      <div class="indicator-value">{{ roadStats.eastFlow }} 辆/h</div>
                    </div>
                    <div class="indicator">
                      <div class="indicator-label">终点流量</div>
                      <div class="indicator-value">{{ roadStats.westFlow }} 辆/h</div>
                    </div>
                  </div>
                </div>

                <div class="intersection-node end">
                  <div class="node-icon"><el-icon><Location /></el-icon></div>
                  <div class="node-info">
                    <div class="node-name">{{ roadInfo.end_intersection_id || '终点' }}</div>
                    <div class="node-flow">{{ roadStats.endFlow }} 辆/h</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </el-col>
      </el-row>

      <!-- 上下游路口关联分析 -->
      <el-row :gutter="20" class="updown-row" v-if="upstreamDownstreamData.length > 0">
        <el-col :span="24">
          <div class="cascade-card">
            <div class="cascade-header">
              <h3>上下游路口关联分析</h3>
            </div>
            <div class="updown-grid">
              <div class="updown-item upstream">
                <div class="updown-title">
                  <el-icon color="#409EFF"><Top /></el-icon>
                  上游路口
                </div>
                <div v-for="item in upstreamDownstreamData.filter(i => i.type === 'upstream')" :key="item.intersection_id" class="relation-item">
                  <span class="relation-name">{{ item.intersection_id }}</span>
                  <span class="relation-flow">{{ item.flow }} 辆/h</span>
                </div>
              </div>

              <div class="updown-divider">
                <div class="divider-arrow">→</div>
              </div>

              <div class="updown-item current">
                <div class="updown-title">
                  <el-icon color="#E6A23C"><Stopwatch /></el-icon>
                  当前道路
                </div>
                <div class="current-road">
                  <span>{{ roadInfo?.name || selectedRoad }}</span>
                </div>
              </div>

              <div class="updown-divider">
                <div class="divider-arrow">→</div>
              </div>

              <div class="updown-item downstream">
                <div class="updown-title">
                  <el-icon color="#67C23A"><Bottom /></el-icon>
                  下游路口
                </div>
                <div v-for="item in upstreamDownstreamData.filter(i => i.type === 'downstream')" :key="item.intersection_id" class="relation-item">
                  <span class="relation-name">{{ item.intersection_id }}</span>
                  <span class="relation-flow">{{ item.flow }} 辆/h</span>
                </div>
              </div>
            </div>
          </div>
        </el-col>
      </el-row>

      <!-- 道路流量趋势图 -->
      <el-row :gutter="20" class="chart-row" v-if="roadFlowData.length > 0">
        <el-col :span="24">
          <div class="chart-card">
            <div class="chart-header">
              <h3>道路流量趋势</h3>
            </div>
            <div ref="roadChartRef" class="road-chart"></div>
          </div>
        </el-col>
      </el-row>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import api from '@/utils/api'
import { getAllRecentTrafficFlow } from '@/api/traffic'
import { MessageBox, Van, Odometer, Location, Top, Bottom, Stopwatch, Refresh } from '@element-plus/icons-vue'

const FLOW_MULTIPLIER = 12

const selectedRoad = ref('')
const timeRange = ref(24)
const loading = ref(false)
const roads = ref([])
const roadInfo = ref(null)
const roadFlowData = ref([])
const upstreamDownstreamData = ref([])
const intersectionCongestionMap = ref({})

const roadChartRef = ref(null)
let roadChart = null

const roadStats = computed(() => {
  const empty = { totalFlow: 0, avgFlow: 0, avgSpeed: null, avgCongestion: null, startFlow: 0, endFlow: 0, eastFlow: 0, westFlow: 0 }
  if (!roadFlowData.value || roadFlowData.value.length === 0) return empty

  const data = roadFlowData.value
  const totalFlow = data.reduce((sum, item) => sum + Number(item.road_flow || 0), 0)
  const avgFlow = Math.round(totalFlow / data.length * FLOW_MULTIPLIER)

  let startFlow = 0, endFlow = 0
  data.forEach(item => {
    const flows = item.intersection_flows || {}
    if (roadInfo.value) {
      if (flows[roadInfo.value.start_intersection_id]) startFlow += flows[roadInfo.value.start_intersection_id]
      if (flows[roadInfo.value.end_intersection_id]) endFlow += flows[roadInfo.value.end_intersection_id]
    }
  })

  // 前端计算拥堵指数：取两端路口最新拥堵的最大值
  // （与 RoadManage.vue 的算法一致）
  const startCong = intersectionCongestionMap.value[roadInfo.value?.start_intersection_id]?.congestion_level
  const endCong = intersectionCongestionMap.value[roadInfo.value?.end_intersection_id]?.congestion_level
  const avgCongestion = (startCong == null && endCong == null) ? null : Math.max(startCong ?? 0, endCong ?? 0)

  // 前端计算平均速度：两端路口最新速度的平均值
  const startSpeed = intersectionCongestionMap.value[roadInfo.value?.start_intersection_id]?.avg_speed
  const endSpeed = intersectionCongestionMap.value[roadInfo.value?.end_intersection_id]?.avg_speed
  let avgSpeed = null
  if (startSpeed != null && endSpeed != null) avgSpeed = Math.round((startSpeed + endSpeed) / 2)
  else if (startSpeed != null) avgSpeed = Math.round(startSpeed)
  else if (endSpeed != null) avgSpeed = Math.round(endSpeed)

  return {
    totalFlow: Math.round(totalFlow),
    avgFlow,
    avgSpeed,
    avgCongestion,
    startFlow: Math.round(startFlow * FLOW_MULTIPLIER / data.length),
    endFlow: Math.round(endFlow * FLOW_MULTIPLIER / data.length),
    eastFlow: Math.round(startFlow * FLOW_MULTIPLIER / data.length),
    westFlow: Math.round(endFlow * FLOW_MULTIPLIER / data.length)
  }
})

const getCongestionTagType = (level) => {
  if (level < 0.3) return 'success'
  if (level < 0.5) return 'success'
  if (level < 0.7) return 'warning'
  return 'danger'
}

const getCongestionText = (level) => {
  if (level < 0.3) return '畅通'
  if (level < 0.5) return '良好'
  if (level < 0.7) return '轻度拥堵'
  return '拥堵'
}

const getCongestionGradient = (level) => {
  if (level === null || level === undefined) return 'linear-gradient(90deg, #909399, #c0c4cc)'
  if (level < 0.3) return 'linear-gradient(90deg, #67C23A, #85ce61)'
  if (level < 0.5) return 'linear-gradient(90deg, #409EFF, #66B1FF)'
  if (level < 0.7) return 'linear-gradient(90deg, #E6A23C, #ebb563)'
  return 'linear-gradient(90deg, #F56C6C, #f78989)'
}

const loadRoads = async () => {
  try {
    const response = await api.get('/roads/')
    roads.value = Array.isArray(response) ? response : []
    if (!selectedRoad.value && roads.value.length > 0) {
      selectedRoad.value = roads.value[0].id
      await loadRoadData()
    }
  } catch (error) {
    console.error('加载道路列表失败:', error)
  }
}

const loadCongestionMap = async () => {
  try {
    const flows = await getAllRecentTrafficFlow(1)
    if (!Array.isArray(flows) || flows.length === 0) return
    const map = {}
    flows.forEach(item => {
      const id = item.intersection_id
      if (!id) return
      const ts = new Date(item.timestamp)
      const existing = map[id]
      if (!existing || ts > new Date(existing.timestamp)) {
        map[id] = {
          congestion_level: item.detection_data?.congestion_level ?? null,
          avg_speed: item.detection_data?.avg_speed ?? null,
          timestamp: item.timestamp
        }
      }
    })
    intersectionCongestionMap.value = map
  } catch (e) {
    console.error('加载拥堵数据失败:', e)
  }
}

const loadRoadData = async () => {
  if (!selectedRoad.value) return
  loading.value = true
  try {
    const [roadResponse, flowResponse] = await Promise.all([
      api.get(`/roads/${selectedRoad.value}`),
      api.get(`/traffic/flow/roads/${selectedRoad.value}`, { params: { hours: timeRange.value } })
    ])
    roadInfo.value = roadResponse
    roadFlowData.value = flowResponse?.data || []
    await loadCongestionMap()
    calculateUpstreamDownstream()
    await nextTick()
    updateRoadChart()
  } catch (error) {
    console.error('加载道路数据失败:', error)
  } finally {
    loading.value = false
  }
}

const calculateUpstreamDownstream = () => {
  if (!roadInfo.value) {
    upstreamDownstreamData.value = []
    return
  }
  const result = []
  if (roadInfo.value.start_intersection_id) {
    result.push({ intersection_id: roadInfo.value.start_intersection_id, type: 'upstream', flow: roadStats.value.startFlow })
  }
  if (roadInfo.value.end_intersection_id) {
    result.push({ intersection_id: roadInfo.value.end_intersection_id, type: 'downstream', flow: roadStats.value.endFlow })
  }
  upstreamDownstreamData.value = result
}

const updateRoadChart = () => {
  if (!roadChartRef.value || roadFlowData.value.length === 0) return
  if (!roadChart) roadChart = echarts.init(roadChartRef.value)

  const data = roadFlowData.value.map(item => ({
    timestamp: item.timestamp,
    flow: (item.road_flow || 0) * FLOW_MULTIPLIER
  }))

  const labels = data.map(d => {
    try {
      const date = new Date(d.timestamp)
      const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
      return `${String(beijingTime.getUTCHours()).padStart(2, '0')}:${String(beijingTime.getUTCMinutes()).padStart(2, '0')}`
    } catch { return '--:--' }
  })

  roadChart.setOption({
    tooltip: { trigger: 'axis', formatter: '{b}: {c} 辆/h' },
    grid: { top: 30, left: 60, right: 30, bottom: 50 },
    xAxis: { type: 'category', data: labels, axisLabel: { rotate: 45 } },
    yAxis: { type: 'value', name: '流量 (辆/h)' },
    series: [{
      name: '道路流量',
      type: 'line',
      data: data.map(d => d.flow),
      smooth: true,
      areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(64, 158, 255, 0.3)' }, { offset: 1, color: 'rgba(64, 158, 255, 0.05)' }]) },
      itemStyle: { color: '#409EFF' }
    }]
  })
}

const handleResize = () => roadChart?.resize()

const handleRoadChange = () => {
  if (selectedRoad.value) loadRoadData()
  else { roadInfo.value = null; roadFlowData.value = []; upstreamDownstreamData.value = [] }
}

const handleTimeRangeChange = () => { if (selectedRoad.value) loadRoadData() }

onMounted(async () => { await loadRoads(); window.addEventListener('resize', handleResize) })
onUnmounted(() => { window.removeEventListener('resize', handleResize); roadChart?.dispose() })
</script>

<style scoped>
.road-analysis-container { padding: 0; }
.control-bar { display: flex; gap: 16px; margin-bottom: 20px; align-items: center; }

.road-overview-row, .cascade-row, .updown-row, .chart-row { margin-bottom: 20px; }

.road-card {
  display: flex; align-items: center; padding: 20px;
  background: #fff; border-radius: 8px; box-shadow: 0 2px 12px 0 rgba(0,0,0,0.1);
  margin-bottom: 16px; transition: all 0.3s ease;
}
.road-card:hover { transform: translateY(-3px); box-shadow: 0 4px 16px rgba(0,0,0,0.15); }

.road-card-icon {
  width: 56px; height: 56px; border-radius: 12px;
  display: flex; align-items: center; justify-content: center;
  margin-right: 16px; font-size: 24px; color: #fff;
}
.road-card-icon.total { background: linear-gradient(135deg, #409EFF 0%, #66B1FF 100%); }
.road-card-icon.flow { background: linear-gradient(135deg, #67C23A 0%, #85ce61 100%); }
.road-card-icon.speed { background: linear-gradient(135deg, #E6A23C 0%, #ebb563 100%); }

.road-card-title { font-size: 13px; color: #909399; margin-bottom: 6px; }
.road-card-value { font-size: 24px; font-weight: bold; color: #303133; }
.road-card-value .unit { font-size: 14px; font-weight: normal; color: #909399; margin-left: 4px; }

.cascade-card, .chart-card {
  background: #fff; border-radius: 8px; box-shadow: 0 2px 12px 0 rgba(0,0,0,0.1);
  padding: 20px; margin-bottom: 20px;
}
.cascade-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; padding-bottom: 15px; border-bottom: 1px solid #f0f0f0; }
.cascade-header h3 { margin: 0; font-size: 16px; color: #303133; }
.chart-header h3 { margin: 0; font-size: 16px; color: #303133; margin-bottom: 16px; }

.road-visual { display: flex; align-items: center; justify-content: space-between; padding: 20px 0; }

.intersection-node { display: flex; flex-direction: column; align-items: center; gap: 12px; min-width: 100px; }
.node-icon { width: 48px; height: 48px; border-radius: 50%; background: #409EFF; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 20px; }
.node-info { text-align: center; }
.node-name { font-size: 14px; font-weight: 600; color: #303133; margin-bottom: 4px; }
.node-flow { font-size: 13px; color: #606266; }

.road-body { flex: 1; padding: 0 20px; }
.road-line { height: 40px; border-radius: 20px; display: flex; align-items: center; justify-content: center; color: #fff; font-weight: 600; margin-bottom: 16px; }
.road-name { font-size: 14px; margin-right: 20px; }
.road-stats { font-size: 12px; opacity: 0.9; }

.road-indicators { display: flex; justify-content: space-around; }
.indicator { text-align: center; }
.indicator-label { font-size: 12px; color: #909399; margin-bottom: 4px; }
.indicator-value { font-size: 14px; font-weight: 600; color: #303133; }

.updown-grid { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.updown-item { flex: 1; padding: 16px; border-radius: 8px; min-height: 100px; }
.updown-item.upstream { background: #ecf5ff; }
.updown-item.downstream { background: #f0f9eb; }
.updown-item.current { background: #fdf6ec; min-width: 150px; }
.updown-title { font-size: 14px; font-weight: 600; color: #303133; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }

.relation-item { display: flex; align-items: center; gap: 8px; padding: 8px 0; border-bottom: 1px solid rgba(0,0,0,0.05); }
.relation-item:last-child { border-bottom: none; }
.relation-name { flex: 1; font-size: 13px; color: #303133; }
.relation-flow { font-size: 12px; color: #606266; }

.current-road { text-align: center; font-size: 14px; font-weight: 600; color: #303133; }

.updown-divider { display: flex; flex-direction: column; align-items: center; }
.divider-arrow { font-size: 20px; color: #909399; }

.road-chart { height: 250px; width: 100%; }
</style>
