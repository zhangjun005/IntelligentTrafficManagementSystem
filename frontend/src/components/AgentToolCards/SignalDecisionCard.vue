<template>
  <!--
    信号决策卡片：方向 → 调整动作
    接收 props.action_data = { decisions: [{road_id, adjust_signal, reason, priority, source}] }
  -->
  <div class="signal-card">
    <div class="card-title">
      <el-icon><Aim /></el-icon>
      <span>信号决策</span>
    </div>
    <div class="signals-grid">
      <div
        v-for="road in roads"
        :key="road.road_id"
        class="signal-cell"
        :class="roadClass(road)"
      >
        <div class="road-name">{{ roadLabel(road.road_id) }}</div>
        <div class="signal-light" :class="lightClass(road)"></div>
        <div class="action-name">{{ actionLabel(road.adjust_signal) }}</div>
        <el-tooltip v-if="road.reason" :content="road.reason" placement="top">
          <div class="reason">原因: {{ truncate(road.reason, 16) }}</div>
        </el-tooltip>
        <div class="priority">优先级: {{ road.priority || '-' }}</div>
      </div>
    </div>
    <div class="meta">
      <span class="meta-tag">来源: {{ data?.source || 'auto' }}</span>
      <span class="meta-tag">生成于: {{ formatTime(data?.generated_at) }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Aim } from '@element-plus/icons-vue'

const props = defineProps({
  data: { type: Object, default: () => ({}) }
})

const roads = computed(() => props.data?.decisions || [])

function roadLabel(rid) {
  return ['东', '西', '南', '北'][rid] || `方向${rid}`
}

function actionLabel(action) {
  return {
    0: '保持', 1: '延长绿灯', 2: '强制红灯', 3: '强制绿灯',
    4: '强制黄灯', 5: '黄闪', 6: '全红清场', 7: '关闭信号灯'
  }[action] || `动作${action}`
}

function lightClass(road) {
  // adjust_signal 决定 light 颜色
  const map = {
    0: 'auto', 1: 'green', 2: 'red', 3: 'green',
    4: 'yellow', 5: 'yellow-flash', 6: 'red', 7: 'off'
  }
  return map[road.adjust_signal] || 'auto'
}

function roadClass(road) {
  return ['road-cell', `road-${road.road_id}`, lightClass(road)]
}

function truncate(str, n) {
  if (!str) return ''
  return str.length > n ? str.slice(0, n) + '…' : str
}

function formatTime(t) {
  if (!t) return '-'
  return new Date(t).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}
</script>

<style scoped>
.signal-card {
  background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
  color: #fff;
  border-radius: 8px;
  padding: 12px;
  font-size: 13px;
  border: 1px solid rgba(255,255,255,0.1);
}
.card-title {
  display: flex; align-items: center; gap: 6px;
  font-weight: 600; margin-bottom: 8px;
  color: #67e8f9;
}
.signals-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}
.signal-cell {
  background: rgba(255,255,255,0.05);
  border-radius: 6px;
  padding: 8px 4px;
  text-align: center;
}
.road-name { font-size: 11px; color: #94a3b8; margin-bottom: 4px; }
.signal-light {
  width: 24px; height: 24px;
  border-radius: 50%;
  margin: 4px auto;
  background: #444;
  box-shadow: inset 0 0 4px rgba(0,0,0,0.5);
}
.signal-light.green { background: #22c55e; box-shadow: 0 0 8px #22c55e; }
.signal-light.red { background: #ef4444; box-shadow: 0 0 8px #ef4444; }
.signal-light.yellow { background: #eab308; box-shadow: 0 0 8px #eab308; }
.signal-light.yellow-flash { background: #eab308; animation: flash 1s infinite; }
.signal-light.auto { background: #64748b; }
.signal-light.off { background: #1e293b; border: 1px dashed #475569; }
@keyframes flash { 50% { opacity: 0.3; } }
.action-name { font-size: 12px; font-weight: 600; margin-top: 4px; }
.reason, .priority { font-size: 10px; color: #94a3b8; margin-top: 2px; }
.meta { margin-top: 8px; display: flex; gap: 8px; font-size: 11px; }
.meta-tag {
  background: rgba(255,255,255,0.08);
  padding: 2px 8px;
  border-radius: 4px;
  color: #cbd5e1;
}
</style>
