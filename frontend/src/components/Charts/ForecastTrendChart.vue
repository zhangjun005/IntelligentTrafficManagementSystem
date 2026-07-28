<template>
  <div class="forecast-trend-chart">
    <div v-if="loading" class="chart-loading">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>加载中...</span>
    </div>
    <div v-else-if="!hasData" class="chart-empty">
      <el-icon><DataLine /></el-icon>
      <span>暂无数据</span>
    </div>
    <div v-else ref="chartRef" class="chart-container"></div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { Loading, DataLine } from '@element-plus/icons-vue'

const props = defineProps({
  historicalData: {
    type: Array,
    default: () => []
  },
  predictions: {
    type: Array,
    default: () => []
  },
  forecastPeriods: {
    type: Number,
    default: 12
  },
  predictionType: {
    type: String,
    default: ''
  },
  loading: {
    type: Boolean,
    default: false
  }
})

const chartRef = ref(null)
let chartInstance = null

const hasData = computed(() => {
  return props.historicalData.length > 0 || props.predictions.length > 0
})

const parseTimestamp = (timestamp) => {
  if (!timestamp) return null
  try {
    // 后端 /traffic/timeline 接口统一返回 UTC ISO 字符串（含 +00:00 或 Z），
    // 直接交给 Date 解析即可；toLocaleString 时用 'Asia/Shanghai' 转北京时间展示。
    const date = new Date(timestamp)
    return isNaN(date.getTime()) ? null : date
  } catch (e) {
    return null
  }
}

const formatTime = (timestamp) => {
  if (!timestamp) return '-'
  const date = new Date(timestamp)
  if (isNaN(date.getTime())) return '-'
  return date.toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false
  })
}

const initChart = () => {
  if (!chartRef.value) return
  if (chartInstance) {
    chartInstance.dispose()
  }
  chartInstance = echarts.init(chartRef.value)
  updateChart()
}

