<template>
  <div class="traffic-chart-container">
    <div class="chart-header">
      <span class="chart-title">车流量统计</span>
      <span class="chart-subtitle">过去24小时</span>
    </div>
    <div class="chart-wrapper" ref="chartRef"></div>
    <div class="stats-row" v-if="currentStats">
      <div class="stat-item">
        <span class="stat-label">当前流量</span>
        <span class="stat-value">{{ currentStats.currentFlow }}</span>
        <span class="stat-unit">辆/h</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">平均速度</span>
        <span class="stat-value">{{ currentStats.avgSpeed }}</span>
        <span class="stat-unit">km/h</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">拥堵指数</span>
        <span class="stat-value" :class="getCongestionClass(currentStats.congestionLevel)">
          {{ currentStats.congestionLevel }}
        </span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'
import * as echarts from 'echarts'
import { getAllRecentTrafficFlow } from '@/api/traffic'

const chartRef = ref(null)
let chartInstance = null
let refreshTimer = null

const trafficData = ref([])
const loading = ref(false)

// 单位转换常量
const FLOW_MULTIPLIER = 12

// 当前统计数据（从聚合数据中获取）
const currentStats = computed(() => {
  if (trafficData.value.length === 0) return null
  
  // 获取最后一个数据点
  const latest = trafficData.value[trafficData.value.length - 1]
  const detectionData = latest?.detection_data || {}
  
  return {
    currentFlow: Math.round((detectionData.total_count || 0) * FLOW_MULTIPLIER),
    avgSpeed: Math.round(detectionData.avg_speed || 0),
    congestionLevel: ((detectionData.congestion_level || 0) * 100).toFixed(1) + '%'
  }
})

// 获取拥堵等级样式类
const getCongestionClass = (level) => {
  const numLevel = parseFloat(level)
  if (numLevel < 30) return 'level-smooth'
  if (numLevel < 60) return 'level-warning'
  return 'level-danger'
}

// 获取北京时间的日期时间标签
const formatTimeLabel = (timestamp) => {
  const date = new Date(timestamp)
  const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
  const hours = String(beijingTime.getUTCHours()).padStart(2, '0')
  const minutes = String(beijingTime.getUTCMinutes()).padStart(2, '0')
  return `${hours}:${minutes}`
}

// 按小时聚合数据
const aggregateByHour = (data) => {
  const grouped = {}
  
  data.forEach(item => {
    const date = new Date(item.timestamp)
    const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000)
    const hourKey = `${String(beijingTime.getUTCHours()).padStart(2, '0')}:00`
    
    if (!grouped[hourKey]) {
      grouped[hourKey] = {
        total_count: 0,
        avg_speed: 0,
        congestion_level: 0,
        count: 0
      }
    }
    
    const detectionData = item.detection_data || {}
    grouped[hourKey].total_count += detectionData.total_count || 0
    grouped[hourKey].avg_speed += detectionData.avg_speed || 0
    grouped[hourKey].congestion_level += detectionData.congestion_level || 0
    grouped[hourKey].count++
  })
  
  // 计算平均值
  return Object.entries(grouped).map(([hour, data]) => ({
    label: hour,
    total_count: data.total_count / data.count,
    avg_speed: data.avg_speed / data.count,
    congestion_level: data.congestion_level / data.count
  })).sort((a, b) => a.label.localeCompare(b.label))
}

// 加载数据
const loadData = async () => {
  try {
    loading.value = true
    // 获取过去24小时的数据
    const res = await getAllRecentTrafficFlow(24)
    
    if (Array.isArray(res)) {
      trafficData.value = res
    } else if (res && Array.isArray(res.data)) {
      trafficData.value = res.data
    } else if (res && Array.isArray(res.traffic_flow)) {
      trafficData.value = res.traffic_flow
    } else {
      trafficData.value = []
    }
    
    updateChart()
  } catch (error) {
    console.error('获取车流数据失败:', error)
    trafficData.value = []
    updateChart()
  } finally {
    loading.value = false
  }
}

