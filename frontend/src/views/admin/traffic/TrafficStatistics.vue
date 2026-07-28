<template>
  <div class="traffic-statistics-container">
    <!-- 顶部控制栏 -->
    <div class="control-bar">
      <el-select
        v-model="selectedIntersection"
        placeholder="选择路口"
        clearable
        style="width: 200px;"
        @change="handleIntersectionChange"
      >
        <el-option label="全部路口" value="" />
        <el-option
          v-for="item in intersections"
          :key="item.id"
          :label="item.name || item.id"
          :value="item.id"
        />
      </el-select>
      <el-select v-model="viewMode" style="width: 140px;" @change="handleViewModeChange">
        <el-option label="按天" value="byDay" />
        <el-option label="24小时" value="byHour" />
        <el-option label="过去24小时" value="recent24h" />
      </el-select>
      <el-date-picker
        v-if="viewMode === 'byHour'"
        v-model="selectedDate"
        type="date"
        placeholder="选择日期"
        style="width: 150px;"
        format="YYYY-MM-DD"
        value-format="YYYY-MM-DD"
        :clearable="false"
        @change="handleDateChange"
      />
      <el-select v-model="timeRange" style="width: 150px;" @change="handleTimeRangeChange">
        <el-option label="最近1天" :value="24" />
        <el-option label="最近7天" :value="168" />
        <el-option label="最近30天" :value="720" />
      </el-select>
      <el-button type="primary" :icon="Refresh" @click="loadData">刷新数据</el-button>
      <!-- 数据补全开关 -->
      <el-switch
        v-model="enableGapFill"
        active-text="补全缺失"
        inactive-text="原始"
        size="small"
        style="margin-left: 8px;"
        @change="handleGapFillChange"
      />
      <!-- 多维度对比新增控件 -->
      <el-divider direction="vertical" />
      <el-select
        v-model="compareMode"
        placeholder="对比模式"
        style="width: 140px;"
        @change="handleCompareModeChange"
      >
        <el-option label="无对比" :value="''" />
        <el-option label="同比对比" value="yoy" />
        <el-option label="环比对比" value="qoq" />
        <el-option label="高峰vs平峰" value="peak" />
      </el-select>
      <el-select
        v-if="compareMode === 'multi'"
        v-model="selectedIntersections"
        multiple
        placeholder="选择对比路口"
        style="width: 240px;"
        @change="handleMultiIntersectionsChange"
      >
        <el-option
          v-for="item in intersections"
          :key="item.id"
          :label="item.name || item.id"
          :value="item.id"
        />
      </el-select>
    </div>

    <!-- 数据状态栏 -->
    <div class="data-status-bar">
      <div class="status-left">
        <el-icon v-if="tableLoading" class="is-loading" color="#409EFF">
          <Loading />
        </el-icon>
        <el-icon v-else-if="isStale" color="#E6A23C"><WarningFilled /></el-icon>
        <el-icon v-else color="#67C23A"><CircleCheckFilled /></el-icon>
        <span class="status-text">{{ statusText }}</span>
      </div>
      <div class="status-right">
        <el-switch
          v-model="autoRefreshEnabled"
          active-text="自动刷新"
          inactive-text="手动"
          size="small"
          @change="handleAutoRefreshChange"
        />
        <el-progress
          v-if="autoRefreshEnabled && !tableLoading"
          :percentage="refreshCountdown"
          :show-text="false"
          :stroke-width="3"
          class="refresh-progress"
        />
        <span v-if="autoRefreshEnabled && !tableLoading" class="countdown-text">{{ countdownSeconds }}s</span>
      </div>
    </div>

    <!-- 对比分析卡片 (同比/环比) -->
    <el-row :gutter="20" class="comparison-row" v-if="compareMode === 'yoy' || compareMode === 'qoq'">
      <el-col :span="24">
        <div class="chart-card">
          <div class="chart-header">
            <h3>
              {{ compareMode === 'yoy' ? '同比分析' : '环比分析' }}
              <el-tag type="info" size="small">
                {{ compareMode === 'yoy' ? '上周同期 vs 本周' : '昨日 vs 今日' }}
              </el-tag>
            </h3>
          </div>
          <div class="comparison-cards">
            <div class="comparison-item">
              <div class="comparison-label">平均流量</div>
              <div class="comparison-values">
                <span class="current">{{ comparisonData.flow.current }} 辆/h</span>
                <span class="previous">{{ comparisonData.flow.previous }} 辆/h</span>
              </div>
              <div class="comparison-change" :class="comparisonData.flow.change >= 0 ? 'up' : 'down'">
                <el-icon v-if="comparisonData.flow.change >= 0"><Top /></el-icon>
                <el-icon v-else><Bottom /></el-icon>
                {{ Math.abs(comparisonData.flow.change) }}%
              </div>
            </div>
            <div class="comparison-item">
              <div class="comparison-label">平均速度</div>
              <div class="comparison-values">
                <span class="current">{{ comparisonData.speed.current }} km/h</span>
                <span class="previous">{{ comparisonData.speed.previous }} km/h</span>
              </div>
              <div class="comparison-change" :class="comparisonData.speed.change >= 0 ? 'up' : 'down'">
                <el-icon v-if="comparisonData.speed.change >= 0"><Top /></el-icon>
                <el-icon v-else><Bottom /></el-icon>
                {{ Math.abs(comparisonData.speed.change) }}%
              </div>
            </div>
            <div class="comparison-item">
              <div class="comparison-label">拥堵指数</div>
              <div class="comparison-values">
                <span class="current">{{ comparisonData.congestion.current.toFixed(2) }}</span>
                <span class="previous">{{ comparisonData.congestion.previous.toFixed(2) }}</span>
              </div>
              <div class="comparison-change" :class="comparisonData.congestion.change <= 0 ? 'up' : 'down'">
                <el-icon v-if="comparisonData.congestion.change <= 0"><Top /></el-icon>
                <el-icon v-else><Bottom /></el-icon>
                {{ Math.abs(comparisonData.congestion.change * 100).toFixed(1) }}%
              </div>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 高峰vs平峰分析卡片 -->
    <el-row :gutter="20" class="comparison-row" v-if="compareMode === 'peak'">
      <el-col :span="24">
        <div class="chart-card">
          <div class="chart-header">
            <h3>
              高峰 vs 平峰期对比
              <el-tag type="warning" size="small">
                高峰: 7-9时, 17-19时 | 平峰: 其余时段
              </el-tag>
            </h3>
          </div>
          <div class="peak-comparison">
            <div class="peak-section">
              <div class="peak-title">
                <el-icon color="#F56C6C"><Sunny /></el-icon>
                高峰时段
              </div>
              <div class="peak-stats">
                <div class="peak-stat">
                  <span class="stat-label">平均流量</span>
                  <span class="stat-value">{{ peakData.peak.flow }} 辆/h</span>
                </div>
                <div class="peak-stat">
                  <span class="stat-label">平均速度</span>
                  <span class="stat-value">{{ peakData.peak.speed }} km/h</span>
                </div>
                <div class="peak-stat">
                  <span class="stat-label">拥堵指数</span>
                  <span class="stat-value" :class="getCongestionClass(peakData.peak.congestion)">
                    {{ peakData.peak.congestion.toFixed(2) }}
                  </span>
                </div>
              </div>
            </div>
            <div class="peak-divider">
              <el-icon :size="32"><DArrowRight /></el-icon>
            </div>
            <div class="peak-section">
              <div class="peak-title">
                <el-icon color="#67C23A"><Moon /></el-icon>
                平峰时段
              </div>
              <div class="peak-stats">
                <div class="peak-stat">
                  <span class="stat-label">平均流量</span>
                  <span class="stat-value">{{ peakData.offpeak.flow }} 辆/h</span>
                </div>
                <div class="peak-stat">
                  <span class="stat-label">平均速度</span>
                  <span class="stat-value">{{ peakData.offpeak.speed }} km/h</span>
                </div>
                <div class="peak-stat">
                  <span class="stat-label">拥堵指数</span>
                  <span class="stat-value" :class="getCongestionClass(peakData.offpeak.congestion)">
                    {{ peakData.offpeak.congestion.toFixed(2) }}
                  </span>
                </div>
              </div>
            </div>
            <div class="peak-summary">
              <div class="summary-title">变化幅度</div>
              <div class="summary-item">
                <span>流量差异:</span>
                <span :class="peakData.flowDiff >= 0 ? 'up' : 'down'">
                  {{ peakData.flowDiff >= 0 ? '+' : '' }}{{ peakData.flowDiff }}%
                </span>
              </div>
              <div class="summary-item">
                <span>速度变化:</span>
                <span :class="peakData.speedDiff <= 0 ? 'up' : 'down'">
                  {{ peakData.speedDiff >= 0 ? '+' : '' }}{{ peakData.speedDiff }}%
                </span>
              </div>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 当前速度仪表盘 -->
    <el-row :gutter="20" class="speed-gauge-row">
      <el-col :xs="24" :sm="8">
        <div class="speed-gauge-card">
          <div class="gauge-title">当前平均速度</div>
          <el-progress
            type="dashboard"
            :percentage="currentSpeedPercentage"
            :color="speedColors"
            :width="160"
          >
            <template #default>
              <div class="gauge-content">
                <span class="gauge-value">{{ currentSpeed }}</span>
                <span class="gauge-unit">km/h</span>
              </div>
            </template>
          </el-progress>
          <div class="gauge-status" :class="'status-' + currentSpeedLevel">
            {{ currentSpeedStatus }}
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="8">
        <div class="speed-gauge-card">
          <div class="gauge-title">当前拥堵指数</div>
          <el-progress
            type="dashboard"
            :percentage="currentCongestionPercentage"
            :color="congestionColors"
            :width="160"
          >
            <template #default>
              <div class="gauge-content">
                <span class="gauge-value">{{ currentCongestion }}</span>
                <span class="gauge-unit"></span>
              </div>
            </template>
          </el-progress>
          <div class="gauge-status" :class="'status-' + currentCongestionLevel">
            {{ currentCongestionStatus }}
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="8">
        <div class="speed-gauge-card">
          <div class="gauge-title">流量强度指数</div>
          <el-progress
            type="dashboard"
            :percentage="currentFlowPercentage"
            :color="flowColors"
            :width="160"
          >
            <template #default>
              <div class="gauge-content">
                <span class="gauge-value">{{ currentFlowIntensity }}</span>
                <span class="gauge-unit">辆/h</span>
              </div>
            </template>
          </el-progress>
          <div class="gauge-status" :class="'status-' + currentFlowLevel">
            {{ currentFlowStatus }}
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 统计概览卡片 -->
    <el-row :gutter="20" class="statistics-cards">
      <el-col :xs="24" :sm="12" :lg="6" v-for="(item, index) in statisticsOverview" :key="index">
        <div class="statistic-card" :class="'card-' + item.type">
          <div class="stat-icon">
            <el-icon><component :is="item.icon" /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-title">{{ item.title }}</div>
            <div class="stat-value">
              {{ item.value }}
              <span class="stat-unit">{{ item.unit }}</span>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 趋势图和车型分布 -->
    <el-row :gutter="20" class="charts-row">
      <!-- 车流量趋势图 -->
      <el-col :xs="24" :lg="14">
        <div class="chart-card">
          <div class="chart-header">
            <h3>车流量趋势</h3>
            <el-tag v-if="rawData.length > 0" type="info" size="small">
              共 {{ rawData.length }} 条数据
            </el-tag>
          </div>
          <div class="chart-body">
            <div ref="trendChartRef" class="trend-chart"></div>
          </div>
        </div>
      </el-col>

      <!-- 车型分布饼图 -->
      <el-col :xs="24" :lg="10">
        <div class="chart-card">
          <div class="chart-header">
            <h3>车型分布</h3>
          </div>
          <div class="chart-body pie-section">
            <div ref="pieChartRef" class="pie-chart"></div>
            <div class="pie-legend">
              <div class="legend-item" v-for="item in vehicleTypeData" :key="item.name">
                <span class="legend-color" :style="{ backgroundColor: item.color }"></span>
                <span class="legend-name">{{ item.name }}</span>
                <span class="legend-value">{{ item.value }}%</span>
              </div>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 多路口对比图表 -->
    <el-row :gutter="20" class="charts-row" v-if="multiIntersectionData.length > 0">
      <el-col :span="24">
        <div class="chart-card">
          <div class="chart-header">
            <h3>
              多路口对比
              <el-tag type="info" size="small">
                {{ multiIntersectionData.length }} 个路口
              </el-tag>
            </h3>
          </div>
          <div class="chart-body">
            <div ref="multiChartRef" class="multi-chart"></div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 速度-流量散点图 -->
    <el-row :gutter="20" class="charts-row">
      <el-col :xs="24" :lg="12">
        <div class="chart-card">
          <div class="chart-header">
            <h3>速度-流量散点图</h3>
            <el-tag type="info" size="small">
              分析交通流状态
            </el-tag>
          </div>
          <div class="chart-body">
            <div ref="scatterChartRef" class="scatter-chart"></div>
          </div>
        </div>
      </el-col>

      <!-- 拥堵热力分布 -->
      <el-col :xs="24" :lg="12">
        <div class="chart-card">
          <div class="chart-header">
            <h3>拥堵指数分布</h3>
            <el-tag type="info" size="small">
              各路口拥堵情况
            </el-tag>
          </div>
          <div class="chart-body">
            <div ref="heatmapChartRef" class="heatmap-chart"></div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 路段排名和统计数据表格 -->
    <el-row :gutter="20" class="charts-row">
      <!-- 路段流量排名 -->
      <el-col :xs="24" :lg="10">
        <div class="chart-card">
          <div class="chart-header">
            <h3>路口流量排名 Top 10</h3>
          </div>
          <div class="chart-body">
            <div ref="rankChartRef" class="rank-chart"></div>
          </div>
        </div>
      </el-col>

      <!-- 统计数据表格 -->
      <el-col :xs="24" :lg="14">
        <div class="chart-card">
          <div class="chart-header">
            <h3>实时车流数据</h3>
            <div class="header-actions">
              <el-button type="success" size="small" :icon="Refresh" @click="loadData">刷新</el-button>
            </div>
          </div>
          <div class="table-container">
            <el-table
              :data="trafficTableData"
              stripe
              border
              height="320"
              v-loading="tableLoading"
            >
              <el-table-column prop="intersection_id" label="路口ID" width="140" show-overflow-tooltip />
              <el-table-column prop="timestamp" label="时间" width="160">
                <template #default="{ row }">
                  {{ formatTimestamp(row.timestamp) }}
                </template>
              </el-table-column>
              <el-table-column prop="total_count" label="总流量" width="100" align="right">
                <template #default="{ row }">
                  {{ Math.round((row.detection_data?.total_count || 0) * 12) }} 辆/h
                </template>
              </el-table-column>
              <el-table-column prop="avg_speed" label="平均速度" width="100" align="right">
                <template #default="{ row }">
                  {{ row.detection_data?.avg_speed || 0 }} km/h
                </template>
              </el-table-column>
              <el-table-column prop="congestion_level" label="拥堵指数" width="90" align="center">
                <template #default="{ row }">
                  <el-tag :type="getCongestionType(row.detection_data?.congestion_level)" size="small">
                    {{ (row.detection_data?.congestion_level || 0).toFixed(2) }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="status" label="状态" width="100">
                <template #default="{ row }">
                  <el-tag :type="getStatusType(row.detection_data?.congestion_level)" size="small">
                    {{ getStatusText(row.detection_data?.congestion_level) }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="per_road" label="道路流量" min-width="180">
                <template #default="{ row }">
                  <div class="per-road-cell">
                    <span
                      v-for="(flow, roadId) in row.detection_data?.per_road"
                      :key="roadId"
                      class="road-flow-tag"
                    >
                      {{ roadId }}: {{ Math.round(flow * 12) }} 辆/h
                    </span>
                  </div>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 时段分析 -->
    <el-row :gutter="20" class="charts-row">
      <el-col :xs="24">
        <div class="chart-card">
          <div class="chart-header">
            <h3>拥堵指数趋势</h3>
          </div>
          <div class="chart-body">
            <div ref="timeChartRef" class="time-chart"></div>
          </div>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onUnmounted, computed } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { getRecentTrafficFlow, getAllRecentTrafficFlow, getIntersections, getSimulatorConfigs, getAggregatedTrafficStats } from '@/api/traffic'

const Refresh = 'Refresh'
const Loading = 'Loading'

// 控制参数
const selectedIntersection = ref('')
const timeRange = ref(168)  // 默认最近7天
const viewMode = ref('byDay')  // 默认按天: byDay | byHour | recent24h
// 获取北京时间今天的日期字符串
const getBeijingDateString = () => {
  const now = new Date()
  const beijingTime = new Date(now.getTime() + 8 * 60 * 60 * 1000)  // UTC+8
  return `${beijingTime.getUTCFullYear()}-${String(beijingTime.getUTCMonth() + 1).padStart(2, '0')}-${String(beijingTime.getUTCDate()).padStart(2, '0')}`
}

const selectedDate = ref(getBeijingDateString())
const tableLoading = ref(false)
const rawData = ref([])
const intersections = ref([])
const simulatorConfigs = ref([])

// 图表引用
const trendChartRef = ref(null)
const pieChartRef = ref(null)
const rankChartRef = ref(null)
const timeChartRef = ref(null)
const multiChartRef = ref(null)
const scatterChartRef = ref(null)
const heatmapChartRef = ref(null)

let trendChart = null
let pieChart = null
let rankChart = null
let timeChart = null
let multiChart = null
let scatterChart = null
let heatmapChart = null
let refreshTimer = null

// 多维度对比相关
const compareMode = ref('')  // '' | 'yoy' | 'qoq' | 'peak' | 'multi'
const selectedIntersections = ref([])
const multiIntersectionData = ref([])

// 对比数据计算
const comparisonData = computed(() => {
  const data = rawData.value
  if (data.length === 0) {
    return {
      flow: { current: 0, previous: 0, change: 0 },
      speed: { current: 0, previous: 0, change: 0 },
      congestion: { current: 0, previous: 0, change: 0 }
    }
  }

  // 按时间分组计算当前周期
  const currentStats = calculatePeriodStats(data)

  // 根据对比模式计算上一个周期
  let previousStats = { flow: 0, speed: 0, congestion: 0 }
  if (compareMode.value === 'yoy') {
    // 同比：上周同期，需要请求更多历史数据
    // 这里用简化计算：用数据的前半部分作为"上一个周期"
    const midpoint = Math.floor(data.length / 2)
    const previousData = data.slice(0, midpoint)
    previousStats = calculatePeriodStats(previousData)
  } else if (compareMode.value === 'qoq') {
    // 环比：昨天同期
    const midpoint = Math.floor(data.length / 2)
    const previousData = data.slice(0, midpoint)
    previousStats = calculatePeriodStats(previousData)
  }

  // 计算变化百分比
  const flowChange = previousStats.flow > 0
    ? ((currentStats.flow - previousStats.flow) / previousStats.flow * 100).toFixed(1)
    : 0
  const speedChange = previousStats.speed > 0
    ? ((currentStats.speed - previousStats.speed) / previousStats.speed * 100).toFixed(1)
    : 0
  const congestionChange = currentStats.congestion - previousStats.congestion

  return {
    flow: { current: Math.round(currentStats.flow), previous: Math.round(previousStats.flow), change: parseFloat(flowChange) },
    speed: { current: Math.round(currentStats.speed), previous: Math.round(previousStats.speed), change: parseFloat(speedChange) },
    congestion: { current: currentStats.congestion, previous: previousStats.congestion, change: congestionChange }
  }
})

// 高峰vs平峰数据计算
const peakData = computed(() => {
  const data = rawData.value
  const PEAK_HOURS = [7, 8, 9, 17, 18, 19]  // 高峰时段

  let peakFlow = [], peakSpeed = [], peakCongestion = []
  let offpeakFlow = [], offpeakSpeed = [], offpeakCongestion = []

  data.forEach(item => {
    const date = parseTimestampUTC(item.timestamp)
    if (!date) return
    const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
    const hour = beijingTime.getUTCHours()
    const isPeak = PEAK_HOURS.includes(hour)

    const flow = (item.detection_data?.total_count || 0) * FLOW_MULTIPLIER
    const speed = item.detection_data?.avg_speed || 0
    const congestion = item.detection_data?.congestion_level || 0

    if (isPeak) {
      peakFlow.push(flow)
      peakSpeed.push(speed)
      peakCongestion.push(congestion)
    } else {
      offpeakFlow.push(flow)
      offpeakSpeed.push(speed)
      offpeakCongestion.push(congestion)
    }
  })

  const avgPeakFlow = peakFlow.length > 0 ? peakFlow.reduce((a, b) => a + b, 0) / peakFlow.length : 0
  const avgPeakSpeed = peakSpeed.length > 0 ? peakSpeed.reduce((a, b) => a + b, 0) / peakSpeed.length : 0
  const avgPeakCongestion = peakCongestion.length > 0 ? peakCongestion.reduce((a, b) => a + b, 0) / peakCongestion.length : 0

  const avgOffpeakFlow = offpeakFlow.length > 0 ? offpeakFlow.reduce((a, b) => a + b, 0) / offpeakFlow.length : 0
  const avgOffpeakSpeed = offpeakSpeed.length > 0 ? offpeakSpeed.reduce((a, b) => a + b, 0) / offpeakSpeed.length : 0
  const avgOffpeakCongestion = offpeakCongestion.length > 0 ? offpeakCongestion.reduce((a, b) => a + b, 0) / offpeakCongestion.length : 0

  const flowDiff = avgOffpeakFlow > 0 ? ((avgPeakFlow - avgOffpeakFlow) / avgOffpeakFlow * 100).toFixed(0) : 0
  const speedDiff = avgOffpeakSpeed > 0 ? ((avgPeakSpeed - avgOffpeakSpeed) / avgOffpeakSpeed * 100).toFixed(0) : 0

  return {
    peak: {
      flow: Math.round(avgPeakFlow),
      speed: Math.round(avgPeakSpeed),
      congestion: avgPeakCongestion
    },
    offpeak: {
      flow: Math.round(avgOffpeakFlow),
      speed: Math.round(avgOffpeakSpeed),
      congestion: avgOffpeakCongestion
    },
    flowDiff: parseFloat(flowDiff),
    speedDiff: parseFloat(speedDiff)
  }
})

// 计算周期统计
const calculatePeriodStats = (data) => {
  if (!data || data.length === 0) return { flow: 0, speed: 0, congestion: 0 }

  const totalFlow = data.reduce((sum, item) => sum + (item.detection_data?.total_count || 0), 0) * FLOW_MULTIPLIER
  const totalSpeed = data.reduce((sum, item) => sum + (item.detection_data?.avg_speed || 0), 0)
  const totalCongestion = data.reduce((sum, item) => sum + (item.detection_data?.congestion_level || 0), 0)

  return {
    flow: totalFlow / data.length,
    speed: totalSpeed / data.length,
    congestion: totalCongestion / data.length
  }
}

// 处理对比模式变化
const handleCompareModeChange = () => {
  if (compareMode.value === 'multi' && selectedIntersections.value.length > 0) {
    loadMultiIntersectionData()
  }
}

// 处理多路口选择变化
const handleMultiIntersectionsChange = () => {
  if (compareMode.value === 'multi' && selectedIntersections.value.length > 0) {
    loadMultiIntersectionData()
  }
}

// 加载多路口数据
const loadMultiIntersectionData = async () => {
  if (selectedIntersections.value.length === 0) {
    multiIntersectionData.value = []
    return
  }

  try {
    const promises = selectedIntersections.value.map(id =>
      getRecentTrafficFlow(id, timeRange.value)
    )
    const results = await Promise.all(promises)
    multiIntersectionData.value = results.map((data, idx) => ({
      intersection_id: selectedIntersections.value[idx],
      data: Array.isArray(data) ? data : []
    }))
    updateMultiChart()
  } catch (error) {
    console.error('加载多路口数据失败:', error)
  }
}

// 更新多路口对比图表
const updateMultiChart = () => {
  if (!multiChartRef.value || multiIntersectionData.value.length === 0) return

  if (!multiChart) {
    multiChart = echarts.init(multiChartRef.value)
  }

  // 按时间聚合各路口数据
  const timeMap = new Map()
  multiIntersectionData.value.forEach(intersection => {
    intersection.data.forEach(item => {
      const date = parseTimestampUTC(item.timestamp)
      if (!date) return
      const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
      const hour = String(beijingTime.getUTCHours()).padStart(2, '0') + ':00'
      const flow = (item.detection_data?.total_count || 0) * FLOW_MULTIPLIER

      if (!timeMap.has(hour)) {
        timeMap.set(hour, {})
      }
      timeMap.get(hour)[intersection.intersection_id] = flow
    })
  })

  const labels = Array.from(timeMap.keys()).sort()
  const series = multiIntersectionData.value.map((intersection, idx) => ({
    name: intersection.intersection_id,
    type: 'line',
    data: labels.map(label => intersection.data.length > 0 ? (timeMap.get(label)?.[intersection.intersection_id] || 0) : 0),
    smooth: true
  }))

  const colors = ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C', '#909399', '#5470c6']

  const option = {
    tooltip: { trigger: 'axis' },
    legend: { data: series.map(s => s.name), bottom: 0 },
    grid: { top: 30, left: 50, right: 30, bottom: 50 },
    xAxis: { type: 'category', data: labels },
    yAxis: { type: 'value', name: '车流量 (辆/h)' },
    series: series.map((s, idx) => ({
      ...s,
      itemStyle: { color: colors[idx % colors.length] }
    }))
  }

  multiChart.setOption(option)
}

// 数据状态相关
const autoRefreshEnabled = ref(true)
const refreshInterval = ref(30)  // 秒
const refreshCountdown = ref(100)
const countdownSeconds = ref(30)
const lastUpdateTime = ref(null)
const countdownTimer = ref(null)

// 数据补全开关
const enableGapFill = ref(false)

// 数据状态计算属性
const isStale = computed(() => {
  if (!lastUpdateTime.value) return false
  return Date.now() - lastUpdateTime.value > refreshInterval.value * 1000 * 2
})

const statusText = computed(() => {
  if (tableLoading.value) return '正在刷新...'
  if (!lastUpdateTime.value) return '等待数据...'
  const seconds = Math.floor((Date.now() - lastUpdateTime.value) / 1000)
  if (seconds < 5) return '数据已是最新'
  if (seconds < 60) return `数据更新于 ${seconds} 秒前`
  return `数据更新于 ${Math.floor(seconds / 60)} 分钟前`
})

// 开始倒计时
const startCountdown = () => {
  if (countdownTimer.value) clearInterval(countdownTimer.value)
  refreshCountdown.value = 100
  countdownSeconds.value = refreshInterval.value
  const step = 100  // 100ms 精度
  const totalSteps = refreshInterval.value * 1000 / step
  let currentStep = 0
  countdownTimer.value = setInterval(() => {
    currentStep++
    refreshCountdown.value = Math.round((1 - currentStep / totalSteps) * 100)
    countdownSeconds.value = Math.max(0, Math.ceil((totalSteps - currentStep) * step / 1000))
  }, step)
}

// 数据加载成功后调用
const onDataLoaded = () => {
  lastUpdateTime.value = Date.now()
  startCountdown()
}

// 处理自动刷新开关变化
const handleAutoRefreshChange = (enabled) => {
  if (enabled) {
    startCountdown()
    // 启动定时刷新
    if (refreshTimer) clearInterval(refreshTimer)
    refreshTimer = setInterval(() => {
      if (!tableLoading.value) {
        loadData()
      }
    }, refreshInterval.value * 1000)
  } else {
    // 停止定时刷新
    if (refreshTimer) {
      clearInterval(refreshTimer)
      refreshTimer = null
    }
    // 停止倒计时
    if (countdownTimer.value) {
      clearInterval(countdownTimer.value)
      countdownTimer.value = null
    }
    refreshCountdown.value = 100
    countdownSeconds.value = 0
  }
}

// 处理数据补全开关变化
const handleGapFillChange = () => {
  loadData()
}

// 获取所有路口（从路口表和模拟器配置）
const loadIntersections = async () => {
  try {
    const [intersectionRes, configRes] = await Promise.all([
      getIntersections({ limit: 100 }),
      getSimulatorConfigs({ is_active: true })
    ])
    
    // API拦截器已解包，响应格式可能是数组或 { total, intersections }
    const intersectionsList = intersectionRes?.intersections 
      ? intersectionRes.intersections 
      : (Array.isArray(intersectionRes) ? intersectionRes : [])
    const configsList = Array.isArray(configRes) ? configRes : []
    
    // 合并路口列表（去重）
    const intersectionMap = new Map()
    intersectionsList.forEach(item => {
      intersectionMap.set(item.id, item)
    })
    configsList.forEach(item => {
      if (!intersectionMap.has(item.intersection_id)) {
        intersectionMap.set(item.intersection_id, { id: item.intersection_id, name: item.intersection_id })
      }
    })
    
    intersections.value = Array.from(intersectionMap.values())
    simulatorConfigs.value = configsList

    // 默认选择 BM1684 演示路口（ID: I1776491680801），不在列表里则回退到第一个路口
    if (!selectedIntersection.value && intersections.value.length > 0) {
      const demoId = 'I1776491680801'
      const exists = intersections.value.some(i => i.id === demoId)
      selectedIntersection.value = exists ? demoId : intersections.value[0].id
    }
  } catch (error) {
    console.error('加载路口列表失败:', error)
  }
}

// 初始加载：先路口、再数据（保证默认选中路口后数据正确）
const init = async () => {
  await loadIntersections()
  await loadData()
}

onMounted(() => {
  init()
  // 设置定时刷新
  refreshTimer = setInterval(() => {
    if (!tableLoading.value) {
      loadData()
    }
  }, 60000) // 每分钟刷新
})

// 加载车流数据（优化版：优先使用聚合API）
const loadData = async () => {
  tableLoading.value = true
  try {
    // 计算精确的时间范围（确保完整天）
    const { startTime, endTime } = calculateTimeRange(timeRange.value)
    
    // 优先使用聚合API（后端已完成统计计算）
    const stats = await getAggregatedTrafficStats({
      intersection_id: selectedIntersection.value || null,
      start_time: startTime,
      end_time: endTime,
      group_by: viewMode.value === 'byDay' ? 'day' : (viewMode.value === 'recent24h' ? 'hour' : 'hour'),
      use_cache: true,
      fill_gaps: enableGapFill.value && !!selectedIntersection.value  // 只有选择了特定路口才补全
    })
    
    if (stats && stats.summary) {
      // 使用聚合API返回的数据
      rawData.value = stats.recent_data || []
      
      // 将聚合数据存储到全局供 computed 使用
      aggregatedStats.value = stats
      updateStatisticsFromAggregated(stats)
    } else {
      // 回退到旧的API
      let data
      if (selectedIntersection.value) {
        data = await getRecentTrafficFlow(selectedIntersection.value, timeRange.value)
      } else {
        data = await getAllRecentTrafficFlow(timeRange.value)
      }
      rawData.value = Array.isArray(data) ? data : []
      updateStatistics()
    }
    
    updateCharts()
    onDataLoaded()  // 更新数据状态
  } catch (error) {
    console.error('加载数据失败:', error)
    ElMessage.error('加载车流数据失败')
  } finally {
    tableLoading.value = false
  }
}

// 计算精确的时间范围（确保完整天）
const calculateTimeRange = (hours) => {
  // 获取当前北京时间
  const now = new Date()
  const beijingOffset = 8 * 60 * 60 * 1000
  const nowBeijing = new Date(now.getTime() + beijingOffset)
  
  // 今天的23:59:59作为结束时间
  const endTime = new Date(nowBeijing)
  endTime.setUTCHours(23, 59, 59, 999)
  
  // 计算天数（向上取整到整天）
  const days = Math.ceil(hours / 24)
  
  // 起点：N天前的00:00:00
  const startTime = new Date(nowBeijing)
  startTime.setUTCDate(startTime.getUTCDate() - days)
  startTime.setUTCHours(0, 0, 0, 0)
  
  // 格式化时间
  const formatTime = (d) => {
    return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}T${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}:${String(d.getUTCSeconds()).padStart(2, '0')}`
  }
  
  return {
    startTime: formatTime(startTime),
    endTime: formatTime(endTime)
  }
}

// 聚合统计数据存储
const aggregatedStats = ref(null)

// 从聚合数据更新统计（服务器端计算）
const updateStatisticsFromAggregated = (stats) => {
  // 这个函数实际上不再需要，因为统计已经由 computed 属性从 aggregatedStats 计算
}

// 单位转换常量：数据库存储的是 5 分钟间隔的数据，显示时需要乘以 12 转换为 辆/h
const FLOW_MULTIPLIER = 12

// 仪表盘颜色配置
const speedColors = [
  { color: '#67C23A', percentage: 60 },
  { color: '#E6A23C', percentage: 80 },
  { color: '#F56C6C', percentage: 100 }
]

const congestionColors = [
  { color: '#67C23A', percentage: 30 },
  { color: '#E6A23C', percentage: 60 },
  { color: '#F56C6C', percentage: 100 }
]

const flowColors = [
  { color: '#909399', percentage: 40 },
  { color: '#409EFF', percentage: 70 },
  { color: '#E6A23C', percentage: 90 },
  { color: '#F56C6C', percentage: 100 }
]

// 当前速度仪表盘数据
const currentSpeed = computed(() => {
  if (aggregatedStats.value && aggregatedStats.value.summary) {
    return Math.round(aggregatedStats.value.summary.avg_speed || 0)
  }
  if (rawData.value && rawData.value.length > 0) {
    const data = rawData.value.slice(-10)
    const total = data.reduce((sum, item) => sum + (item.detection_data?.avg_speed || 0), 0)
    return Math.round(total / data.length)
  }
  return 0
})

const currentSpeedPercentage = computed(() => {
  // 假设最大速度为 60 km/h
  return Math.min(100, (currentSpeed.value / 60) * 100)
})

const currentSpeedLevel = computed(() => {
  if (currentSpeed.value >= 40) return 'good'
  if (currentSpeed.value >= 25) return 'normal'
  return 'bad'
})

const currentSpeedStatus = computed(() => {
  if (currentSpeed.value >= 40) return '畅通'
  if (currentSpeed.value >= 25) return '正常'
  return '缓慢'
})

// 当前拥堵指数仪表盘数据
const currentCongestion = computed(() => {
  if (aggregatedStats.value && aggregatedStats.value.summary) {
    return (aggregatedStats.value.summary.avg_congestion || 0).toFixed(2)
  }
  if (rawData.value && rawData.value.length > 0) {
    const data = rawData.value.slice(-10)
    const total = data.reduce((sum, item) => sum + (item.detection_data?.congestion_level || 0), 0)
    return (total / data.length).toFixed(2)
  }
  return '0.00'
})

const currentCongestionPercentage = computed(() => {
  return Math.round(parseFloat(currentCongestion.value) * 100)
})

const currentCongestionLevel = computed(() => {
  const val = parseFloat(currentCongestion.value)
  if (val < 0.3) return 'good'
  if (val < 0.6) return 'normal'
  return 'bad'
})

const currentCongestionStatus = computed(() => {
  const val = parseFloat(currentCongestion.value)
  if (val < 0.3) return '畅通'
  if (val < 0.6) return '轻度拥堵'
  if (val < 0.8) return '拥堵'
  return '严重拥堵'
})

// 当前流量强度仪表盘数据
const currentFlowIntensity = computed(() => {
  if (aggregatedStats.value && aggregatedStats.value.summary) {
    const avgFlow = aggregatedStats.value.summary.total_records > 0
      ? aggregatedStats.value.summary.total_flow / aggregatedStats.value.summary.total_records : 0
    return Math.round(avgFlow * FLOW_MULTIPLIER)
  }
  if (rawData.value && rawData.value.length > 0) {
    const data = rawData.value.slice(-10)
    const avgCount = data.reduce((sum, item) => sum + (item.detection_data?.total_count || 0), 0) / data.length
    return Math.round(avgCount * FLOW_MULTIPLIER)
  }
  return 0
})

const currentFlowPercentage = computed(() => {
  // 假设最大流量为 500 辆/h
  return Math.min(100, (currentFlowIntensity.value / 500) * 100)
})

const currentFlowLevel = computed(() => {
  if (currentFlowIntensity.value < 150) return 'good'
  if (currentFlowIntensity.value < 300) return 'normal'
  return 'bad'
})

const currentFlowStatus = computed(() => {
  if (currentFlowIntensity.value < 150) return '低流量'
  if (currentFlowIntensity.value < 300) return '中流量'
  if (currentFlowIntensity.value < 400) return '高流量'
  return '饱和'
})

// 统计概览数据（优先使用聚合API的数据）
const statisticsOverview = computed(() => {
  // 如果有聚合数据，使用后端计算的结果
  if (aggregatedStats.value && aggregatedStats.value.summary) {
    const summary = aggregatedStats.value.summary
    // total_flow 是所有记录 total_count 的总和（辆/5分钟），需要计算平均值再转 辆/h
    const avgFlow = summary.total_records > 0 ? summary.total_flow / summary.total_records : 0
    return [
      { title: '平均流量', value: Math.round(avgFlow * FLOW_MULTIPLIER), unit: '辆/h', icon: 'Van', type: 'total' },
      { title: '平均速度', value: Math.round(summary.avg_speed), unit: 'km/h', icon: 'Odometer', type: 'speed' },
      { title: '拥堵路口', value: summary.congested_count, unit: '个', icon: 'Warning', type: 'congestion' },
      { title: '数据条数', value: summary.total_records, unit: '条', icon: 'Clock', type: 'peak' }
    ]
  }
  
  // 回退：使用前端计算的原始数据
  const data = rawData.value
  if (data.length === 0) {
    return [
      { title: '平均流量', value: 0, unit: '辆/h', icon: 'Van', type: 'total' },
      { title: '平均速度', value: 0, unit: 'km/h', icon: 'Odometer', type: 'speed' },
      { title: '拥堵路口', value: 0, unit: '个', icon: 'Warning', type: 'congestion' },
      { title: '数据条数', value: 0, unit: '条', icon: 'Clock', type: 'peak' }
    ]
  }

    // 计算统计数据
    // 注意：数据库存储的是 5 分钟间隔的车辆数，计算平均值后乘以 12 转换为 辆/h
    const avgFlow = data.reduce((sum, item) => sum + (item.detection_data?.total_count || 0), 0) / data.length * FLOW_MULTIPLIER
    const avgSpeed = data.reduce((sum, item) => sum + (item.detection_data?.avg_speed || 0), 0) / data.length
    const congestedCount = new Set(
      data.filter(item => (item.detection_data?.congestion_level || 0) > 0.6).map(item => item.intersection_id)
    ).size

  return [
    { title: '平均流量', value: Math.round(avgFlow), unit: '辆/h', icon: 'Van', type: 'total' },
    { title: '平均速度', value: Math.round(avgSpeed), unit: 'km/h', icon: 'Odometer', type: 'speed' },
    { title: '拥堵路口', value: congestedCount, unit: '个', icon: 'Warning', type: 'congestion' },
    { title: '数据条数', value: data.length, unit: '条', icon: 'Clock', type: 'peak' }
  ]
})

// 车型分布数据（优先使用聚合API的数据）
const vehicleTypeData = computed(() => {
  // 如果有聚合数据，使用后端计算的结果
  if (aggregatedStats.value && aggregatedStats.value.vehicle_types) {
    return aggregatedStats.value.vehicle_types.map((item, idx) => ({
      name: item.name,
      value: item.percentage,
      color: ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C'][idx] || '#909399'
    }))
  }
  
  // 回退：使用前端计算的原始数据
  const data = rawData.value
  if (data.length === 0) {
    return [
      { name: '小型车', value: 0, color: '#409EFF' },
      { name: '大型车', value: 0, color: '#67C23A' },
      { name: '公交车', value: 0, color: '#E6A23C' },
      { name: '摩托车', value: 0, color: '#F56C6C' }
    ]
  }

  // 聚合车型数据
  const totals = { car: 0, truck: 0, bus: 0, motorcycle: 0 }
  data.forEach(item => {
    const types = item.detection_data?.vehicle_types || {}
    totals.car = (totals.car || 0) + (types.car || 0)
    totals.truck = (totals.truck || 0) + (types.truck || 0)
    totals.bus = (totals.bus || 0) + (types.bus || 0)
    totals.motorcycle = (totals.motorcycle || 0) + (types.motorcycle || 0)
  })

  const grandTotal = totals.car + totals.truck + totals.bus + totals.motorcycle || 1

  return [
    { name: '小型车', value: Math.round((totals.car / grandTotal) * 100), color: '#409EFF' },
    { name: '大型车', value: Math.round((totals.truck / grandTotal) * 100), color: '#67C23A' },
    { name: '公交车', value: Math.round((totals.bus / grandTotal) * 100), color: '#E6A23C' },
    { name: '摩托车', value: Math.round((totals.motorcycle / grandTotal) * 100), color: '#F56C6C' }
  ]
})

// 表格数据
const trafficTableData = computed(() => {
  return rawData.value
    .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp))
    .slice(0, 50)
})

// 更新统计数据
const updateStatistics = () => {
  // 统计概览和车型分布通过 computed 自动更新
}

// 更新图表
const updateCharts = () => {
  initTrendChart()
  initPieChart()
  initRankChart()
  initCongestionChart()
  initScatterChart()
  initHeatmapChart()
}

// 获取拥堵指数颜色
const getCongestionType = (level) => {
  if (level === undefined || level === null) return 'info'
  if (level < 0.2) return 'success'
  if (level < 0.4) return 'success'
  if (level < 0.6) return 'warning'
  if (level < 0.8) return 'danger'
  return 'danger'
}

// 获取状态文本
const getStatusText = (level) => {
  if (level === undefined || level === null) return '未知'
  if (level < 0.2) return '畅通'
  if (level < 0.4) return '畅通'
  if (level < 0.6) return '轻度拥堵'
  if (level < 0.8) return '拥堵'
  return '严重拥堵'
}

// 获取状态类型
const getStatusType = (level) => {
  return getCongestionType(level)
}

// 格式化时间戳 - 使用北京时间显示
const formatTimestamp = (timestamp) => {
  if (!timestamp) return '-'
  const date = new Date(timestamp)
  return date.toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false
  })
}

// 按时间聚合数据
const formatBeijingHour = (date) => {
  // 将 UTC 时间转换为北京时间
  const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
  return `${String(beijingTime.getUTCHours()).padStart(2, '0')}:00`
}

const formatBeijingDateTime = (date) => {
  // 将 UTC 时间转换为北京时间
  const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
  return `${String(beijingTime.getUTCMonth() + 1).padStart(2, '0')}-${String(beijingTime.getUTCDate()).padStart(2, '0')} ${String(beijingTime.getUTCHours()).padStart(2, '0')}:${String(beijingTime.getUTCMinutes()).padStart(2, '0')}`
}

const formatBeijingDate = (date) => {
  // 将 UTC 时间转换为北京时间
  const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
  return `${beijingTime.getUTCMonth() + 1}月${beijingTime.getUTCDate()}日`
}

// 确保时间戳被当作UTC处理
const parseTimestampUTC = (timestamp) => {
  if (!timestamp) return null
  // 如果时间戳包含Z或+offset，直接解析
  if (typeof timestamp === 'string' && (timestamp.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(timestamp))) {
    return new Date(timestamp)
  }
  // 否则当作UTC时间处理（假设时间戳是UTC）
  const ts = typeof timestamp === 'string' ? timestamp + 'Z' : timestamp
  return new Date(ts)
}

// 将后端返回的标签转换为北京时间
// 后端返回的格式可能是 "2024-01-15 14:00" (UTC时间)
const convertToBeijingLabel = (label) => {
  if (!label) return label
  // 检查是否是日期时间格式
  const datetimeMatch = label.match(/^(\d{4})-(\d{2})-(\d{2})\s+(\d{2}):(\d{2})$/)
  if (datetimeMatch) {
    // 创建UTC时间并转换为北京时间
    const utcDate = new Date(Date.UTC(
      parseInt(datetimeMatch[1]),
      parseInt(datetimeMatch[2]) - 1,
      parseInt(datetimeMatch[3]),
      parseInt(datetimeMatch[4]),
      parseInt(datetimeMatch[5])
    ))
    const beijingTime = new Date(utcDate.getTime() + 8 * 60 * 60 * 1000)
    return `${String(beijingTime.getUTCMonth() + 1).padStart(2, '0')}-${String(beijingTime.getUTCDate()).padStart(2, '0')} ${String(beijingTime.getUTCHours()).padStart(2, '0')}:${String(beijingTime.getUTCMinutes()).padStart(2, '0')}`
  }
  // 日期格式 "2024-01-15"
  const dateMatch = label.match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (dateMatch) {
    const utcDate = new Date(Date.UTC(
      parseInt(dateMatch[1]),
      parseInt(dateMatch[2]) - 1,
      parseInt(dateMatch[3])
    ))
    const beijingTime = new Date(utcDate.getTime() + 8 * 60 * 60 * 1000)
    return `${beijingTime.getUTCMonth() + 1}月${beijingTime.getUTCDate()}日`
  }
  return label
}

const aggregateByTime = (data, mode = 'byDay') => {
  const grouped = {}
  data.forEach(item => {
    const date = parseTimestampUTC(item.timestamp)
    if (!date) return

    let key
    if (mode === 'byDay') {
      // 按天：显示 "1月1日" 格式
      key = formatBeijingDate(date)
    } else if (mode === 'byHour') {
      // 某天24小时：显示 "08:00" 格式
      key = formatBeijingHour(date)
    } else if (mode === 'recent24h') {
      // 过去24小时：显示 "01-02 08:00" 格式（更细粒度，按15分钟）
      const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
      const hours = beijingTime.getUTCHours()
      const minutes = beijingTime.getUTCMinutes()
      // 归到15分钟整点
      const minuteSlot = Math.floor(minutes / 15) * 15
      key = `${String(beijingTime.getUTCMonth() + 1).padStart(2, '0')}-${String(beijingTime.getUTCDate()).padStart(2, '0')} ${String(hours).padStart(2, '0')}:${String(minuteSlot).padStart(2, '0')}`
    }
    if (!grouped[key]) {
      grouped[key] = { total_count: 0, speed_sum: 0, count: 0 }
    }
    // 注意：数据库存储的是 5 分钟间隔的车辆数，需要乘以 12 转换为 辆/h
    grouped[key].total_count += (item.detection_data?.total_count || 0) * FLOW_MULTIPLIER
    grouped[key].speed_sum += item.detection_data?.avg_speed || 0
    grouped[key].count++
  })
  
  const labels = Object.keys(grouped).sort()
  const inData = labels.map(k => grouped[k].total_count)
  const avgSpeed = labels.map(k => Math.round(grouped[k].speed_sum / grouped[k].count))
  
  return { labels, inData, avgSpeed }
}

// 初始化趋势图
const initTrendChart = () => {
  if (!trendChartRef.value) return
  
  if (!trendChart) {
    trendChart = echarts.init(trendChartRef.value)
  }

  // 优先使用聚合API的时序数据（已按group_by聚合）
  if (aggregatedStats.value && aggregatedStats.value.time_series) {
    const timeSeries = aggregatedStats.value.time_series
    // 转换标签为北京时间
    const labels = timeSeries.map(item => {
      const label = item.label || item.timestamp
      // 如果是日期时间格式（如 "2024-01-15 14:00"），转换为北京时间
      return convertToBeijingLabel(label)
    })
    // 注意：数据库存储的是 5 分钟间隔的车辆数，需要乘以 12 转换为 辆/h
    const inData = timeSeries.map(item => Math.round(item.total_flow * FLOW_MULTIPLIER))
    const avgSpeed = timeSeries.map(item => Math.round(item.avg_speed))
    
    const option = {
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(255, 255, 255, 0.95)',
        borderColor: '#ddd',
        borderWidth: 1,
        textStyle: { color: '#333' }
      },
      legend: {
        data: ['车流量', '平均速度'],
        bottom: 0
      },
      grid: {
        top: 30,
        left: 50,
        right: 30,
        bottom: 50
      },
      xAxis: {
        type: 'category',
        data: labels,
        boundaryGap: viewMode.value === 'byDay',
        axisLabel: {
          rotate: labels.length > 12 ? 45 : 0
        }
      },
      yAxis: [
        {
          type: 'value',
          name: '车流量',
          position: 'left'
        },
        {
          type: 'value',
          name: '速度 (km/h)',
          position: 'right'
        }
      ],
      series: [
        {
          name: '车流量',
          type: 'bar',
          data: inData,
          itemStyle: { color: '#409EFF' },
          barWidth: viewMode.value === 'byDay' ? '50%' : '60%'
        },
        {
          name: '平均速度',
          type: 'line',
          yAxisIndex: 1,
          data: avgSpeed,
          itemStyle: { color: '#67C23A' },
          lineStyle: { width: 2 },
          smooth: true
        }
      ]
    }
    trendChart.setOption(option, true)
    return
  }

  // 回退：根据视图模式过滤数据
  let filteredData = rawData.value
  if (viewMode.value === 'byHour' && selectedDate.value) {
    // 某天24小时：只显示选中日期的数据（使用北京时间过滤）
    filteredData = rawData.value.filter(item => {
      const date = parseTimestampUTC(item.timestamp)
      if (!date) return false
      // 转换为北京时间进行比较
      const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
      const dateStr = `${beijingTime.getUTCFullYear()}-${String(beijingTime.getUTCMonth() + 1).padStart(2, '0')}-${String(beijingTime.getUTCDate()).padStart(2, '0')}`
      return dateStr === selectedDate.value
    })
  }

  const { labels, inData, avgSpeed } = aggregateByTime(filteredData, viewMode.value)
  
  if (labels.length === 0) {
    labels.push('暂无数据')
    inData.push(0)
    avgSpeed.push(0)
  }

  const option = {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#ddd',
      borderWidth: 1,
      textStyle: { color: '#333' }
    },
    legend: {
      data: ['车流量', '平均速度'],
      bottom: 0
    },
    grid: {
      top: 30,
      left: 50,
      right: 30,
      bottom: 50
    },
    xAxis: {
      type: 'category',
      data: labels,
      boundaryGap: viewMode.value === 'byDay',
      axisLabel: {
        rotate: viewMode.value === 'recent24h' ? 45 : 0
      }
    },
    yAxis: [
      {
        type: 'value',
        name: '车流量',
        position: 'left'
      },
      {
        type: 'value',
        name: '速度 (km/h)',
        position: 'right'
      }
    ],
    series: [
      {
        name: '车流量',
        type: 'bar',
        data: inData,
        itemStyle: { color: '#409EFF' },
        barWidth: viewMode.value === 'byDay' ? '50%' : '60%'
      },
      {
        name: '平均速度',
        type: 'line',
        yAxisIndex: 1,
        data: avgSpeed,
        smooth: true,
        itemStyle: { color: '#67C23A' }
      }
    ]
  }

  trendChart.setOption(option)
}

// 初始化车型分布饼图
const initPieChart = () => {
  if (!pieChartRef.value) return
  
  if (!pieChart) {
    pieChart = echarts.init(pieChartRef.value)
  }

  const option = {
    tooltip: {
      trigger: 'item',
      formatter: '{b}: {c}%'
    },
    series: [
      {
        type: 'pie',
        radius: ['45%', '70%'],
        center: ['50%', '50%'],
        avoidLabelOverlap: true,
        itemStyle: {
          borderRadius: 6,
          borderColor: '#fff',
          borderWidth: 2
        },
        label: {
          show: true,
          position: 'outside',
          formatter: '{b}\n{c}%'
        },
        emphasis: {
          label: {
            show: true,
            fontSize: 14,
            fontWeight: 'bold'
          }
        },
        data: vehicleTypeData.value
      }
    ]
  }

  pieChart.setOption(option)
}

// 初始化路口排名图
const initRankChart = () => {
  if (!rankChartRef.value) return
  
  if (!rankChart) {
    rankChart = echarts.init(rankChartRef.value)
  }

  // 优先使用聚合API的Top10数据
  if (aggregatedStats.value && aggregatedStats.value.top_intersections) {
    const topList = aggregatedStats.value.top_intersections
    const roads = topList.map(item => item.intersection_id.substring(0, 12) + (item.intersection_id.length > 12 ? '...' : ''))
    // total_flow 是累计值，record_count 是记录数，计算平均值后转 辆/h
    const data = topList.map(item => {
      const avgFlow = item.record_count > 0 ? item.total_flow / item.record_count : 0
      return Math.round(avgFlow * FLOW_MULTIPLIER)
    })

    const option = {
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' }
      },
      grid: {
        top: 10,
        left: 10,
        right: 30,
        bottom: 30,
        containLabel: true
      },
      xAxis: {
        type: 'value'
      },
      yAxis: {
        type: 'category',
        data: roads.reverse(),
        axisLabel: {
          fontSize: 10
        }
      },
      series: [
        {
          name: '总流量',
          type: 'bar',
          data: data.reverse(),
          itemStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
              { offset: 0, color: '#5470c6' },
              { offset: 1, color: '#91cc75' }
            ])
          },
          barWidth: '60%',
          label: {
            show: true,
            position: 'right',
            formatter: '{c}'
          }
        }
      ]
    }
    rankChart.setOption(option, true)
    return
  }

  // 回退：按路口分组统计
  const grouped = {}
  rawData.value.forEach(item => {
    const id = item.intersection_id
    if (!grouped[id]) {
      grouped[id] = { total_count: 0, count: 0 }
    }
    // 累加原始值（辆/5分钟），计算平均值时再转换
    grouped[id].total_count += (item.detection_data?.total_count || 0)
    grouped[id].count++
  })

  const sorted = Object.entries(grouped)
    .map(([id, data]) => ({
      id,
      avgFlow: Math.round(data.total_count / data.count)
    }))
    .sort((a, b) => b.avgFlow - a.avgFlow)
    .slice(0, 10)

  const roads = sorted.map(item => item.id.substring(0, 12) + (item.id.length > 12 ? '...' : ''))
  const data = sorted.map(item => item.avgFlow)

  if (roads.length === 0) {
    roads.push('暂无数据')
    data.push(0)
  }

  const option = {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: function(params) {
        const p = params[0]
        return `${p.name}<br/>平均流量: ${p.value} 辆/h`
      }
    },
    grid: {
      top: 20,
      left: 20,
      right: 80,
      bottom: 20,
      containLabel: true
    },
    xAxis: {
      type: 'value',
      name: '辆/h'
    },
    yAxis: {
      type: 'category',
      data: roads,
      inverse: true,
      axisLabel: { fontSize: 11 }
    },
    series: [
      {
        type: 'bar',
        data: data,
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
            { offset: 0, color: '#409EFF' },
            { offset: 1, color: '#67C23A' }
          ]),
          borderRadius: [0, 4, 4, 0]
        },
        label: {
          show: true,
          position: 'right',
          formatter: '{c}'
        }
      }
    ]
  }

  rankChart.setOption(option)
}

// 初始化速度-流量散点图
const initScatterChart = () => {
  if (!scatterChartRef.value) return

  if (!scatterChart) {
    scatterChart = echarts.init(scatterChartRef.value)
  }

  // 准备散点数据
  const chartData = rawData.value.map(item => ({
    value: [
      (item.detection_data?.total_count || 0) * FLOW_MULTIPLIER, // x: 流量
      item.detection_data?.avg_speed || 0, // y: 速度
      item.detection_data?.congestion_level || 0 // r: 拥堵程度
    ],
    name: item.intersection_id
  })).filter(d => d.value[0] > 0 || d.value[1] > 0)

  if (chartData.length === 0) {
    // 无数据时显示空状态
    const option = {
      title: {
        text: '暂无数据',
        left: 'center',
        top: 'center',
        textStyle: { color: '#909399', fontSize: 14 }
      }
    }
    scatterChart.setOption(option)
    return
  }

  const option = {
    tooltip: {
      trigger: 'item',
      formatter: (params) => {
        return `${params.data.name}<br/>流量: ${params.value[0]} 辆/h<br/>速度: ${params.value[1]} km/h<br/>拥堵: ${(params.value[2] * 100).toFixed(0)}%`
      }
    },
    grid: {
      top: 30,
      left: 60,
      right: 30,
      bottom: 50
    },
    xAxis: {
      type: 'value',
      name: '流量 (辆/h)',
      nameLocation: 'middle',
      nameGap: 30,
      axisLabel: { fontSize: 11 }
    },
    yAxis: {
      type: 'value',
      name: '速度 (km/h)',
      nameLocation: 'middle',
      nameGap: 40,
      axisLabel: { fontSize: 11 }
    },
    series: [
      {
        type: 'scatter',
        symbolSize: (val) => {
          return Math.max(8, Math.min(30, (val[2] || 0) * 50 + 8))
        },
        data: chartData,
        emphasis: {
          itemStyle: {
            borderColor: '#fff',
            borderWidth: 2
          }
        }
      }
    ]
  }

  scatterChart.setOption(option)
}

// 初始化拥堵热力分布图
const initHeatmapChart = () => {
  if (!heatmapChartRef.value) return

  if (!heatmapChart) {
    heatmapChart = echarts.init(heatmapChartRef.value)
  }

  // 按路口分组计算平均拥堵指数
  const congestionByIntersection = {}
  rawData.value.forEach(item => {
    const id = item.intersection_id
    if (!congestionByIntersection[id]) {
      congestionByIntersection[id] = { total: 0, count: 0 }
    }
    congestionByIntersection[id].total += item.detection_data?.congestion_level || 0
    congestionByIntersection[id].count++
  })

  const sortedIntersections = Object.entries(congestionByIntersection)
    .map(([id, data]) => ({
      id,
      avgCongestion: data.total / data.count
    }))
    .sort((a, b) => b.avgCongestion - a.avgCongestion)
    .slice(0, 10)

  if (sortedIntersections.length === 0) {
    // 无数据时显示空状态
    const option = {
      title: {
        text: '暂无数据',
        left: 'center',
        top: 'center',
        textStyle: { color: '#909399', fontSize: 14 }
      }
    }
    heatmapChart.setOption(option)
    return
  }

  const option = {
    tooltip: {
      position: 'top',
      formatter: (params) => {
        const item = sortedIntersections[params.data[1]]
        return `${item.id}<br/>拥堵指数: ${(item.avgCongestion * 100).toFixed(0)}%<br/>${getCongestionLabel(item.avgCongestion)}`
      }
    },
    grid: {
      top: 30,
      left: 100,
      right: 30,
      bottom: 30
    },
    xAxis: {
      type: 'category',
      data: ['拥堵指数'],
      splitArea: { show: false }
    },
    yAxis: {
      type: 'category',
      data: sortedIntersections.map(i => i.id.substring(0, 15) + (i.id.length > 15 ? '...' : '')),
      axisLabel: { fontSize: 11 }
    },
    visualMap: {
      min: 0,
      max: 1,
      calculable: true,
      orient: 'horizontal',
      left: 'center',
      bottom: 0,
      inRange: {
        color: ['#67C23A', '#E6A23C', '#F56C6C']
      }
    },
    series: [{
      type: 'heatmap',
      data: sortedIntersections.map((item, idx) => [0, idx, item.avgCongestion]),
      label: {
        show: true,
        formatter: (params) => (sortedIntersections[params.data[1]].avgCongestion * 100).toFixed(0) + '%'
      },
      emphasis: {
        itemStyle: {
          shadowBlur: 10,
          shadowColor: 'rgba(0, 0, 0, 0.5)'
        }
      }
    }]
  }

  heatmapChart.setOption(option)
}

// 获取拥堵标签
const getCongestionLabel = (level) => {
  if (level < 0.3) return '畅通'
  if (level < 0.5) return '轻度拥堵'
  if (level < 0.7) return '拥堵'
  return '严重拥堵'
}

// 初始化拥堵指数趋势图
const initCongestionChart = () => {
  if (!timeChartRef.value) return
  
  if (!timeChart) {
    timeChart = echarts.init(timeChartRef.value)
  }

  // 按时间排序并取最新的20条数据
  const sortedData = [...rawData.value]
    .sort((a, b) => {
      const dateA = parseTimestampUTC(a.timestamp)
      const dateB = parseTimestampUTC(b.timestamp)
      if (!dateA || !dateB) return 0
      return dateA - dateB
    })
    .slice(-20)

  const labels = sortedData.map(item => {
    const date = parseTimestampUTC(item.timestamp)
    if (!date) return '--:--'
    // 转换为北京时间
    const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
    return `${String(beijingTime.getUTCHours()).padStart(2, '0')}:${String(beijingTime.getUTCMinutes()).padStart(2, '0')}`
  })
  
  const congestionData = sortedData.map(item => (item.detection_data?.congestion_level || 0).toFixed(2))
  // 注意：数据库存储的是 5 分钟间隔的车辆数，需要乘以 12 转换为 辆/h
  const flowData = sortedData.map(item => Math.round((item.detection_data?.total_count || 0) * FLOW_MULTIPLIER))

  if (labels.length === 0) {
    labels.push('暂无数据')
    congestionData.push(0)
    flowData.push(0)
  }

  const option = {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#ddd',
      borderWidth: 1,
      textStyle: { color: '#333' },
      formatter: function(params) {
        let result = params[0].name + '<br/>'
        params.forEach(p => {
          // 车流量已转换为 辆/h
          result += `${p.marker} ${p.seriesName}: ${p.value}${p.seriesName === '拥堵指数' ? '' : ' 辆/h'}<br/>`
        })
        return result
      }
    },
    legend: {
      data: ['拥堵指数', '车流量'],
      bottom: 0
    },
    grid: {
      top: 30,
      left: 50,
      right: 30,
      bottom: 50
    },
    xAxis: {
      type: 'category',
      data: labels,
      boundaryGap: false
    },
    yAxis: [
      {
        type: 'value',
        name: '拥堵指数',
        min: 0,
        max: 1,
        axisLabel: {
          formatter: (val) => val.toFixed(1)
        }
      },
      {
        type: 'value',
        name: '车流量',
        position: 'right'
      }
    ],
    series: [
      {
        name: '拥堵指数',
        type: 'line',
        data: congestionData,
        smooth: true,
        itemStyle: { color: '#F56C6C' },
        markLine: {
          silent: true,
          lineStyle: { color: '#E6A23C', type: 'dashed' },
          data: [{ yAxis: 0.6, name: '预警线' }]
        }
      },
      {
        name: '车流量',
        type: 'bar',
        yAxisIndex: 1,
        data: flowData,
        itemStyle: { color: '#409EFF' }
      }
    ]
  }

  timeChart.setOption(option)
}

// 窗口调整
const handleResize = () => {
  trendChart?.resize()
  pieChart?.resize()
  rankChart?.resize()
  timeChart?.resize()
  multiChart?.resize()
}

// 路口选择变化
const handleIntersectionChange = () => {
  loadData()
}

// 时间范围变化
const handleTimeRangeChange = () => {
  loadData()
}

// 视图模式变化
const handleViewModeChange = () => {
  loadData()
}

// 日期变化（仅 byHour 模式）
const handleDateChange = () => {
  if (viewMode.value === 'byHour') {
    updateCharts()
  }
}

// 生命周期
onMounted(async () => {
  await init()
  
  // 启动自动刷新和倒计时
  startCountdown()
  refreshTimer = setInterval(() => {
    if (!tableLoading.value && autoRefreshEnabled.value) {
      loadData()
    }
  }, refreshInterval.value * 1000)
  
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  if (refreshTimer) clearInterval(refreshTimer)
  if (countdownTimer.value) clearInterval(countdownTimer.value)
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose()
  pieChart?.dispose()
  rankChart?.dispose()
  timeChart?.dispose()
  multiChart?.dispose()
  scatterChart?.dispose()
  heatmapChart?.dispose()
})
</script>

<style scoped>
.traffic-statistics-container {
  padding: 0;
}

/* 数据状态栏 */
.data-status-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 16px;
  background: #f5f7fa;
  border-radius: 6px;
  margin-bottom: 16px;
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
  gap: 12px;
}

.refresh-progress {
  width: 80px;
}

.countdown-text {
  font-size: 12px;
  color: #909399;
  min-width: 24px;
}

/* 对比分析样式 */
.comparison-row {
  margin-bottom: 20px;
}

.comparison-cards {
  display: flex;
  gap: 24px;
  padding: 16px 0;
}

.comparison-item {
  flex: 1;
  text-align: center;
  padding: 16px;
  background: #f5f7fa;
  border-radius: 8px;
}

.comparison-label {
  font-size: 14px;
  color: #909399;
  margin-bottom: 12px;
}

.comparison-values {
  display: flex;
  justify-content: center;
  gap: 16px;
  margin-bottom: 8px;
}

.comparison-values .current {
  font-size: 20px;
  font-weight: bold;
  color: #303133;
}

.comparison-values .previous {
  font-size: 16px;
  color: #909399;
  align-self: center;
}

.comparison-change {
  font-size: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
}

.comparison-change.up {
  color: #F56C6C;
}

.comparison-change.down {
  color: #67C23A;
}

/* 高峰vs平峰样式 */
.peak-comparison {
  display: flex;
  align-items: center;
  padding: 20px 0;
  gap: 24px;
}

.peak-section {
  flex: 1;
  padding: 20px;
  border-radius: 8px;
}

.peak-section:first-child {
  background: #fef0f0;
}

.peak-section:last-child {
  background: #f0f9eb;
}

.peak-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 16px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.peak-stats {
  display: flex;
  gap: 24px;
}

.peak-stat {
  text-align: center;
}

.stat-label {
  display: block;
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
}

.stat-value {
  font-size: 18px;
  font-weight: bold;
  color: #303133;
}

.peak-divider {
  color: #909399;
}

.peak-summary {
  min-width: 120px;
  text-align: center;
}

.summary-title {
  font-size: 14px;
  color: #909399;
  margin-bottom: 12px;
}

.summary-item {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 14px;
  margin-bottom: 8px;
}

.summary-item .up {
  color: #F56C6C;
}

.summary-item .down {
  color: #67C23A;
}

.multi-chart {
  height: 300px;
  width: 100%;
}

.control-bar {
  display: flex;
  gap: 16px;
  margin-bottom: 20px;
  align-items: center;
}

/* 统计概览卡片 */
.statistics-cards {
  margin-bottom: 20px;
}

/* 仪表盘样式 */
.speed-gauge-row {
  margin-bottom: 20px;
}

.speed-gauge-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 24px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  margin-bottom: 20px;
}

.gauge-title {
  font-size: 14px;
  color: #606266;
  margin-bottom: 16px;
}

.gauge-content {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.gauge-value {
  font-size: 28px;
  font-weight: 600;
  color: #303133;
}

.gauge-unit {
  font-size: 12px;
  color: #909399;
}

.gauge-status {
  margin-top: 12px;
  font-size: 14px;
  font-weight: 500;
  padding: 4px 16px;
  border-radius: 12px;
}

.gauge-status.status-good {
  color: #67C23A;
  background: rgba(103, 194, 58, 0.1);
}

.gauge-status.status-normal {
  color: #E6A23C;
  background: rgba(230, 162, 60, 0.1);
}

.gauge-status.status-bad {
  color: #F56C6C;
  background: rgba(245, 108, 108, 0.1);
}

.statistic-card {
  display: flex;
  align-items: center;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  margin-bottom: 20px;
  transition: all 0.3s ease;
}

.statistic-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.stat-icon {
  width: 60px;
  height: 60px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 20px;
  font-size: 28px;
  color: #fff;
}

.card-total .stat-icon {
  background: linear-gradient(135deg, #409EFF 0%, #66B1FF 100%);
}

.card-speed .stat-icon {
  background: linear-gradient(135deg, #409EFF 0%, #66B1FF 100%);
}

.card-congestion .stat-icon {
  background: linear-gradient(135deg, #409EFF 0%, #66B1FF 100%);
}

.card-peak .stat-icon {
  background: linear-gradient(135deg, #409EFF 0%, #66B1FF 100%);
}

.stat-content {
  flex: 1;
}

.stat-title {
  font-size: 14px;
  color: #909399;
  margin-bottom: 8px;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}

.stat-unit {
  font-size: 14px;
  font-weight: normal;
  color: #909399;
  margin-left: 4px;
}

/* 图表卡片 */
.charts-row {
  margin-bottom: 20px;
}

.chart-card {
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  padding: 20px;
  margin-bottom: 20px;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  padding-bottom: 15px;
  border-bottom: 1px solid #f0f0f0;
}

.chart-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.header-actions {
  display: flex;
  gap: 10px;
}

.chart-body {
  position: relative;
}

.trend-chart {
  height: 320px;
  width: 100%;
}

/* 饼图区域 */
.pie-section {
  display: flex;
  align-items: center;
  justify-content: space-around;
  padding: 20px 0;
}

.pie-chart {
  width: 220px;
  height: 220px;
}

.pie-legend {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 14px;
}

.legend-color {
  width: 14px;
  height: 14px;
  border-radius: 3px;
}

.legend-name {
  flex: 1;
  color: #606266;
}

.legend-value {
  font-weight: 600;
  color: #303133;
}

.scatter-chart {
  height: 300px;
  width: 100%;
}

.heatmap-chart {
  height: 300px;
  width: 100%;
}

.rank-chart {
  height: 320px;
  width: 100%;
}

.time-chart {
  height: 250px;
  width: 100%;
}

/* 表格容器 */
.table-container {
  margin-top: 10px;
}

/* 道路流量单元格 */
.per-road-cell {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.road-flow-tag {
  display: inline-block;
  padding: 2px 6px;
  background-color: #f0f2f5;
  border-radius: 4px;
  font-size: 11px;
  color: #606266;
}
</style>
