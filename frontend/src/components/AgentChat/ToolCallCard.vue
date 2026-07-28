<template>
  <div class="tool-card" :class="`status-${status}`">
    <header class="tc-header" @click="expanded = !expanded">
      <span class="tc-icon">{{ icon }}</span>
      <span class="tc-name"><strong>{{ tool }}</strong></span>
      <el-tag v-if="status" size="small" :type="statusType" effect="plain">{{ statusLabel }}</el-tag>
      <span v-if="durationMs" class="tc-duration">{{ durationMs }}ms</span>
      <el-icon class="tc-arrow">
        <component :is="expanded ? 'CaretBottom' : 'CaretRight'" />
      </el-icon>
    </header>

    <div v-show="expanded" class="tc-body">
      <!-- args -->
      <div v-if="hasArgs" class="tc-section">
        <span class="tc-label">参数</span>
        <pre class="tc-pre">{{ formattedArgs }}</pre>
      </div>
      <!-- result -->
      <div v-if="hasResult" class="tc-section">
        <span class="tc-label">结果</span>
        <pre class="tc-pre">{{ formattedResult }}</pre>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  tool: { type: String, required: true },
  args: { type: [Object, Array, String, Number, Boolean, null], default: null },
  result: { type: [Object, Array, String, Number, Boolean, null], default: null },
  observation: { type: String, default: '' },
  durationMs: { type: [Number, String], default: null },
  status: { type: String, default: 'ok' }, // 'ok' | 'fail' | 'running'
})

const expanded = ref(false)

function fmt(v) {
  if (v === null || v === undefined) return ''
  if (typeof v === 'string') return v
  try {
    return JSON.stringify(v, null, 2)
  } catch (e) {
    return String(v)
  }
}

const formattedArgs = computed(() => fmt(props.args))
const formattedResult = computed(() => {
  // 优先 result，否则 observation 字符串
  if (props.result !== null && props.result !== undefined) return fmt(props.result)
  if (props.observation) return props.observation
  return ''
})

const hasArgs = computed(() => {
  if (props.args === null || props.args === undefined) return false
  if (typeof props.args === 'object' && Object.keys(props.args).length === 0) return false
  return true
})
const hasResult = computed(() => formattedResult.value !== '')

const icon = computed(() => {
  const t = (props.tool || '').toLowerCase()
  if (t.includes('signal')) return '🚦'
  if (t.includes('device') || t.includes('command')) return '⚙️'
  if (t.includes('report')) return '📊'
  if (t.includes('alert') || t.includes('plan')) return '🛡️'
  if (t.includes('predict')) return '📈'
  if (t.includes('traffic') || t.includes('flow')) return '🚗'
  if (t.includes('incident') || t.includes('emergency')) return '🚨'
  return '🔧'
})

const statusType = computed(() => ({
  ok: 'success',
  fail: 'danger',
  running: 'warning',
}[props.status] || 'info'))

const statusLabel = computed(() => ({
  ok: '成功',
  fail: '失败',
  running: '执行中',
}[props.status] || props.status))
</script>

<style scoped>
.tool-card {
  background: rgba(15, 23, 42, 0.6);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-left: 3px solid #475569;
  border-radius: 0;
  margin: 8px 0;
  font-size: 13px;
}
.tool-card.status-ok      { border-left-color: #22c55e; }
.tool-card.status-fail    { border-left-color: #ef4444; }
.tool-card.status-running { border-left-color: #f59e0b; }

.tc-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  cursor: pointer;
  user-select: none;
  background: rgba(255, 255, 255, 0.03);
  border-radius: 0;
}
.tc-header:hover { background: rgba(255, 255, 255, 0.06); }
.tc-icon { font-size: 14px; line-height: 1; }
.tc-name { font-size: 13px; color: #67e8f9; flex: 1; font-weight: 700; }
.tc-duration {
  font-size: 11px;
  color: #94a3b8;
  font-family: 'JetBrains Mono', Consolas, monospace;
}
.tc-arrow { color: #94a3b8; font-size: 12px; }

.tc-body {
  padding: 8px 12px 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}
.tc-section { margin: 6px 0; }
.tc-label {
  display: inline-block;
  font-size: 10px;
  color: #94a3b8;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 3px;
}
.tc-pre {
  margin: 0;
  background: #0f172a;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 0;
  padding: 8px 10px;
  font-family: 'JetBrains Mono', Consolas, 'Courier New', monospace;
  font-size: 11.5px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 280px;
  overflow-y: auto;
  color: #cbd5e1;
}
</style>
