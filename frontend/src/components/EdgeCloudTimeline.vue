<template>
  <div class="ec-timeline">
    <div v-if="!events.length" class="empty">
      暂无协同事件，等待 Agent / Edge 触发…
    </div>

    <div
      v-for="(ev, idx) in events"
      :key="idx"
      class="ec-row"
      :class="'layer-' + ev.layer"
    >
      <div class="ec-time">{{ fmtTime(ev.t_ms) }}</div>
      <div class="ec-layer">
        <el-tag size="small" :type="layerTag(ev.layer)" effect="dark">
          {{ layerLabel(ev.layer) }}
        </el-tag>
      </div>
      <div class="ec-icon">
        <el-icon :size="16" :color="layerColor(ev.layer)">
          <component :is="iconFor(ev)" />
        </el-icon>
      </div>
      <div class="ec-text">
        <div class="ec-title">{{ ev.title }}</div>
        <div class="ec-desc" v-if="ev.desc">{{ ev.desc }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import {
  MagicStick, Promotion, Lightning, Connection, Check,
  Warning, Cellphone, Document
} from '@element-plus/icons-vue'

const props = defineProps({
  events: { type: Array, default: () => [] }
})

const fmtTime = (ms) => {
  if (!ms) return ''
  const d = new Date(ms)
  return d.toLocaleTimeString('zh-CN', { hour12: false })
}

const layerLabel = (l) => ({ cloud: 'Cloud', edge: 'Edge', device: 'Device' }[l] || l)
const layerTag = (l) => ({ cloud: '', edge: 'success', device: 'info' }[l])
const layerColor = (l) => ({ cloud: '#667eea', edge: '#67c23a', device: '#909399' }[l])

const iconFor = (ev) => {
  const map = {
    cloud_thinking: MagicStick,
    cloud_decision: Promotion,
    cloud_report: Document,
    edge_autonomous: Lightning,
    edge_received: Connection,
    edge_executed: Check,
    edge_failed: Warning,
    edge_queued: Warning,
    device_ack: Cellphone,
  }
  return map[ev.type] || Document
}
</script>

<style scoped>
.ec-timeline {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 60vh;
  overflow-y: auto;
  padding: 4px;
}
.empty {
  text-align: center;
  color: #909399;
  padding: 40px 0;
  font-size: 13px;
}
.ec-row {
  display: grid;
  grid-template-columns: 80px 70px 24px 1fr;
  gap: 10px;
  align-items: center;
  padding: 8px 10px;
  background: white;
  border-radius: 8px;
  border-left: 3px solid #e8ecf4;
  animation: fadeIn 0.3s ease;
}
@keyframes fadeIn {
  from { opacity: 0; transform: translateY(4px); }
  to { opacity: 1; transform: translateY(0); }
}
.ec-row.layer-cloud { border-left-color: #667eea; background: linear-gradient(90deg, #f5f7ff, white); }
.ec-row.layer-edge { border-left-color: #67c23a; background: linear-gradient(90deg, #f0f9eb, white); }
.ec-row.layer-device { border-left-color: #909399; }
.ec-time { font-size: 11px; color: #909399; font-family: ui-monospace, monospace; }
.ec-text .ec-title { font-size: 13px; font-weight: 500; color: #303133; }
.ec-text .ec-desc { font-size: 11px; color: #909399; margin-top: 2px; }
</style>
