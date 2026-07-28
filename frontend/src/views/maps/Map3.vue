<template>
  <div class="container">
    <div class="header">
      <span class="title-text">车辆统计</span>
      <div class="time-toggle">
        <button
          :class="{ active: timeUnit === 'min' }"
          @click="changeTimeUnit('min')"
        >分钟</button>
        <button
          :class="{ active: timeUnit === 'hour' }"
          @click="changeTimeUnit('hour')"
        >小时</button>
        <button
          :class="{ active: timeUnit === 'day' }"
          @click="changeTimeUnit('day')"
        >天</button>
      </div>
    </div>
    <div ref="chartRef" class="chart"></div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'
import * as echarts from 'echarts'
import carIcon1 from '@/assets/map/car.png'
import carIcon2 from '@/assets/map/truck.png'
import carIcon3 from '@/assets/map/bus.png'
import carIcon4 from '@/assets/map/special.png'
import carIcon5 from '@/assets/map/danger.png'

const timeUnit = ref('min')
const chartRef = ref(null)
let chart = null

const dataByTimeUnit = {
  min: [
    { name: '危险车辆', value: 0 },
    { name: '特殊车辆', value: 0 },
    { name: '公交车', value: 5 },
    { name: '货车', value: 12 },
    { name: '普通汽车', value: 267 },
  ],
  hour: [
    { name: '危险车辆', value: 4 },
    { name: '特殊车辆', value: 5 },
    { name: '公交车', value: 300 },
    { name: '货车', value: 720 },
    { name: '普通汽车', value: 10020 },
  ],
  day: [
    { name: '危险车辆', value: 8 },
    { name: '特殊车辆', value: 24 },
    { name: '公交车', value: 1500 },
    { name: '货车', value: 14400 },
    { name: '普通汽车', value: 40080 },
  ]
}

const icons = [carIcon5, carIcon4, carIcon3, carIcon2, carIcon1]

const changeTimeUnit = (unit) => {
  timeUnit.value = unit
  renderChart()
}

const renderChart = () => {
  if (!chart) return
  
  const data = dataByTimeUnit[timeUnit.value]
  const names = data.map(item => item.name)
  const values = data.map(item => item.value)

  const option = {
    grid: {
      left: '5%',
      right: '15%',
      bottom: '5%',
      top: '5%',
      containLabel: true
    },
    xAxis: {
      type: 'value',
      axisLabel: { color: '#fff' },
      splitNumber: 2,
      splitLine: { show: false }
    },
    yAxis: {
      type: 'category',
      data: names,
      axisLabel: {
        color: '#fff'
      },
      axisTick: { show: false }
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: {
        type: 'shadow'
      },
      formatter: function (params) {
        const item = params[0]
        return `${item.name}：${item.value}`
      }
    },
    series: [
      {
        type: 'bar',
        data: values,
        barWidth: 20,
        itemStyle: {
          color: '#2d83fa',
          borderRadius: [0, 10, 10, 0]
        },
        label: {
          show: false
        },
        z: 1
      },
      {
        type: 'scatter',
        coordinateSystem: 'cartesian2d',
        symbolSize: [20, 20],
        symbolOffset: [10, 0],
        z: 2,
        data: values.map((v, i) => {
          return {
            value: [v, i],
            symbol: 'image://' + icons[i]
          }
        })
      }
    ]
  }

  chart.setOption(option)
}

onMounted(() => {
  chart = echarts.init(chartRef.value)
  renderChart()
})
</script>

<style scoped>
.container {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  padding: 10px;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
  margin-bottom: 10px;
}

.title-text {
  font-size: 20px;
  font-weight: bold;
  color: #10faf8;
  line-height: 22px;
  padding-left: 80px;
  position: relative;
  border-bottom: 2px solid transparent;
  border-image: linear-gradient(to right, #01DFE3, rgba(255, 255, 255, 0));
  border-image-slice: 1;
  padding-bottom: 5px;
}

.title-text::after {
  content: "";
  position: absolute;
  bottom: 0;
  top: 0;
  left: 18px;
  width: 50px;
  height: 18px;
  transform: skewX(35deg);
  background: linear-gradient(to right, #2d83fa, #10faf8);
}

.title-text::before {
  content: "|||";
  display: inline-block;
  font-weight: 900;
  color: #FFF;
  line-height: 30px;
  font-size: 18px;
  position: absolute;
  top: -8px;
  left: 0;
  color: #2d83fa;
  transform: skewX(35deg);
}

.time-toggle {
  display: flex;
  gap: 4px;
}

.time-toggle button {
  padding: 4px 5px;
  border: 1px solid #2d83fa;
  background: rgba(45, 131, 250, 0.1);
  color: #10faf8;
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.3s;
}

.time-toggle button:hover {
  background: rgba(45, 131, 250, 0.3);
}

.time-toggle button.active {
  background: #2d83fa;
  color: white;
}

.chart {
  width: 100%;
  height: calc(100% - 50px);
}
</style>