// 更新图表
const updateChart = () => {
  if (!chartInstance) return
  
  // 按小时聚合数据
  const aggregatedData = aggregateByHour(trafficData.value)
  
  // 准备数据
  const labels = aggregatedData.map(item => item.label)
  const flowData = aggregatedData.map(item => Math.round(item.total_count * FLOW_MULTIPLIER))
  const speedData = aggregatedData.map(item => Math.round(item.avg_speed))
  const congestionData = aggregatedData.map(item => ((item.congestion_level || 0) * 100).toFixed(1))

  // 如果没有数据，生成24小时模拟数据用于演示
  if (labels.length === 0) {
    for (let i = 0; i < 24; i++) {
      const hour = String(i).padStart(2, '0') + ':00'
      labels.push(hour)
      // 模拟早晚高峰的流量变化
      let flow = 100
      if (i >= 7 && i <= 9) flow = 200 + Math.random() * 100 // 早高峰
      else if (i >= 17 && i <= 19) flow = 220 + Math.random() * 100 // 晚高峰
      else if (i >= 0 && i <= 5) flow = 50 + Math.random() * 30 // 夜间低峰
      else flow = 120 + Math.random() * 60
      
      flowData.push(Math.round(flow))
      speedData.push(Math.round(20 + Math.random() * 40))
      congestionData.push((Math.random() * 0.4 + 0.2).toFixed(1))
    }
  }

  // 计算合适的Y轴最大值
  const maxFlow = Math.max(...flowData, 1)
  const maxSpeed = 80

  const option = {
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(0, 20, 40, 0.9)',
      borderColor: '#00d4ff',
      borderWidth: 1,
      textStyle: { color: '#fff' },
      formatter: function(params) {
        let result = params[0].name + '<br/>'
        params.forEach(param => {
          let unit = ''
          if (param.seriesName === '车流量') unit = ' 辆/h'
          else if (param.seriesName === '平均速度') unit = ' km/h'
          else if (param.seriesName === '拥堵指数') unit = '%'
          result += param.marker + ' ' + param.seriesName + ': ' + param.value + unit + '<br/>'
        })
        return result
      }
    },
    legend: {
      data: ['车流量', '平均速度', '拥堵指数'],
      textStyle: { color: '#00d4ff', fontSize: 10 },
      top: 5,
      itemWidth: 12,
      itemHeight: 8
    },
    grid: {
      left: '10%',
      right: '10%',
      top: 45,
      bottom: '18%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      data: labels,
      axisLine: { lineStyle: { color: '#00d4ff', width: 1 } },
      axisLabel: { 
        color: '#00d4ff', 
        fontSize: 9,
        interval: 2  // 每隔2小时显示一个标签
      },
      splitLine: { show: false }
    },
    yAxis: [
      {
        type: 'value',
        name: '流量',
        nameTextStyle: { color: '#00d4ff', fontSize: 9 },
        axisLine: { lineStyle: { color: '#00d4ff' } },
        axisLabel: { color: '#00d4ff', fontSize: 9 },
        splitLine: { lineStyle: { color: 'rgba(0,212,255,0.15)' } },
        max: Math.ceil(maxFlow / 100) * 100 + 50
      },
      {
        type: 'value',
        name: '速度',
        nameTextStyle: { color: '#00ff88', fontSize: 9 },
        axisLine: { lineStyle: { color: '#00ff88' } },
        axisLabel: { color: '#00ff88', fontSize: 9 },
        splitLine: { show: false },
        max: maxSpeed
      },
      {
        type: 'value',
        name: '拥堵%',
        nameTextStyle: { color: '#ff6b6b', fontSize: 9 },
        axisLine: { lineStyle: { color: '#ff6b6b' } },
        axisLabel: { color: '#ff6b6b', fontSize: 9, formatter: '{value}%' },
        splitLine: { show: false },
        max: 100
      }
    ],
    series: [
      {
        name: '车流量',
        type: 'bar',
        data: flowData,
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#00d4ff' },
            { offset: 1, color: 'rgba(0,212,255,0.3)' }
          ])
        },
        barWidth: '60%'
      },
      {
        name: '平均速度',
        type: 'line',
        yAxisIndex: 1,
        data: speedData,
        smooth: true,
        symbol: 'circle',
        symbolSize: 4,
        lineStyle: { color: '#00ff88', width: 2 },
        itemStyle: { color: '#00ff88', borderColor: '#fff', borderWidth: 1 }
      },
      {
        name: '拥堵指数',
        type: 'line',
        yAxisIndex: 2,
        data: congestionData,
        smooth: true,
        symbol: 'diamond',
        symbolSize: 4,
        lineStyle: { color: '#ff6b6b', width: 2, type: 'dashed' },
        itemStyle: { color: '#ff6b6b', borderColor: '#fff', borderWidth: 1 }
      }
    ]
  }

  chartInstance.setOption(option, true)
}

// 初始化图表
const initChart = () => {
  if (!chartRef.value) return
  
  chartInstance = echarts.init(chartRef.value)
  updateChart()
  
  window.addEventListener('resize', handleResize)
}

// 窗口调整
const handleResize = () => {
  chartInstance?.resize()
}

// 生命周期
onMounted(() => {
  initChart()
  loadData()
  
  // 每5分钟刷新数据
  refreshTimer = setInterval(loadData, 300000)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  if (refreshTimer) clearInterval(refreshTimer)
  if (chartInstance) chartInstance.dispose()
})
</script>

<style scoped>
.traffic-chart-container {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 8px;
  box-sizing: border-box;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  flex-shrink: 0;
}

.chart-title {
  font-size: 14px;
  font-weight: bold;
  color: #00d4ff;
  text-shadow: 0 0 10px rgba(0, 212, 255, 0.5);
}

.chart-subtitle {
  font-size: 11px;
  color: #00d4ff;
  opacity: 0.8;
}

.chart-wrapper {
  flex: 1;
  min-height: 0;
  width: 100%;
}

.stats-row {
  display: flex;
  justify-content: space-around;
  padding: 8px 0 0;
  border-top: 1px solid rgba(0, 212, 255, 0.2);
  margin-top: 8px;
  flex-shrink: 0;
}

.stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

.stat-label {
  font-size: 10px;
  color: #00d4ff;
  opacity: 0.7;
  margin-bottom: 2px;
}

.stat-value {
  font-size: 16px;
  font-weight: bold;
  color: #fff;
}

.stat-unit {
  font-size: 9px;
  color: #00d4ff;
  opacity: 0.6;
}

.level-smooth {
  color: #00ff88 !important;
  text-shadow: 0 0 8px rgba(0, 255, 136, 0.5);
}

.level-warning {
  color: #ffcc00 !important;
  text-shadow: 0 0 8px rgba(255, 204, 0, 0.5);
}

.level-danger {
  color: #ff6b6b !important;
  text-shadow: 0 0 8px rgba(255, 107, 107, 0.5);
}
</style>
