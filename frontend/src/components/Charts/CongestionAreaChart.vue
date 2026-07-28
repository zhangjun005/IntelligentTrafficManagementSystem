<template>
  <div class="congestion-area-chart">
    <div class="chart-header">
      <h3>{{ title }}</h3>
      <div class="header-info">
        <span class="current-value" :style="{ color: getCongestionColor(currentCongestion) }">
          {{ (currentCongestion * 100).toFixed(0) }}%
        </span>
        <el-tag :type="getCongestionTagType(currentCongestion)" size="small">
          {{ getCongestionText(currentCongestion) }}
        </el-tag>
      </div>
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
    
    <!-- 图例 -->
    <div class="chart-legend" v-if="hasData">
      <div class="legend-item">
        <span class="legend-dot" style="background: #67C23A;"></span>
        <span>畅通 (&lt;30%)</span>
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #409EFF;"></span>
        <span>良好 (30-50%)</span>
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #E6A23C;"></span>
        <span>拥堵 (50-70%)</span>
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #F56C6C;"></span>
        <span>严重 (&gt;70%)</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { Loading, DataLine } from '@element-plus/icons-vue'

const props = defineProps({
  title: {
    type: String,
    default: '拥堵指数趋势'
  },
  timeSeries: {
    type: Array,
    default: () => []
  },
  loading: {
    type: Boolean,
    default: false
  }
})

const chartRef = ref(null)
let chartInstance = null

const hasData = computed(() => {
  return props.timeSeries && props.timeSeries.length > 0
})

// 当前拥堵值（取最后一个）
const currentCongestion = computed(() => {
  if (!props.timeSeries || props.timeSeries.length === 0) return 0
  const lastItem = props.timeSeries[props.timeSeries.length - 1]
  return lastItem.avg_congestion || lastItem.congestion || lastItem.value || 0
})

// 处理时间序列数据
const processedData = computed(() => {
  if (!props.timeSeries || props.timeSeries.length === 0) return []
  
  return props.timeSeries.map(item => {
    let label = ''
    try {
      const date = new Date(item.label || item.timestamp)
      const beijingTime = new Date(date.getTime())
      label = `${String(beijingTime.getHours()).padStart(2, '0')}:${String(beijingTime.getMinutes()).padStart(2, '0')}`
    } catch {
      label = item.label || '--:--'
    }
    
    const congestion = item.avg_congestion || item.congestion || item.value || 0
    
    return {
      label,
      value: congestion
    }
  })
})

const getCongestionColor = (level) => {
  if (level < 0.3) return '#67C23A'
  if (level < 0.5) return '#409EFF'
  if (level < 0.7) return '#E6A23C'
  return '#F56C6C'
}

const getCongestionTagType = (level) => {
  if (level < 0.3) return 'success'
  if (level < 0.5) return 'primary'
  if (level < 0.7) return 'warning'
  return 'danger'
}

const getCongestionText = (level) => {
  if (level < 0.3) return '畅通'
  if (level < 0.5) return '良好'
  if (level < 0.7) return '拥堵'
  return '严重拥堵'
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
  
  const data = processedData.value
  
  // 计算阈值
  const goodThreshold = 0.3
  const warningThreshold = 0.5
  const dangerThreshold = 0.7
  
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
        const value = item.value
        return `
          <div style="padding: 4px 0;">
            <div style="font-weight: 600; margin-bottom: 4px;">${item.name}</div>
            <div style="color: ${getCongestionColor(value)}; font-size: 14px;">
              拥堵指数: ${(value * 100).toFixed(1)}%
            </div>
            <div style="color: #909399; font-size: 11px;">
              状态: ${getCongestionText(value)}
            </div>
          </div>
        `
      }
    },
    grid: {
      top: 10,
      right: 20,
      bottom: 30,
      left: 50
    },
    xAxis: {
      type: 'category',
      data: data.map(d => d.label),
      axisLabel: {
        color: '#909399',
        fontSize: 10,
        interval: Math.floor(data.length / 6)
      },
      axisLine: {
        lineStyle: { color: '#e8e8e8' }
      },
      axisTick: { show: false }
    },
    yAxis: {
      type: 'value',
      name: '拥堵指数',
      min: 0,
      max: 1,
      nameTextStyle: {
        color: '#909399',
        fontSize: 10,
        padding: [0, 0, 0, -30]
      },
      axisLabel: {
        color: '#909399',
        fontSize: 10,
        formatter: (val) => `${(val * 100).toFixed(0)}%`
      },
      axisLine: { show: false },
      splitLine: {
        lineStyle: {
          color: '#f0f0f0',
          type: 'dashed'
        }
      }
    },
    series: [
      // 渐变面积
      {
        name: '拥堵指数',
        type: 'line',
        data: data.map(d => d.value),
        smooth: true,
        symbol: 'none',
        lineStyle: {
          width: 2,
          color: '#409EFF'
        },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(64, 158, 255, 0.3)' },
            { offset: 1, color: 'rgba(64, 158, 255, 0.02)' }
          ])
        },
        emphasis: {
          disabled: true
        }
      },
      // 预警线
      {
        name: '拥堵预警线',
        type: 'line',
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: {
            color: '#E6A23C',
            type: 'dashed',
            width: 1
          },
          label: {
            position: 'end',
            formatter: '预警阈值 50%',
            fontSize: 9,
            color: '#E6A23C'
          },
          data: [
            { yAxis: warningThreshold }
          ]
        }
      },
      // 危险线
      {
        name: '危险线',
        type: 'line',
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: {
            color: '#F56C6C',
            type: 'dashed',
            width: 1
          },
          label: {
            position: 'end',
            formatter: '危险 70%',
            fontSize: 9,
            color: '#F56C6C'
          },
          data: [
            { yAxis: dangerThreshold }
          ]
        }
      }
    ]
  }
  
  chartInstance.setOption(option, true)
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
.congestion-area-chart {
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
  margin-bottom: 8px;
}

.chart-header h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.header-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.current-value {
  font-size: 18px;
  font-weight: bold;
}

.chart-container {
  flex: 1;
  min-height: 0;
  min-height: 120px;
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
  min-height: 120px;
}

.chart-loading .el-icon,
.chart-empty .el-icon {
  font-size: 32px;
}

.chart-legend {
  display: flex;
  justify-content: center;
  gap: 16px;
  padding-top: 8px;
  border-top: 1px solid #f0f0f0;
  margin-top: 8px;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  color: #606266;
}

.legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
</style>
