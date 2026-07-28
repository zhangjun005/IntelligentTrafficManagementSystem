<template>
  <div ref="chartRef" class="bar-chart" :style="{ height: height }">
    <div v-if="loading" class="chart-loading">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>加载中...</span>
    </div>
    <div v-else-if="!hasData" class="chart-empty">
      <el-icon><DataAnalysis /></el-icon>
      <span>暂无数据</span>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch, computed, nextTick } from 'vue'
import * as echarts from 'echarts'
import { Loading, DataAnalysis } from '@element-plus/icons-vue'

const props = defineProps({
  height: {
    type: String,
    default: '300px'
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
let chart = null

const hasData = computed(() => props.timeSeries && props.timeSeries.length > 0)

// 处理时序数据，提取标签和流量值
const processData = () => {
  if (!props.timeSeries || props.timeSeries.length === 0) {
    return { labels: [], flowData: [] }
  }

  const labels = props.timeSeries.map(item => item.label || item.timestamp || '')
  const flowData = props.timeSeries.map(item => item.total_flow || 0)

  return { labels, flowData }
}

// 生成默认数据（当没有真实数据时）
const getDefaultData = () => {
  const days = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
  const defaultFlow = [320, 302, 341, 374, 390, 450, 420]
  return { labels: days, flowData: defaultFlow }
}

const initChart = () => {
  if (!chartRef.value) return
  
  // 销毁旧图表
  if (chart) {
    chart.dispose()
  }
  
  chart = echarts.init(chartRef.value)
  
  // 根据是否有数据选择数据源
  const { labels, flowData } = hasData.value ? processData() : getDefaultData()
  
  const option = {
    tooltip: {
      trigger: 'axis',
      axisPointer: {
        type: 'shadow'
      },
      formatter: function(params) {
        const data = params[0]
        return `${data.axisValue}<br/>
                <span style="display:inline-block;margin-right:5px;border-radius:10px;width:9px;height:9px;background-color:#409EFF;"></span>
                车流量: ${data.value} 辆`
      }
    },
    grid: {
      top: 20,
      left: '2%',
      right: '2%',
      bottom: '3%',
      containLabel: true
    },
    xAxis: [{
      type: 'category',
      data: labels,
      axisTick: {
        alignWithLabel: true
      },
      axisLabel: {
        interval: Math.floor(labels.length / 8),
        rotate: labels.length > 7 ? 30 : 0
      }
    }],
    yAxis: [{
      type: 'value',
      axisTick: {
        show: false
      },
      name: '车流量 (辆)',
      nameTextStyle: {
        padding: [0, 0, 0, 40]
      }
    }],
    series: [{
      name: '车流量',
      type: 'bar',
      barWidth: hasData.value ? '60%' : '35%',
      data: flowData,
      itemStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: '#83bff6' },
          { offset: 1, color: '#188df0' }
        ]),
        borderRadius: hasData.value ? [4, 4, 0, 0] : [4, 4, 0, 0]
      },
      emphasis: {
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#66b3ff' },
            { offset: 1, color: '#2196f3' }
          ])
        }
      }
    }]
  }
  
  chart.setOption(option)
}

const resizeChart = () => {
  nextTick(() => {
    chart?.resize()
  })
}

watch(() => props.timeSeries, () => {
  if (chart) {
    const { labels, flowData } = processData()
    
    if (hasData.value) {
      chart.setOption({
        xAxis: [{
          data: labels,
          axisLabel: {
            interval: Math.floor(labels.length / 8),
            rotate: labels.length > 7 ? 30 : 0
          }
        }],
        series: [{
          data: flowData,
          barWidth: '60%'
        }]
      })
    }
  }
}, { deep: true })

watch(() => props.loading, (newVal) => {
  if (!newVal && chart) {
    nextTick(() => {
      initChart()
    })
  }
})

onMounted(() => {
  if (!props.loading) {
    initChart()
  }
  window.addEventListener('resize', resizeChart)
})

onUnmounted(() => {
  window.removeEventListener('resize', resizeChart)
  chart?.dispose()
})
</script>

<style scoped>
.bar-chart {
  width: 100%;
  position: relative;
}

.chart-loading,
.chart-empty {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #909399;
  background: #f5f7fa;
  border-radius: 4px;
}

.chart-loading .el-icon,
.chart-empty .el-icon {
  font-size: 36px;
  margin-bottom: 10px;
}
</style>