const updateChart = () => {
  if (!chartInstance || !hasData.value) return

  const now = Date.now()

  // Step 1: 合并历史和预测数据，统一解析时间戳并标记类型
  const merged = [
    ...props.historicalData.map(item => {
      const date = parseTimestamp(item.timestamp)
      const ts = date ? date.getTime() : null
      const flowCount = item.detection_data?.total_count ?? item.total_count ?? 0
      return {
        ts,
        timestamp: item.timestamp,
        flow: Math.round(flowCount),
        type: 'history',
        isFuture: ts !== null && ts > now
      }
    }),
    ...props.predictions.map(item => {
      const date = parseTimestamp(item.timestamp)
      const ts = date ? date.getTime() : null
      const predFlow = item.predicted_flow ?? item.total_count ?? 0
      return {
        ts,
        timestamp: item.timestamp,
        flow: Math.round(predFlow),
        type: 'prediction'
      }
    })
  ].filter(item => item.ts !== null)

  // Step 2: 过滤掉历史数据中时间在未来（后端插值的空洞填补点）
  const filtered = merged.map(item => {
    if (item.type === 'history' && item.isFuture) {
      return { ...item, flow: null, type: 'gap-fill' }
    }
    return item
  })

  // Step 3: 按时间戳升序排序
  filtered.sort((a, b) => a.ts - b.ts)

  // Step 4: 找到历史和预测的分界点（最后一个历史点之后就是预测）
  let splitIdx = 0
  for (let i = 0; i < filtered.length; i++) {
    if (filtered[i].type === 'history' || filtered[i].type === 'gap-fill') {
      splitIdx = i + 1
    } else {
      break
    }
  }

  // Step 5: 构建图表数据
  const xAxisData = filtered.map(item => item.ts)
  const labels = filtered.map(item => formatTime(item.timestamp))
  const historicalFlow = filtered.map(item =>
    item.type === 'history' ? item.flow : null
  )
  const predictedData = filtered.map(item =>
    item.type === 'prediction' ? item.flow : null
  )

  // Step 6: 预测校正（基于最后一个历史点的流量）
  const lastHistoryIdx = splitIdx - 1
  if (lastHistoryIdx >= 0 && filtered[lastHistoryIdx].type === 'history') {
    const lastHistoryFlow = filtered[lastHistoryIdx].flow
    // 找第一个预测点的索引
    const firstPredIdx = filtered.findIndex(item => item.type === 'prediction')
    if (firstPredIdx >= 0) {
      const firstPredFlow = filtered[firstPredIdx].flow
      const delta = lastHistoryFlow - firstPredFlow
      for (let i = firstPredIdx; i < filtered.length; i++) {
        if (filtered[i].type === 'prediction') {
          filtered[i].flow = Math.max(0, filtered[i].flow + delta)
        }
      }
    }
  }

  // 重新构建预测数据（校正后）
  const adjustedPredictedData = filtered.map(item =>
    item.type === 'prediction' ? item.flow : null
  )

  // Step 7: 连接线（从最后一个历史点到第一个预测点）
  const firstPredIdx = filtered.findIndex(item => item.type === 'prediction')
  let connectorData = []
  if (lastHistoryIdx >= 0 && firstPredIdx >= 0 && firstPredIdx < filtered.length) {
    const lastHistoryPoint = [filtered[lastHistoryIdx].ts, filtered[lastHistoryIdx].flow]
    const firstPredPoint = [filtered[firstPredIdx].ts, filtered[firstPredIdx].flow]
    connectorData = [lastHistoryPoint, firstPredPoint]
  }

  // Step 8: 坐标轴范围
  const allTimestamps = xAxisData
  const minTime = allTimestamps.length > 0 ? Math.min(...allTimestamps) : now - props.forecastPeriods * 5 * 60 * 1000
  const maxTime = allTimestamps.length > 0 ? Math.max(...allTimestamps) : now + props.forecastPeriods * 5 * 60 * 1000
  const splitTimestamp = lastHistoryIdx >= 0 ? filtered[lastHistoryIdx].ts : minTime

  const option = {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#ddd',
      borderWidth: 1,
      textStyle: { color: '#333' }
    },
    legend: {
      data: ['历史流量', '预测流量'],
      bottom: 0
    },
    grid: {
      top: 20,
      left: 50,
      right: 30,
      bottom: 50
    },
    xAxis: {
      type: 'time',
      min: minTime,
      max: maxTime,
      axisLabel: {
        formatter: (value) => {
          const date = new Date(value)
          return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
        },
        color: '#606266'
      },
      splitLine: { show: false },
      axisLine: { lineStyle: { color: '#dcdfe6' } }
    },
    yAxis: {
      type: 'value',
      name: '辆/h',
      nameTextStyle: { padding: [0, 0, 0, 40], color: '#606266' },
      axisLabel: { color: '#606266' },
      splitLine: { lineStyle: { color: '#f0f0f0' } },
      axisLine: { show: true, lineStyle: { color: '#dcdfe6' } }
    },
    series: [
      {
        name: '历史流量',
        type: 'line',
        data: xAxisData.map((ts, i) => [ts, historicalFlow[i]]),
        smooth: true,
        itemStyle: { color: '#67C23A' },
        lineStyle: { width: 2 },
        areaStyle: {
          color: {
            type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(103, 194, 58, 0.3)' },
              { offset: 1, color: 'rgba(103, 194, 58, 0.05)' }
            ]
          }
        },
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { color: '#E6A23C', type: 'dashed', width: 2 },
          data: [
            { xAxis: splitTimestamp, label: { show: true, formatter: '← 历史 | 预测 →', position: 'middle' } }
          ]
        }
      },
      {
        name: '预测流量',
        type: 'line',
        data: xAxisData.map((ts, i) => [ts, adjustedPredictedData[i]]),
        smooth: true,
        itemStyle: { color: '#409EFF' },
        lineStyle: { width: 2, type: 'dashed' },
        areaStyle: {
          color: {
            type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(64, 158, 255, 0.2)' },
              { offset: 1, color: 'rgba(64, 158, 255, 0.02)' }
            ]
          }
        }
      },
      {
        name: '连接线',
        type: 'line',
        data: connectorData,
        smooth: false,
        symbol: 'none',
        itemStyle: { color: '#E6A23C' },
        lineStyle: { width: 2, type: 'solid' },
        z: 10
      }
    ]
  }

  chartInstance.setOption(option)
}

const handleResize = () => {
  chartInstance?.resize()
}

watch([() => props.historicalData, () => props.predictions], () => {
  nextTick(() => {
    if (hasData.value) {
      if (chartInstance) {
        updateChart()
      } else {
        initChart()
      }
    }
  })
}, { deep: true })

watch(() => props.loading, (newVal) => {
  if (!newVal && hasData.value) {
    nextTick(initChart)
  }
})

onMounted(() => {
  if (hasData.value) {
    nextTick(initChart)
  }
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chartInstance?.dispose()
})
</script>

<style scoped>
.forecast-trend-chart {
  width: 100%;
  height: 100%;
  min-height: 300px;
  position: relative;
}

.chart-container {
  width: 100%;
  height: 100%;
  min-height: 300px;
}

.chart-loading,
.chart-empty {
  width: 100%;
  height: 100%;
  min-height: 300px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #909399;
  gap: 8px;
}

.chart-loading .el-icon,
.chart-empty .el-icon {
  font-size: 32px;
}
</style>
