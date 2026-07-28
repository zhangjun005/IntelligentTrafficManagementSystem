<template>
  <div class="container">
    <div class="header">
      <span class="title-text">路口统计</span>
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
    <div class="ranking-board">
      <div
        v-for="(item, index) in currentData"
        :key="index"
        class="ranking-item"
      >
        <div class="rank" :class="'rank-' + (index + 1)">{{ index + 1 }}</div>
        <div class="name">{{ item.name }}</div>
        <div class="value-bar">
          <div
            class="value-fill"
            :style="{ width: getPercentage(item.value) + '%' }"
          ></div>
        </div>
        <div class="value-text">{{ item.value }} {{ unitText }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { getAggregatedTrafficStats, getIntersections } from '@/api/traffic'

const timeUnit = ref('hour')
let refreshTimer = null

// 路口数据
const intersectionData = ref([])
const loading = ref(false)

// 单位转换常量：数据库存储的是5分钟间隔的数据
const FLOW_MULTIPLIER = 12

// 加载路口数据
const loadData = async () => {
  try {
    loading.value = true
    
    // 并行获取路口列表和聚合统计数据
    const [intersectionRes, statsRes] = await Promise.all([
      getIntersections({ limit: 100 }),
      getAggregatedTrafficStats({ hours: 1, group_by: 'hour', use_cache: true })
    ])
    
    // 处理路口列表
    const intersectionsList = intersectionRes?.intersections 
      ? intersectionRes.intersections 
      : (Array.isArray(intersectionRes) ? intersectionRes : [])
    
    // 获取Top10路口流量数据
    const topIntersections = statsRes?.top_intersections || []
    
    // 构建路口名称映射
    const nameMap = {}
    intersectionsList.forEach(item => {
      nameMap[item.id] = item.name || item.id
    })
    
    // 计算每个路口的平均流量
    intersectionData.value = topIntersections.map(item => {
      const avgFlow = item.record_count > 0 ? item.total_flow / item.record_count : 0
      return {
        name: nameMap[item.intersection_id] || item.intersection_id,
        value: Math.round(avgFlow * FLOW_MULTIPLIER)
      }
    }).sort((a, b) => b.value - a.value).slice(0, 12)
    
    // 如果API没有返回数据，使用原始数据计算
    if (intersectionData.value.length === 0 && statsRes?.recent_data) {
      const grouped = {}
      statsRes.recent_data.forEach(item => {
        const id = item.intersection_id
        if (!grouped[id]) {
          grouped[id] = { total: 0, count: 0 }
        }
        grouped[id].total += item.detection_data?.total_count || 0
        grouped[id].count++
      })
      
      intersectionData.value = Object.entries(grouped)
        .map(([id, data]) => ({
          name: nameMap[id] || id,
          value: Math.round((data.total / data.count) * FLOW_MULTIPLIER)
        }))
        .sort((a, b) => b.value - a.value)
        .slice(0, 12)
    }
    
  } catch (error) {
    console.error('加载路口统计数据失败:', error)
    // 失败时使用空数据
    intersectionData.value = []
  } finally {
    loading.value = false
  }
}

const dataByTimeUnit = computed(() => {
  // 根据时间单位调整显示的数值
  const multiplier = timeUnit.value === 'min' ? 1/12 : (timeUnit.value === 'day' ? 24 : 1)
  return intersectionData.value.map(item => ({
    name: item.name,
    value: Math.round(item.value * multiplier)
  }))
})

const unitText = computed(() => {
  switch(timeUnit.value) {
    case 'min': return '辆/min'
    case 'hour': return '辆/小时'
    case 'day': return '辆/天'
    default: return '辆/min'
  }
})

const currentData = computed(() => {
  if (dataByTimeUnit.value.length === 0) {
    return [
      { name: '暂无数据', value: 0 }
    ]
  }
  return dataByTimeUnit.value
})

const maxValue = computed(() => {
  const values = currentData.value.map(item => item.value)
  return Math.max(...values, 1)
})

const getPercentage = (value) => {
  return (value / maxValue.value) * 100
}

const changeTimeUnit = (unit) => {
  timeUnit.value = unit
}

onMounted(() => {
  loadData()
  // 每分钟刷新数据
  refreshTimer = setInterval(loadData, 60000)
})

onUnmounted(() => {
  if (refreshTimer) clearInterval(refreshTimer)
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

.ranking-board {
  width: 100%;
  flex: 1;
  overflow-y: auto;
  scrollbar-width: none; /* Firefox */
  -ms-overflow-style: none; /* IE/Edge */
}

.ranking-board::-webkit-scrollbar {
  display: none; /* Chrome/Safari/Opera */
}

.ranking-board:hover {
  scrollbar-width: thin; /* Firefox - show on hover */
  -ms-overflow-style: none; /* IE/Edge */
}

.ranking-board:hover::-webkit-scrollbar {
  display: block; /* Chrome/Safari/Opera - show on hover */
  width: 6px;
}

.ranking-board:hover::-webkit-scrollbar-track {
  background: rgba(45, 131, 250, 0.1);
  border-radius: 3px;
}

.ranking-board:hover::-webkit-scrollbar-thumb {
  background: #2d83fa;
  border-radius: 3px;
}

.ranking-item {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
  gap: 8px;
}

.rank {
  width: 24px;
  height: 24px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: bold;
  font-size: 14px;
  flex-shrink: 0;
  color: #fff;
}

.rank-1 { background: linear-gradient(135deg, #ffd700, #ff8c00); }
.rank-2 { background: linear-gradient(135deg, #c0c0c0, #808080); }
.rank-3 { background: linear-gradient(135deg, #cd7f32, #8b4513); }
.rank-4, .rank-5, .rank-6, .rank-7, .rank-8, .rank-9, .rank-10, .rank-11, .rank-12 {
  background: linear-gradient(135deg, #2d83fa, #1a5fc9);
}

.name {
  width: 60px;
  color: #fff;
  font-size: 14px;
  flex-shrink: 0;
}

.value-bar {
  flex: 1;
  height: 16px;
  background: rgba(45, 131, 250, 0.2);
  border-radius: 8px;
  overflow: hidden;
}

.value-fill {
  height: 100%;
  background: linear-gradient(90deg, #2d83fa, #10faf8);
  border-radius: 8px;
  transition: width 0.3s ease;
}

.value-text {
  width: 80px;
  color: #10faf8;
  font-size: 12px;
  text-align: right;
  flex-shrink: 0;
}
</style>
