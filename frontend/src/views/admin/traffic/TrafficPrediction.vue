<template>
  <div class="traffic-prediction-container">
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
      <el-select v-model="forecastPeriods" style="width: 150px;" @change="loadPrediction">
        <el-option label="预测30分钟" :value="6" />
        <el-option label="预测1小时" :value="12" />
        <el-option label="预测2小时" :value="24" />
      </el-select>
      <el-button type="primary" :icon="Refresh" @click="loadPrediction">刷新预测</el-button>
      <el-button type="success" :icon="Cpu" @click="trainModel" :loading="training">训练当前路口</el-button>
      <el-button type="warning" :icon="Lightning" @click="trainAllModels" :loading="trainingAll">训练所有路口</el-button>
    </div>

    <!-- 数据状态栏 -->
    <div class="data-status-bar">
      <div class="status-left">
        <el-icon v-if="isLoading" class="is-loading" color="#409EFF">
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
          v-if="autoRefreshEnabled && !isLoading"
          :percentage="Number(refreshCountdown) || 0"
          :show-text="false"
          :stroke-width="3"
          class="refresh-progress"
        />
        <span v-if="autoRefreshEnabled && !isLoading" class="countdown-text">{{ countdownSeconds }}s</span>
      </div>
    </div>

    <!-- 调度器状态栏 -->
    <el-row :gutter="20" class="status-row">
      <el-col :xs="24" :sm="12" :lg="6">
        <div class="status-card" :class="schedulerStatus.is_running ? 'status-running' : 'status-stopped'">
          <div class="status-icon">
            <el-icon :size="24"><component :is="schedulerStatus.is_running ? 'CircleCheck' : 'CircleClose'" /></el-icon>
          </div>
          <div class="status-content">
            <div class="status-label">调度器状态</div>
            <div class="status-value">{{ schedulerStatus.is_running ? '运行中' : '已停止' }}</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <div class="status-card">
          <div class="status-icon">
            <el-icon :size="24"><component :is="'Timer'" /></el-icon>
          </div>
          <div class="status-content">
            <div class="status-label">最后训练时间</div>
            <div class="status-value">{{ schedulerStatus.last_training_time ? formatTime(schedulerStatus.last_training_time) : '从未训练' }}</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <div class="status-card">
          <div class="status-icon">
            <el-icon :size="24"><component :is="'Box'" /></el-icon>
          </div>
          <div class="status-content">
            <div class="status-label">已训练模型数</div>
            <div class="status-value">{{ modelStatus.private_models_count }} 个</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <div class="status-card" :class="modelStatus.has_private_model ? 'status-trained' : 'status-untrained'">
          <div class="status-icon">
            <el-icon :size="24"><component :is="modelStatus.has_private_model ? 'CircleCheck' : 'Warning'" /></el-icon>
          </div>
          <div class="status-content">
            <div class="status-label">当前路口模型</div>
            <div class="status-value">{{ modelStatus.has_private_model ? '已训练' : '未训练' }}</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <div class="status-card" :class="modelStatus.version_mismatch ? 'status-stopped' : 'status-running'">
          <div class="status-icon">
            <el-icon :size="24"><component :is="modelStatus.version_mismatch ? 'Warning' : 'CircleCheck'" /></el-icon>
          </div>
          <div class="status-content">
            <div class="status-label">模型版本</div>
            <div class="status-value">v{{ modelStatus.feature_version || '未知' }}</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 训练进度提示 -->
    <el-row :gutter="20" class="status-row" v-if="trainingStatus.is_training === true">
      <el-col :xs="24">
        <div class="training-progress-card">
          <div class="training-header">
            <el-icon :size="20"><Loading /></el-icon>
            <span>训练中: {{ trainingStatus.current_intersection || '初始化...' }}</span>
          </div>
          <el-progress
            :percentage="Number(trainingStatus.progress) || 0"
            :format="(p) => `${p}% (${trainingStatus.trained || 0} 成功, ${trainingStatus.failed || 0} 失败)`"
            :striped="true"
            :striped-flow="true"
          />
          <div class="training-info">
            已处理 {{ trainingStatus.total > 0 ? Math.round(trainingStatus.total * trainingStatus.progress / 100) : 0 }} / {{ trainingStatus.total }} 个路口
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 预测概览卡片 -->
    <el-row :gutter="20" class="prediction-cards">
      <el-col :xs="24" :sm="12" :lg="6" v-for="(item, index) in predictionOverview" :key="index">
        <div class="prediction-card" :class="'card-' + item.type">
          <div class="card-icon">
            <el-icon><component :is="item.icon" /></el-icon>
          </div>
          <div class="card-content">
            <div class="card-title">{{ item.title }}</div>
            <div class="card-value">
              {{ item.value }}
              <span class="card-unit">{{ item.unit }}</span>
            </div>
            <div class="card-trend" :class="item.trend >= 0 ? 'trend-up' : 'trend-down'">
              <el-icon v-if="item.trend >= 0"><component :is="'Top'" /></el-icon>
              <el-icon v-else><component :is="'Bottom'" /></el-icon>
              <span>{{ Math.abs(item.trend) }}%</span>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 预测准确度分析 -->
    <el-row :gutter="20" class="charts-row">
      <el-col :xs="24">
        <div class="chart-card">
          <div class="chart-header">
            <h3>预测准确度分析</h3>
            <div class="accuracy-stats">
              <span class="stat-item">
                <span class="stat-label">准确度</span>
                <span class="stat-value accuracy-value">{{ predictionAccuracy.accuracy }}%</span>
              </span>
              <span class="stat-item">
                <span class="stat-label">MAE</span>
                <span class="stat-value">{{ predictionAccuracy.mae }} 辆</span>
              </span>
              <span class="stat-item">
                <span class="stat-label">RMSE</span>
                <span class="stat-value">{{ predictionAccuracy.rmse }} 辆</span>
              </span>
              <span class="stat-item">
                <span class="stat-label">样本</span>
                <span class="stat-value">{{ predictionAccuracy.sample_count }}</span>
              </span>
            </div>
          </div>
          <div class="chart-body">
            <div ref="accuracyChartRef" class="accuracy-chart"></div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 预测趋势图 -->
    <el-row :gutter="20" class="charts-row">
      <el-col :xs="24" :lg="16">
        <div class="chart-card">
          <div class="chart-header">
            <h3>车流量预测趋势</h3>
            <el-tag v-if="predictionType" type="info" size="small">
              预测方式: {{ predictionTypeLabel }}
            </el-tag>
          </div>
          <div class="chart-body">
            <ForecastTrendChart
              :historical-data="historicalData"
              :predictions="predictions"
              :forecast-periods="forecastPeriods"
              :prediction-type="predictionType"
              :loading="loading"
              class="trend-chart"
            />
          </div>
        </div>
      </el-col>

      <!-- 预警信息 -->
      <el-col :xs="24" :lg="8">
        <div class="chart-card">
          <div class="chart-header">
            <h3>预警信息</h3>
          </div>
          <div class="chart-body alert-section">
            <!-- 预警列表 - 无预警时显示空状态 -->
            <div v-if="alertAnalysis.alerts?.length === 0" class="no-alerts">
              <el-icon color="#67C23A" :size="32"><component :is="'CircleCheckFilled'" /></el-icon>
              <span>暂无预警信息</span>
            </div>
            <!-- 有预警时显示摘要和列表 -->
            <template v-else-if="alertAnalysis.alerts?.length">
              <!-- 预警摘要 -->
              <div v-if="alertAnalysis.summary" class="alert-summary">
                <div class="summary-header">
                  <span class="risk-badge" :class="'risk-' + alertAnalysis.summary.risk_level">
                    {{ riskLevelText }}
                  </span>
                  <span class="summary-stats">
                    <span v-if="alertAnalysis.critical_count > 0" class="stat critical">
                      {{ alertAnalysis.critical_count }} 严重
                    </span>
                    <span v-if="alertAnalysis.warning_count > 0" class="stat warning">
                      {{ alertAnalysis.warning_count }} 预警
                    </span>
                  </span>
                </div>
                <div v-if="alertAnalysis.summary.recommendations?.length" class="summary-recommendations">
                  <div v-for="(rec, idx) in alertAnalysis.summary.recommendations" :key="idx" class="recommendation-item">
                    <el-icon><component :is="'InfoFilled'" /></el-icon>
                    <span>{{ rec }}</span>
                  </div>
                </div>
              </div>

              <!-- 预警列表 -->
              <div class="alerts-list">
                <div v-for="(alert, idx) in alertAnalysis.alerts" :key="idx" class="alert-item enhanced" :class="'alert-' + alert.level">
                  <div class="alert-main">
                    <div class="alert-icon">
                      <el-icon v-if="alert.level === 'critical'" :size="20"><component :is="'WarnTriangleFilled'" /></el-icon>
                      <el-icon v-else-if="alert.level === 'warning'" :size="20"><component :is="'WarningFilled'" /></el-icon>
                      <el-icon v-else :size="20"><component :is="'InfoFilled'" /></el-icon>
                    </div>
                    <div class="alert-content">
                      <div class="alert-message">{{ alert.message }}</div>
                      <div class="alert-time">{{ formatTime(alert.timestamp) }}</div>
                    </div>
                    <div class="alert-dissipation" v-if="alert.estimated_dissipation_time">
                      <span class="time-label">预计消散</span>
                      <span class="time-value">{{ alert.estimated_dissipation_time }}分钟</span>
                    </div>
                  </div>

                  <!-- 根因分析 -->
                  <div v-if="alert.root_cause" class="alert-detail">
                    <div class="detail-section">
                      <span class="detail-label">拥堵原因:</span>
                      <span class="detail-value">{{ alert.root_cause.primary_cause }}</span>
                    </div>

                    <!-- 疏导建议 -->
                    <div v-if="alert.suggestions?.length" class="suggestions">
                      <div class="suggestions-title">疏导建议:</div>
                      <div v-for="(sug, sidx) in alert.suggestions" :key="sidx" class="suggestion-item" :class="'priority-' + sug.priority">
                        <span class="suggestion-order">{{ sug.order }}.</span>
                        <span class="suggestion-text">{{ sug.action }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </template>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 路口预测详情 -->
    <el-row :gutter="20" class="charts-row">
      <el-col :xs="24">
        <div class="chart-card">
          <div class="chart-header">
            <h3>预测详情</h3>
          </div>
          <div class="table-container">
            <el-table :data="predictionDetails" stripe border height="300" v-loading="loading">
              <el-table-column prop="timestamp" label="预测时间" width="180">
                <template #default="{ row }">
                  {{ formatTime(row.timestamp) }}
                </template>
              </el-table-column>
              <el-table-column prop="predicted_flow" label="预测流量" width="120" align="right">
                <template #default="{ row }">
                  {{ Math.round(row.predicted_flow * 12) }} 辆/h
                </template>
              </el-table-column>
              <el-table-column prop="congestion_level" label="拥堵指数" width="100" align="center">
                <template #default="{ row }">
                  <el-tag :type="getCongestionType(row.congestion_level)" size="small">
                    {{ (row.congestion_level || 0).toFixed(2) }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="status" label="状态" width="100">
                <template #default="{ row }">
                  <el-tag :type="getStatusType(row.congestion_level)" size="small">
                    {{ getStatusText(row.congestion_level) }}
                  </el-tag>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onUnmounted, computed, watch } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { getIntersections, getSimulatorConfigs, getTrafficForecast, trainPredictionModel, getRecentTrafficFlow, getSchedulerStatus, getPredictorStatus, triggerTraining, triggerAllTraining, getTrainingStatus, getPredictionAccuracy, getAlertAnalysis } from '@/api/traffic'
import ForecastTrendChart from '@/components/Charts/ForecastTrendChart.vue'

const Refresh = 'Refresh'
const Cpu = 'Cpu'
const Timer = 'Timer'
const Lightning = 'Lightning'
const Loading = 'Loading'

// 数据状态相关
const isLoading = ref(false)
const autoRefreshEnabled = ref(true)
const refreshInterval = ref(10)  // 秒
const refreshCountdown = ref(100)
const countdownSeconds = ref(10)
const lastUpdateTime = ref(null)
const countdownTimer = ref(null)

// 数据状态计算属性
const isStale = computed(() => {
  if (!lastUpdateTime.value) return false
  return Date.now() - lastUpdateTime.value > refreshInterval.value * 1000 * 2
})

const statusText = computed(() => {
  if (isLoading.value) return '正在刷新...'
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
  countdownSeconds.value = refreshInterval.value || 10
  const step = 100
  const totalSteps = ((refreshInterval.value || 10) * 1000) / step
  let currentStep = 0
  countdownTimer.value = setInterval(() => {
    currentStep++
    refreshCountdown.value = Math.max(0, Math.round((1 - currentStep / totalSteps) * 100))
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
    if (statusTimer) clearInterval(statusTimer)
    statusTimer = setInterval(async () => {
      await loadAllStatus()
      if (trainingStatus.value.is_training) {
        await loadTrainingStatus()
      }
    }, refreshInterval.value * 1000)
  } else {
    if (statusTimer) {
      clearInterval(statusTimer)
      statusTimer = null
    }
    if (countdownTimer.value) {
      clearInterval(countdownTimer.value)
      countdownTimer.value = null
    }
    refreshCountdown.value = 100
    countdownSeconds.value = 0
  }
}

// 控制参数
const selectedIntersection = ref('')
const forecastPeriods = ref(12)
const loading = ref(false)
const training = ref(false)
const trainingAll = ref(false)
const intersections = ref([])
const simulatorConfigs = ref([])
const predictions = ref([])
const historicalData = ref([])
const predictionType = ref('')
const currentFlow = ref(0)

// 调度器状态
const schedulerStatus = ref({
  is_running: false,
  last_training_time: null,
  jobs: []
})

// 模型状态
const modelStatus = ref({
  global_trained: false,
  private_models_count: 0,
  has_private_model: false,
  private_model_trained: false,
  intersection_data: {},
  model_version: '1.0',
  feature_version: '1.0',
  version_mismatch: false
})

// 训练任务状态
const trainingStatus = ref({
  is_training: false,
  progress: 0,
  total: 0,
  trained: 0,
  failed: 0,
  current_intersection: null,
  error: null
})

// 预测准确度数据
const predictionAccuracy = ref({
  accuracy: 0,
  mae: 0,
  rmse: 0,
  sample_count: 0,
  hourly_accuracy: [],
  recent_predictions: []
})

// 加载预测准确度
const loadPredictionAccuracy = async () => {
  try {
    const res = await getPredictionAccuracy({
      intersection_id: selectedIntersection.value || null,
      hours: 24
    })
    predictionAccuracy.value = {
      accuracy: Number(res?.accuracy) || 0,
      mae: Number(res?.mae) || 0,
      rmse: Number(res?.rmse) || 0,
      sample_count: Number(res?.sample_count) || 0,
      hourly_accuracy: res?.hourly_accuracy || [],
      recent_predictions: res?.recent_predictions || []
    }
    updateAccuracyChart()
  } catch (error) {
    console.error('加载预测准确度失败:', error)
  }
}

// 预警分析数据
const alertAnalysis = ref({
  alerts: [],
  total_alerts: 0,
  critical_count: 0,
  warning_count: 0,
  summary: null
})

// 风险等级文本
const riskLevelText = computed(() => {
  const level = alertAnalysis.value.summary?.risk_level
  if (level === 'high') return '高风险'
  if (level === 'medium') return '中风险'
  return '低风险'
})

// 加载预警分析
const loadAlertAnalysis = async () => {
  try {
    const res = await getAlertAnalysis({
      intersection_id: selectedIntersection.value || null,
      hours: 1
    })
    alertAnalysis.value = {
      alerts: res?.alerts || [],
      total_alerts: res?.total_alerts || 0,
      critical_count: res?.critical_count || 0,
      warning_count: res?.warning_count || 0,
      summary: res?.summary || null
    }
  } catch (error) {
    console.error('加载预警分析失败:', error)
  }
}

// 定时器
let statusTimer = null

// 图表引用
const accuracyChartRef = ref(null)
let accuracyChart = null

// 获取拥堵指数颜色
const getCongestionType = (level) => {
  if (level === undefined || level === null) return 'info'
  if (level < 0.2) return 'success'
  if (level < 0.4) return 'success'
  if (level < 0.6) return 'warning'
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

// 预测类型标签
const predictionTypeLabel = computed(() => {
  const labels = {
    'model': '模型预测',
    'similar_fallback': '相似路口预测',
    'default': '默认预测'
  }
  return labels[predictionType.value] || predictionType.value
})

// 格式化时间 - 使用北京时间显示
const formatTime = (timestamp) => {
  if (!timestamp) return '-'
  const date = new Date(timestamp)
  return date.toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  })
}

// 获取北京时间的小时数
const getBeijingHours = (date) => {
  const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
  return beijingTime.getUTCHours()
}

// 解析时间戳为 Date 对象
const parseTimestampUTC = (timestamp) => {
  if (!timestamp) return null
  try {
    // 直接使用 Date 构造函数，它能处理大多数格式
    // 包括: "2024-01-15T08:30:00+08:00", "2024-01-15T08:30:00Z", "2024-01-15T08:30:00"
    const date = new Date(timestamp)
    if (isNaN(date.getTime())) return null
    return date
  } catch (e) {
    console.error('时间戳解析失败:', timestamp, e)
    return null
  }
}

// 单位转换常量：数据库存储的是 5 分钟间隔的数据，显示时需要乘以 12 转换为 辆/h
const FLOW_MULTIPLIER = 12

// 预测概览数据
const predictionOverview = computed(() => {
  const preds = predictions.value
  if (preds.length === 0) {
    return [
      { title: '未来30分钟预测', value: '-', unit: '', icon: 'Clock', type: 'hour', trend: 0 },
      { title: '未来1小时预测', value: '-', unit: '', icon: 'Timer', type: 'three-hour', trend: 0 },
      { title: '高峰时段预测', value: '-', unit: '', icon: 'Sunrise', type: 'peak', trend: 0 },
      { title: '拥堵风险指数', value: '-', unit: '', icon: 'Warning', type: 'risk', trend: 0 }
    ]
  }

  // 获取当前流量值：优先使用图表中历史数据的最后一个值，如果没有则使用 currentFlow.value（已乘以 FLOW_MULTIPLIER）
  let currentFlowValue = 0
  if (historicalData.value && historicalData.value.length > 0) {
    const lastHistory = historicalData.value[historicalData.value.length - 1]
    currentFlowValue = Math.round((lastHistory.detection_data?.total_count || lastHistory.total_count || 0) * FLOW_MULTIPLIER)
  } else if (currentFlow.value > 0) {
    currentFlowValue = currentFlow.value * FLOW_MULTIPLIER
  }

  // 计算未来30分钟和1小时的平均流量
  // 注意：数据库存储的是 5 分钟间隔的车辆数（辆/5分钟），需要乘以 12 转换为 辆/h
  // 使用公式：预测流量 = 当前流量 * 0.8 + 预测流量 * 0.2
  const halfLen = Math.ceil(preds.length / 2)
  // 未来30分钟预测：前 halfLen 个预测值的平均（使用调整公式）
  const firstHalfAvg = preds.slice(0, halfLen).reduce((sum, p) => {
    const baseFlow = (p.predicted_flow || 0) * FLOW_MULTIPLIER
    return sum + baseFlow
  }, 0) / halfLen
  // 未来1小时预测：所有预测值的平均（使用调整公式）
  const allAvg = preds.reduce((sum, p) => {
    const baseFlow = (p.predicted_flow || 0) * FLOW_MULTIPLIER
    return sum + baseFlow
  }, 0) / preds.length

  const maxCongestion = Math.max(...preds.map(p => p.congestion_level || 0))
  const currentHour = getBeijingHours(new Date())

  // 计算变化趋势（与当前流量比较）
  const trend = currentFlowValue > 0 ? ((allAvg - currentFlowValue) / currentFlowValue * 100).toFixed(1) : 0

  // 预测高峰时段
  let peakTime = '暂无'
  const peakHours = [7, 8, 9, 17, 18, 19]
  for (const pred of preds) {
    const hour = getBeijingHours(parseTimestampUTC(pred.timestamp))
    if (hour && peakHours.includes(hour)) {
      peakTime = `${hour}:00-${hour + 2}:00`
      break
    }
  }

  return [
    { title: '未来30分钟预测', value: Math.round(firstHalfAvg), unit: '辆/h', icon: 'Clock', type: 'hour', trend: parseFloat(trend) },
    { title: '未来1小时预测', value: Math.round(allAvg), unit: '辆/h', icon: 'Timer', type: 'three-hour', trend: parseFloat(trend) },
    { title: '高峰时段预测', value: peakTime, unit: '', icon: 'Sunrise', type: 'peak', trend: 0 },
    { title: '拥堵风险指数', value: maxCongestion.toFixed(2), unit: '', icon: 'Warning', type: 'risk', trend: 0 }
  ]
})

// 预测详情表格数据
const predictionDetails = computed(() => {
  return predictions.value.map(p => ({
    ...p,
    status: getStatusText(p.congestion_level)
  }))
})

// 加载路口列表
const loadIntersections = async () => {
  try {
    const [intersectionRes, configRes] = await Promise.all([
      getIntersections({ limit: 100 }),
      getSimulatorConfigs({ is_active: true })
    ])

    const intersectionsList = Array.isArray(intersectionRes)
      ? intersectionRes
      : (intersectionRes.items || intersectionRes.intersections || intersectionRes.data || [])
    const configsList = Array.isArray(configRes) ? configRes : []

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

// 加载预测数据
const loadPrediction = async () => {
  if (!selectedIntersection.value) {
    ElMessage.warning('请先选择路口')
    return
  }

  loading.value = true
  console.log('########## loadPrediction 被调用 ##########')
  try {
    // 获取历史数据：历史时间段 = 预测时间段（如预测1小时，就取最近1小时历史）
    // forecastPeriods * 5分钟 = 预测总时长（分钟）
    const historyHours = (forecastPeriods.value * 5) / 60
    const historyRes = await getRecentTrafficFlow(selectedIntersection.value, Math.max(historyHours, 1))
    const historyData = Array.isArray(historyRes) ? historyRes : []
    
    // 清空旧数据
    historicalData.value = []
    currentFlow.value = 0
    
    if (historyData.length > 0) {
      const latest = historyData[0]
      currentFlow.value = latest.detection_data?.total_count || 0
      historicalData.value = historyData
      console.log('前端历史数据 (原始顺序):')
      historyData.slice(0, 5).forEach((d, i) => console.log(`  ${i+1}. ${d.timestamp}`))
    }

    // 获取预测
    const forecastRes = await getTrafficForecast(selectedIntersection.value, forecastPeriods.value, true)
    if (forecastRes) {
      predictions.value = forecastRes.predictions || []
      predictionType.value = forecastRes.prediction_type || ''
      console.log('前端预测数据:')
      predictions.value.slice(0, 3).forEach((p, i) => console.log(`  ${i+1}. ${p.timestamp}`))
    }

    onDataLoaded()
  } catch (error) {
    console.error('加载预测数据失败:', error)
    ElMessage.error('加载预测数据失败')
  } finally {
    loading.value = false
  }
}

// 训练模型
const trainModel = async () => {
  if (!selectedIntersection.value) {
    ElMessage.warning('请先选择路口')
    return
  }

  training.value = true
  try {
    await triggerTraining(selectedIntersection.value, 3)
    ElMessage.success('模型训练完成')
    await loadPrediction()
    await loadSchedulerStatus()
    await loadModelStatus()
  } catch (error) {
    console.error('训练模型失败:', error)
    ElMessage.error('训练模型失败: ' + (error.message || '未知错误'))
  } finally {
    training.value = false
  }
}

// 训练所有路口模型
const trainAllModels = async () => {
  trainingAll.value = true
  try {
    const res = await triggerAllTraining()
    if (res.success) {
      ElMessage.success('所有路口模型训练任务已在后台启动')
    } else {
      ElMessage.warning(res.message || '训练任务已在进行中')
    }
    await loadTrainingStatus()
    await loadSchedulerStatus()
    await loadModelStatus()
  } catch (error) {
    console.error('触发训练失败:', error)
    ElMessage.error('触发训练失败: ' + (error.message || '未知错误'))
  } finally {
    trainingAll.value = false
  }
}

// 加载调度器状态
const loadSchedulerStatus = async () => {
  try {
    const res = await getSchedulerStatus()
    schedulerStatus.value = res || {
      is_running: false,
      last_training_time: null,
      jobs: []
    }
  } catch (error) {
    console.error('加载调度器状态失败:', error)
    schedulerStatus.value = {
      is_running: false,
      last_training_time: null,
      jobs: []
    }
  }
}

// 加载模型状态
const loadModelStatus = async () => {
  try {
    const res = await getPredictorStatus(selectedIntersection.value)
    modelStatus.value = res || {
      global_trained: false,
      private_models_count: 0,
      has_private_model: false,
      private_model_trained: false,
      intersection_data: {}
    }
  } catch (error) {
    console.error('加载模型状态失败:', error)
    modelStatus.value = {
      global_trained: false,
      private_models_count: 0,
      has_private_model: false,
      private_model_trained: false,
      intersection_data: {}
    }
  }
}

// 加载训练任务状态
const loadTrainingStatus = async () => {
  try {
    const res = await getTrainingStatus()
    console.log('[训练状态] API 返回:', res)
    trainingStatus.value = {
      is_training: Boolean(res?.is_training),
      progress: Number(res?.progress) || 0,
      total: Number(res?.total) || 0,
      trained: Number(res?.trained) || 0,
      failed: Number(res?.failed) || 0,
      current_intersection: res?.current_intersection || null,
      error: res?.error || null
    }
  } catch (error) {
    console.error('加载训练状态失败:', error)
    trainingStatus.value = {
      is_training: false,
      progress: 0,
      total: 0,
      trained: 0,
      failed: 0,
      current_intersection: null,
      error: error?.message || null
    }
  }
}

// 更新准确度图表
const updateAccuracyChart = () => {
  if (!accuracyChartRef.value) return

  if (!accuracyChart) {
    accuracyChart = echarts.init(accuracyChartRef.value)
  }

  const hourlyData = predictionAccuracy.value.hourly_accuracy || []
  const hours = hourlyData.map(d => d.hour?.slice(-5) || '')
  const accuracies = hourlyData.map(d => d.accuracy || 0)

  // 预测vs实际的对比数据
  const recentPreds = predictionAccuracy.value.recent_predictions || []
  const predLabels = recentPreds.map(d => d.timestamp?.slice(-8) || '')
  const predValues = recentPreds.map(d => d.predicted || 0)
  const actualValues = recentPreds.map(d => d.actual || 0)

  // 检查是否有数据
  const hasData = hourlyData.length > 0 || recentPreds.length > 0

  if (!hasData) {
    const option = {
      title: {
        text: '暂无预测准确度数据',
        left: 'center',
        top: 'center',
        textStyle: { color: '#909399', fontSize: 14 }
      }
    }
    accuracyChart.setOption(option)
    return
  }

  const option = {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' }
    },
    legend: {
      data: ['小时准确度', '预测值', '实际值'],
      bottom: 0
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      top: '10%',
      containLabel: true
    },
    xAxis: [
      {
        type: 'category',
        data: hours.length > 0 ? hours : predLabels,
        name: '时间',
        axisLabel: { rotate: 45 }
      }
    ],
    yAxis: [
      {
        type: 'value',
        name: '准确度 (%)',
        min: 0,
        max: 100,
        axisLabel: { formatter: '{value}%' }
      },
      {
        type: 'value',
        name: '流量 (辆)',
        axisLabel: { formatter: '{value}' }
      }
    ],
    series: [
      {
        name: '小时准确度',
        type: 'bar',
        data: accuracies,
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#409EFF' },
            { offset: 1, color: '#79bbff' }
          ])
        },
        barWidth: '40%'
      },
      {
        name: '预测值',
        type: 'line',
        yAxisIndex: 1,
        data: predValues,
        smooth: true,
        lineStyle: { color: '#E6A23C', type: 'dashed' },
        itemStyle: { color: '#E6A23C' }
      },
      {
        name: '实际值',
        type: 'line',
        yAxisIndex: 1,
        data: actualValues,
        smooth: true,
        lineStyle: { color: '#67C23A' },
        itemStyle: { color: '#67C23A' }
      }
    ]
  }

  accuracyChart.setOption(option)
}

