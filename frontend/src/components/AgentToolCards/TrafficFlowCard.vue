<template>
  <!--
    流量卡：hourly distribution / total / peak
    data = { total_flow, avg_congestion_index, peak_hours, off_peak_hours,
             hourly_distribution: [{hour, avg_flow}], congestion_level, ... }
  -->
  <div class="traffic-card">
    <div class="card-title">
      <el-icon><DataLine /></el-icon>
      <span>流量分析</span>
      <el-tag v-if="data?.congestion_level" size="small" :type="congestionType">
        {{ data.congestion_level }}
      </el-tag>
    </div>
    <div class="metrics">
      <div class="metric">
        <div class="metric-label">总流量</div>
        <div class="metric-value">{{ data?.total_flow || 0 }}</div>
        <div class="metric-unit">辆次</div>
      </div>
      <div class="metric">
        <div class="metric-label">平均拥堵指数</div>
        <div class="metric-value">{{ formatNum(data?.avg_congestion_index, 2) }}</div>
      </div>
      <div class="metric">
        <div class="metric-label">高峰小时</div>
        <div class="metric-value">{{ peakHourLabel }}</div>
      </div>
      <div class="metric">
        <div class="metric-label">数据点</div>
        <div class="metric-value">{{ data?.data_points || 0 }}</div>
      </div>
    </div>
    <div v-if="hourlyData.length" class="hourly-chart">
      <div class="chart-label">时段流量分布</div>
      <div class="bars">
        <div
          v-for="h in hourlyData"
          :key="h.hour"
          class="bar"
          :style="{ height: barHeight(h.avg_flow) + '%' }"
          :title="`${h.hour}:00 - ${h.avg_flow}`"
        ></div>
      </div>
      <div class="hour-labels">
        <span v-for="h in hourlyData" :key="h.hour">{{ h.hour }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { DataLine } from '@element-plus/icons-vue'

const props = defineProps({
  data: { type: Object, default: () => ({}) }
})

const hourlyData = computed(() => props.data?.hourly_distribution || [])

const peakHourLabel = computed(() => {
  const ph = props.data?.peak_hours || []
  if (!ph.length) return '-'
  return ph.slice(0, 3).map(h => `${h}时`).join(', ')
})

const congestionType = computed(() => {
  const level = props.data?.congestion_level || ''
  if (level.includes('严重')) return 'danger'
  if (level.includes('中度')) return 'warning'
  if (level.includes('轻度')) return 'info'
  return 'success'
})

function formatNum(v, digits = 0) {
  if (v === null || v === undefined) return '-'
  return Number(v).toFixed(digits)
}

function barHeight(value) {
  const max = Math.max(1, ...hourlyData.value.map(h => h.avg_flow))
  return Math.max(2, Math.min(100, (value / max) * 100))
}
</script>

<style scoped>
.traffic-card {
  background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
  color: #fff;
  border-radius: 8px;
  padding: 12px;
  font-size: 13px;
  border: 1px solid rgba(255,255,255,0.1);
}
.card-title {
  display: flex; align-items: center; gap: 6px;
  font-weight: 600; color: #38bdf8;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
  margin-top: 8px;
}
.metric {
  background: rgba(255,255,255,0.05);
  border-radius: 6px;
  padding: 8px 6px;
  text-align: center;
}
.metric-label { font-size: 11px; color: #94a3b8; }
.metric-value { font-size: 18px; font-weight: 700; margin-top: 2px; }
.metric-unit { font-size: 10px; color: #64748b; }
.hourly-chart { margin-top: 12px; }
.chart-label { font-size: 11px; color: #94a3b8; margin-bottom: 4px; }
.bars {
  display: flex; align-items: flex-end;
  gap: 2px; height: 60px;
  padding: 4px 0;
  border-bottom: 1px solid rgba(255,255,255,0.1);
}
.bar {
  flex: 1;
  background: linear-gradient(to top, #0ea5e9, #22d3ee);
  border-radius: 2px 2px 0 0;
  transition: height 0.3s;
}
.hour-labels {
  display: flex; justify-content: space-between;
  font-size: 9px; color: #64748b;
  margin-top: 2px;
}
.hour-labels span { flex: 1; text-align: center; }
</style>
