<template>
  <div class="flow-trend-chart">
    <div class="chart-header">
      <h3>{{ title }}</h3>
      <el-radio-group v-model="selectedRange" size="small" @change="handleRangeChange">
        <el-radio-button label="24h" />
        <el-radio-button label="7d" />
      </el-radio-group>
    </div>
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
  title: {
    type: String,
    default: '道路流量趋势'
  },
  timeSeries: {
    type: Array,
    default: () => []
  },
  loading: {
    type: Boolean,
    default: false
  },
  height: {
    type: String,
    default: '200px'
  }
})

const emit = defineEmits(['rangeChange'])

const chartRef = ref(null)
const selectedRange = ref('24h')
let chartInstance = null

const hasData = computed(() => {
  return props.timeSeries && props.timeSeries.length > 0
})

// 处理时间序列数据
const processedData = computed(() => {
  if (!props.timeSeries || props.timeSeries.length === 0) return []
  
  return props.timeSeries.map(item => {
    let label = ''
    try {
      const date = new Date(item.label || item.timestamp)
      const beijingTime = new Date(date.getTime())
      
      if (selectedRange.value === '24h') {
        label = `${String(beijingTime.getHours()).padStart(2, '0')}:${String(beijingTime.getMinutes()).padStart(2, '0')}`
      } else {
        label = `${beijingTime.getMonth() + 1}/${beijingTime.getDate()} ${String(beijingTime.getHours()).padStart(2, '0')}:00`
      }
    } catch {
      label = item.label || '--:--'
    }
    
    return {
      label,
      value: item.total_flow || item.flow || item.value || 0,
      speed: item.avg_speed || item.speed || 0
    }
  })
})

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
  
  const data = processedData.value
  
  const option = {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#e8e8e8',
      borderWidth: 1,
      textStyle: {
        color: '#303133',
        fontSize: 12
      },
      formatter: (params) => {
        const item = params[0]
        const dataItem = data[item.dataIndex]
        return `
          <div style="padding: 4px 0;">
            <div style="font-weight: 600; margin-bottom: 4px;">${item.name}</div>
            <div style="color: #409EFF;">流量: ${dataItem.value} 辆</div>
            ${dataItem.speed ? `<div style="color: #67C23A;">速度: ${dataItem.speed.toFixed(1)} km/h</div>` : ''}
          </div>
        `
      }
    },
    grid: {
      top: 20,
      right: 20,
      bottom: 40,
      left: 50
    },
    xAxis: {
      type: 'category',
      data: data.map(d => d.label),
      axisLabel: {
        color: '#909399',
        fontSize: 10,
        rotate: selectedRange.value === '7d' ? 45 : 0,
        interval: selectedRange.value === '7d' ? Math.floor(data.length / 7) : 'auto'
      },
      axisLine: {
        lineStyle: { color: '#e8e8e8' }
      },
      axisTick: { show: false }
    },
    yAxis: {
      type: 'value',
      name: '流量 (辆/h)',
      nameTextStyle: {
        color: '#909399',
        fontSize: 10,
        padding: [0, 0, 0, -30]
      },
      axisLabel: {
        color: '#909399',
        fontSize: 10
      },
      axisLine: { show: false },
      splitLine: {
        lineStyle: {
          color: '#f0f0f0',
          type: 'dashed'
        }
      }
    },
    series: [{
      name: '流量',
      type: 'line',
      data: data.map(d => d.value),
      smooth: true,
      symbol: 'circle',
      symbolSize: 6,
      itemStyle: {
        color: '#409EFF',
        borderColor: '#fff',
        borderWidth: 2
      },
      lineStyle: {
        width: 2,
        color: '#409EFF'
      },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(64, 158, 255, 0.4)' },
          { offset: 0.5, color: 'rgba(64, 158, 255, 0.2)' },
          { offset: 1, color: 'rgba(64, 158, 255, 0.02)' }
        ])
      },
      emphasis: {
        focus: 'series',
        itemStyle: {
          shadowBlur: 10,
          shadowColor: 'rgba(64, 158, 255, 0.3)'
        }
      }
    }],
    dataZoom: selectedRange.value === '7d' ? [
      {
        type: 'inside',
        start: 0,
        end: 100
      }
    ] : []
  }
  
  chartInstance.setOption(option, true)
}

const handleRangeChange = (value) => {
  emit('rangeChange', value === '24h' ? 24 : 168)
}

const handleResize = () => {
  chartInstance?.resize()
}

watch(() => props.timeSeries, () => {
  nextTick(() => {
    if (hasData.value) {
      initChart()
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
.flow-trend-chart {
  background: #fff;
  border-radius: 8px;
  padding: 16px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  height: 100%;
  display: flex;
  flex-direction: column;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.chart-header h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.chart-container {
  flex: 1;
  min-height: 0;
}

.chart-loading,
.chart-empty {
  flex: 1;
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