// 窗口调整
const handleResize = () => {
  accuracyChart?.resize()
}

// 路口选择变化
const handleIntersectionChange = async () => {
  await loadPrediction()
  await loadModelStatus()
}

// 加载所有状态
const loadAllStatus = async () => {
  await Promise.all([
    loadSchedulerStatus(),
    loadModelStatus(),
    loadTrainingStatus()
  ])
}

// 生命周期
onMounted(async () => {
  await loadIntersections()
  await loadAllStatus()
  await loadPredictionAccuracy()
  await loadAlertAnalysis()
  if (selectedIntersection.value) {
    await loadPrediction()
  }
  window.addEventListener('resize', handleResize)

  // 启动自动刷新和倒计时
  startCountdown()
  statusTimer = setInterval(async () => {
    await loadAllStatus()
    await loadAlertAnalysis()
    if (trainingStatus.value.is_training) {
      await loadTrainingStatus()
    }
  }, refreshInterval.value * 1000)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  accuracyChart?.dispose()
  if (statusTimer) {
    clearInterval(statusTimer)
  }
  if (countdownTimer.value) {
    clearInterval(countdownTimer.value)
  }
})
</script>

<style scoped>
.traffic-prediction-container {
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

.control-bar {
  display: flex;
  gap: 16px;
  margin-bottom: 20px;
  align-items: center;
}

/* 预测概览卡片 */
.prediction-cards {
  margin-bottom: 20px;
}

.prediction-card {
  display: flex;
  align-items: center;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  margin-bottom: 20px;
  transition: all 0.3s ease;
}

.prediction-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.card-icon {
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

.card-hour .card-icon,
.card-three-hour .card-icon {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
}

.card-peak .card-icon {
  background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
}

.card-risk .card-icon {
  background: linear-gradient(135deg, #fa709a 0%, #fee140 100%);
}

.card-content {
  flex: 1;
}

.card-title {
  font-size: 14px;
  color: #909399;
  margin-bottom: 8px;
}

.card-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
  margin-bottom: 4px;
}

.card-unit {
  font-size: 14px;
  font-weight: normal;
  color: #909399;
}

.card-trend {
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 4px;
}

.trend-up {
  color: #F56C6C;
}

.trend-down {
  color: #67C23A;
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

.chart-body {
  position: relative;
}

.trend-chart {
  height: 350px;
  width: 100%;
}

.accuracy-chart {
  height: 280px;
  width: 100%;
}

/* 预测准确度样式 */
.accuracy-stats {
  display: flex;
  gap: 20px;
  align-items: center;
}

.accuracy-stats .stat-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 12px;
  background: #f5f7fa;
  border-radius: 4px;
}

.accuracy-stats .stat-label {
  font-size: 12px;
  color: #909399;
}

.accuracy-stats .stat-value {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.accuracy-stats .accuracy-value {
  color: #409EFF;
  font-size: 16px;
}

/* 预警区域 */
.alert-section {
  height: 350px;
  overflow-y: auto;
  display: flex;
  align-items: flex-start;
}

.no-alerts {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  color: #67C23A;
  font-size: 14px;
}

.alerts-list {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.alert-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 12px;
  border-radius: 6px;
  background: #f5f7fa;
}

.alert-critical {
  background: #fef0f0;
  border-left: 3px solid #F56C6C;
}

.alert-warning {
  background: #fdf6ec;
  border-left: 3px solid #E6A23C;
}

.alert-info {
  background: #ecf5ff;
  border-left: 3px solid #409EFF;
}

.alert-icon {
  flex-shrink: 0;
}

.alert-critical .alert-icon {
  color: #F56C6C;
}

.alert-warning .alert-icon {
  color: #E6A23C;
}

.alert-info .alert-icon {
  color: #409EFF;
}

/* 预警摘要样式 */
.alert-summary {
  padding: 12px 16px;
  margin-bottom: 16px;
  background: linear-gradient(135deg, #f5f7fa 0%, #e4e7ed 100%);
  border-radius: 8px;
}

.summary-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.risk-badge {
  padding: 4px 12px;
  border-radius: 12px;
  font-size: 13px;
  font-weight: 600;
}

.risk-high {
  background: #fde2e2;
  color: #c45656;
}

.risk-medium {
  background: #fdf6ec;
  color: #b37a1e;
}

.risk-low {
  background: #e1f3d8;
  color: #529b2e;
}

.summary-stats {
  display: flex;
  gap: 12px;
  font-size: 13px;
}

.summary-stats .stat {
  padding: 2px 8px;
  border-radius: 4px;
}

.summary-stats .stat.critical {
  background: #fde2e2;
  color: #c45656;
}

.summary-stats .stat.warning {
  background: #fdf6ec;
  color: #b37a1e;
}

.summary-recommendations {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.recommendation-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #606266;
}

.recommendation-item .el-icon {
  color: #409eff;
}

/* 增强预警样式 */
.alert-item.enhanced {
  flex-direction: column;
  gap: 8px;
}

.alert-main {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
}

.alert-dissipation {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-left: auto;
  padding: 6px 12px;
  background: #ecf5ff;
  border-radius: 6px;
}

.alert-dissipation .time-label {
  font-size: 11px;
  color: #909399;
}

.alert-dissipation .time-value {
  font-size: 14px;
  font-weight: 600;
  color: #409eff;
}

.alert-detail {
  padding: 12px;
  margin-top: 8px;
  background: rgba(255, 255, 255, 0.7);
  border-radius: 6px;
}

.detail-section {
  margin-bottom: 10px;
}

.detail-label {
  font-size: 12px;
  color: #909399;
  margin-right: 6px;
}

.detail-value {
  font-size: 13px;
  color: #606266;
}

.suggestions {
  border-top: 1px dashed #dcdfe6;
  padding-top: 10px;
}

.suggestions-title {
  font-size: 12px;
  color: #909399;
  margin-bottom: 8px;
}

.suggestion-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  margin-bottom: 6px;
  border-radius: 4px;
  font-size: 13px;
  background: #f5f7fa;
}

.suggestion-item.priority-high {
  background: #fef0f0;
  color: #c45656;
}

.suggestion-item.priority-normal {
  color: #606266;
}

.suggestion-order {
  font-weight: 600;
  color: #409eff;
}

.suggestion-text {
  flex: 1;
}

.alert-content {
  flex: 1;
}

.alert-message {
  font-size: 14px;
  color: #303133;
  margin-bottom: 4px;
}

.alert-time {
  font-size: 12px;
  color: #909399;
}

/* 表格容器 */
.table-container {
  margin-top: 10px;
}

/* 状态栏样式 */
.status-row {
  margin-bottom: 20px;
}

.status-card {
  display: flex;
  align-items: center;
  padding: 16px 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  margin-bottom: 16px;
  transition: all 0.3s ease;
}

.status-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.status-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 16px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: #fff;
}

.status-running .status-icon {
  background: linear-gradient(135deg, #67C23A 0%, #85ce61 100%);
}

.status-stopped .status-icon {
  background: linear-gradient(135deg, #909399 0%, #a6a9ad 100%);
}

.status-trained .status-icon {
  background: linear-gradient(135deg, #67C23A 0%, #85ce61 100%);
}

.status-untrained .status-icon {
  background: linear-gradient(135deg, #E6A23C 0%, #ebb563 100%);
}

.status-content {
  flex: 1;
}

.status-label {
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
}

.status-value {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

/* 训练进度卡片 */
.training-progress-card {
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  padding: 20px;
  margin-bottom: 20px;
}

.training-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 15px;
  font-weight: 600;
  color: #409EFF;
}

.training-info {
  margin-top: 10px;
  font-size: 12px;
  color: #909399;
  text-align: center;
}
</style>
