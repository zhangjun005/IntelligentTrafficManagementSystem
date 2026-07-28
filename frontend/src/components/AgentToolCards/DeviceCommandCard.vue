<template>
  <!--
    设备命令卡片
    data = { commands: [{id, device_id, command, status, priority, source, params, executed_at}], summary: {...} }
  -->
  <div class="cmd-card">
    <div class="card-title">
      <el-icon><Promotion /></el-icon>
      <span>设备命令</span>
      <el-tag v-if="data?.count" size="small" type="info">
        共 {{ data.count }} 条
      </el-tag>
    </div>
    <div v-if="summary.length" class="summary-row">
      <span
        v-for="(s, i) in summary"
        :key="i"
        class="summary-item"
        :class="s.status"
      >
        {{ s.label }}: <b>{{ s.value }}</b>
      </span>
    </div>
    <div v-if="commands.length" class="cmd-list">
      <div
        v-for="cmd in displayCommands"
        :key="cmd.id"
        class="cmd-row"
        :class="cmd.status"
      >
        <span class="cmd-status">
          <el-icon><CircleCheck v-if="cmd.status === 'executed'" /><Clock v-else-if="cmd.status === 'pending'" /><Warning v-else /></el-icon>
        </span>
        <div class="cmd-body">
          <div class="cmd-top">
            <span class="cmd-type">{{ cmd.command }}</span>
            <span class="cmd-device">{{ cmd.device_id }}</span>
            <span class="cmd-time">{{ formatTime(cmd.created_at) }}</span>
          </div>
          <div v-if="cmd.params?.intersection_id || cmd.intersection_id" class="cmd-sub">
            <span>路口: {{ cmd.intersection_id || cmd.params?.intersection_id }}</span>
            <span v-if="cmd.params?.adjust_signal !== undefined">
              → adjust={{ cmd.params.adjust_signal }}
            </span>
          </div>
          <div v-if="cmd.error_message" class="cmd-error">{{ cmd.error_message }}</div>
        </div>
        <el-tag v-if="cmd.priority" size="small" :type="priorityType(cmd.priority)">
          P{{ cmd.priority }}
        </el-tag>
      </div>
      <div v-if="commands.length > 5" class="more">
        + 还有 {{ commands.length - 5 }} 条...
      </div>
    </div>
    <div v-else class="empty">暂无命令记录</div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Promotion, CircleCheck, Clock, Warning } from '@element-plus/icons-vue'

const props = defineProps({
  data: { type: Object, default: () => ({}) }
})

const commands = computed(() => props.data?.commands || [])

const displayCommands = computed(() => commands.value.slice(0, 5))

const summary = computed(() => {
  const s = props.data?.summary?.by_status || {}
  return Object.entries(s).map(([k, v]) => ({
    status: k,
    label: {
      pending: '待执行',
      executed: '已执行',
      expired: '已过期',
      failed: '失败'
    }[k] || k,
    value: v
  }))
})

function formatTime(t) {
  if (!t) return '-'
  return new Date(t).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function priorityType(p) {
  if (p >= 8) return 'danger'
  if (p >= 5) return 'warning'
  return 'info'
}
</script>

<style scoped>
.cmd-card {
  background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
  color: #fff;
  border-radius: 8px;
  padding: 12px;
  font-size: 13px;
  border: 1px solid rgba(255,255,255,0.1);
}
.card-title {
  display: flex; align-items: center; gap: 6px;
  font-weight: 600; color: #a78bfa;
}
.summary-row {
  display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap;
}
.summary-item {
  background: rgba(255,255,255,0.06);
  padding: 3px 8px;
  border-radius: 4px;
  font-size: 11px;
}
.summary-item.executed { color: #4ade80; }
.summary-item.failed { color: #f87171; }
.summary-item.pending { color: #facc15; }
.summary-item.expired { color: #94a3b8; }
.cmd-list { margin-top: 8px; display: flex; flex-direction: column; gap: 4px; }
.cmd-row {
  display: flex; align-items: center; gap: 8px;
  padding: 6px 8px;
  background: rgba(255,255,255,0.03);
  border-radius: 4px;
  border-left: 3px solid #64748b;
}
.cmd-row.executed { border-left-color: #22c55e; }
.cmd-row.failed { border-left-color: #ef4444; }
.cmd-row.pending { border-left-color: #facc15; }
.cmd-row.expired { border-left-color: #94a3b8; }
.cmd-status { font-size: 14px; }
.cmd-body { flex: 1; }
.cmd-top { display: flex; align-items: center; gap: 8px; }
.cmd-type {
  font-family: monospace;
  background: rgba(167, 139, 250, 0.15);
  color: #c4b5fd;
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 12px;
}
.cmd-device { font-size: 11px; color: #94a3b8; }
.cmd-time { font-size: 10px; color: #64748b; }
.cmd-sub { font-size: 11px; color: #94a3b8; margin-top: 2px; }
.cmd-sub span { margin-right: 8px; }
.cmd-error { font-size: 11px; color: #f87171; margin-top: 2px; }
.more { text-align: center; font-size: 11px; color: #64748b; padding: 4px; }
.empty { text-align: center; color: #64748b; padding: 16px; font-size: 12px; }
</style>
