<template>
  <div class="device-ops-page">
    <!-- 设备选择 -->
    <div class="section-card">
      <div class="section-header">
        <span class="section-title">选择设备</span>
        <span class="refresh-btn" @click="loadData">
          <el-icon><Refresh /></el-icon>
        </span>
      </div>

      <div v-if="loading" class="loading-tips">加载中...</div>

      <div v-else-if="devices.length === 0" class="empty-tips">暂无设备</div>

      <div v-else class="device-list">
        <div
          v-for="device in devices"
          :key="device.id"
          class="device-item"
          :class="{ active: selectedDevice?.id === device.id }"
          @click="selectDevice(device)"
        >
          <div class="device-status">
            <span class="status-dot" :class="device.status"></span>
          </div>
          <div class="device-info">
            <div class="device-name">{{ device.device_name || device.id }}</div>
            <div class="device-meta">
              <span class="meta-id">{{ device.id }}</span>
              <span class="meta-type">{{ getDeviceTypeLabel(device.device_type) }}</span>
            </div>
          </div>
          <div class="device-arrow" v-if="selectedDevice?.id === device.id">
            <el-icon><Check /></el-icon>
          </div>
        </div>
      </div>
    </div>

    <!-- 当前选中设备详情 -->
    <div v-if="selectedDevice" class="section-card">
      <div class="section-header">
        <span class="section-title">设备信息</span>
      </div>
      <div class="info-grid">
        <div class="info-item">
          <span class="info-label">状态</span>
          <span class="info-value" :class="selectedDevice.status">
            {{ getStatusLabel(selectedDevice.status) }}
          </span>
        </div>
        <div class="info-item">
          <span class="info-label">固件版本</span>
          <span class="info-value">{{ selectedDevice.firmware_version || '-' }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">通信模式</span>
          <span class="info-value">{{ selectedDevice.communication_mode || '-' }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">健康评分</span>
          <span class="info-value" :style="{ color: getHealthColor(selectedDevice.health_score) }">
            {{ selectedDevice.health_score ?? '-' }}
          </span>
        </div>
      </div>
    </div>

    <!-- 运维操作按钮 -->
    <div v-if="selectedDevice" class="section-card">
      <div class="section-header">
        <span class="section-title">运维操作</span>
      </div>
      <div v-if="operations.length === 0" class="empty-tips">
        暂无可用操作
      </div>
      <div v-else class="ops-grid">
        <div
          v-for="op in operations"
          :key="op.id"
          class="op-btn"
          :class="{ 'op-btn-busy': executingOps.has(op.id) }"
          @click="executeOp(op)"
        >
          <div class="op-icon">
            <el-icon v-if="executingOps.has(op.id)" class="is-loading"><Loading /></el-icon>
            <el-icon v-else><component :is="getIconComponent(op.icon)" /></el-icon>
          </div>
          <span class="op-name">{{ op.name }}</span>
        </div>
      </div>
    </div>

    <!-- 最近任务 -->
    <div v-if="selectedDevice && deviceTasks.length > 0" class="section-card">
      <div class="section-header">
        <span class="section-title">最近任务</span>
      </div>
      <div class="task-list">
        <div
          v-for="task in deviceTasks.slice(0, 8)"
          :key="task.task_id"
          class="task-row"
        >
          <div class="task-left">
            <span class="task-name">{{ getOperationName(task.operation) }}</span>
            <span class="task-time">{{ formatTime(task.created_at) }}</span>
          </div>
          <span class="task-status" :class="task.status">
            {{ getTaskLabel(task.status) }}
          </span>
        </div>
      </div>
    </div>

    <!-- 日志输出 -->
    <div v-if="terminalLines.length > 0" class="terminal-section">
      <div class="terminal-header">
        <span>输出日志</span>
        <span class="terminal-clear" @click="terminalLines = []">清空</span>
      </div>
      <div class="terminal-body" ref="terminalRef">
        <div
          v-for="(line, idx) in terminalLines"
          :key="idx"
          class="terminal-line"
          :class="line.type"
        >
          <span class="t-prompt">›</span>
          <template v-if="line.type === 'log'">
            <span class="t-level">[{{ line.level }}]</span> {{ line.text }}
          </template>
          <template v-else>{{ line.text }}</template>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, nextTick } from 'vue'
import {
  Refresh, Check, Loading,
  RefreshRight, RefreshLeft, Document, Monitor, Delete, Timer, Connection, Download,
  ArrowDown
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  getAvailableOperations,
  operateDevice,
  getDeviceOperationTasks,
  getDeviceHealthReport
} from '@/api/deviceOps'
import api from '@/utils/api'

export default {
  name: 'MobileControl',
  components: {
    Refresh, Check, Loading,
    RefreshRight, RefreshLeft, Document, Monitor, Delete, Timer, Connection, Download, ArrowDown
  },
  setup() {
    const loading = ref(false)
    const devices = ref([])
    const selectedDevice = ref(null)
    const operations = ref([])
    const deviceTasks = ref([])
    const terminalLines = ref([])
    const executingOps = ref(new Set())
    const terminalRef = ref(null)

    const iconMap = {
      Refresh: RefreshRight,
      RefreshLeft: RefreshLeft,
      Document: Document,
      Monitor: Monitor,
      Delete: Delete,
      Timer: Timer,
      Connection: Connection,
      Download: Download,
      ArrowDown: ArrowDown
    }

    const getIconComponent = (iconName) => iconMap[iconName] || RefreshRight

    const getDeviceTypeLabel = (type) => {
      const labels = { hybrid: '混合型', traffic_controller: '交通控制器', rtsp_gateway: 'RTSP网关' }
      return labels[type] || type || '未知'
    }

    const getStatusLabel = (status) => {
      const labels = { online: '在线', offline: '离线', error: '异常', maintenance: '维护' }
      return labels[status] || status || '未知'
    }

    const getHealthColor = (score) => {
      if (score === null || score === undefined) return '#909399'
      if (score >= 90) return '#67c23a'
      if (score >= 70) return '#409eff'
      if (score >= 50) return '#e6a23c'
      if (score >= 30) return '#f56c6c'
      return '#909399'
    }

    const getTaskLabel = (status) => {
      const labels = {
        pending: '等待', sending: '发送', executing: '执行',
        completed: '完成', failed: '失败', success: '完成'
      }
      return labels[status] || status || '未知'
    }

    const getOperationName = (opId) => {
      const op = operations.value.find(o => o.id === opId)
      return op?.name || opId
    }

    const formatTime = (timeStr) => {
      if (!timeStr) return ''
      const date = new Date(timeStr)
      const diff = Math.floor((Date.now() - date.getTime()) / 1000)
      if (diff < 60) return '刚刚'
      if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`
      if (diff < 86400) return `${Math.floor(diff / 3600)}小时前`
      const m = (date.getMonth() + 1).toString().padStart(2, '0')
      const d = date.getDate().toString().padStart(2, '0')
      const h = date.getHours().toString().padStart(2, '0')
      const min = date.getMinutes().toString().padStart(2, '0')
      return `${m}-${d} ${h}:${min}`
    }

    const appendLine = (text, type = 'info') => {
      terminalLines.value.push({ type, text })
      if (terminalLines.value.length > 300) {
        terminalLines.value.shift()
      }
      nextTick(() => {
        if (terminalRef.value) {
          terminalRef.value.scrollTop = terminalRef.value.scrollHeight
        }
      })
    }

    const parseLogResult = (str) => {
      try {
        const obj = JSON.parse(str)
        if (obj.output) {
          return obj.output.split('\n').filter(Boolean).map(line => {
            const match = line.match(/^\[(\w+)\]\s*(.*)/)
            if (match) {
              return { level: match[1], type: 'log', text: match[2] }
            }
            return { level: 'INFO', type: 'info', text: line }
          })
        }
        return [{ level: 'INFO', type: 'info', text: str }]
      } catch {
        return [{ level: 'INFO', type: 'info', text: str }]
      }
    }

    const loadData = async () => {
      loading.value = true
      try {
        const [deviceRes, healthRes, opsRes] = await Promise.all([
          api.get('/devices/list'),
          getDeviceHealthReport().catch(() => ({ devices: [], summary: null })),
          getAvailableOperations().catch(() => [])
        ])

        const list = deviceRes.devices || deviceRes || []
        const healthMap = {}
        ;(healthRes.devices || []).forEach(d => {
          healthMap[d.device_id] = d
        })
        devices.value = list.map(d => ({
          ...d,
          health_score: healthMap[d.id]?.health_score,
          health_level: healthMap[d.id]?.health_level
        }))

        operations.value = Array.isArray(opsRes) ? opsRes : []

        // 自动选中第一个在线设备
        if (!selectedDevice.value && devices.value.length > 0) {
          const online = devices.value.find(d => d.status === 'online') || devices.value[0]
          await selectDevice(online)
        }
      } catch (err) {
        console.error('加载设备失败:', err)
      } finally {
        loading.value = false
      }
    }

    const loadTasks = async () => {
      if (!selectedDevice.value) {
        deviceTasks.value = []
        return
      }
      try {
        const tasks = await getDeviceOperationTasks(selectedDevice.value.id, 10)
        deviceTasks.value = Array.isArray(tasks) ? tasks : []
      } catch (e) {
        deviceTasks.value = []
      }
    }

    const selectDevice = async (device) => {
      selectedDevice.value = device
      terminalLines.value = []
      await loadTasks()
    }

    const pollTask = async (deviceId, taskId) => {
      const maxAttempts = 30
      for (let i = 0; i < maxAttempts; i++) {
        try {
          const tasksRes = await getDeviceOperationTasks(deviceId, 50)
          const tasks = Array.isArray(tasksRes) ? tasksRes : []
          const task = tasks.find(t => t.task_id === taskId)
          if (task) {
            if (['completed', 'success'].includes(task.status)) {
              return { ok: true, task }
            }
            if (['failed', 'error', 'cancelled'].includes(task.status)) {
              return { ok: false, task }
            }
          }
          appendLine(`[${i + 1}] 等待设备响应...`, 'info')
        } catch (e) {
          // ignore
        }
        await new Promise(r => setTimeout(r, 2000))
      }
      return { ok: false, task: { error: '命令执行超时' } }
    }

    const executeOp = async (op) => {
      if (!selectedDevice.value) return

      if (op.confirm_required) {
        try {
          await ElMessageBox.confirm(`确定要执行"${op.name}"吗？`, '确认操作', {
            confirmButtonText: '执行',
            cancelButtonText: '取消',
            type: 'warning'
          })
        } catch {
          return
        }
      }

      executingOps.value.add(op.id)
      appendLine(`$ ${op.name}`, 'cmd')

      try {
        const res = await operateDevice(selectedDevice.value.id, {
          operation: op.id,
          params: {}
        })
        const taskId = res.task_id
        if (!taskId) {
          appendLine('未获取到任务ID', 'error')
          executingOps.value.delete(op.id)
          return
        }
        appendLine(`任务已创建: ${taskId}`, 'info')

        const result = await pollTask(selectedDevice.value.id, taskId)
        if (result.ok) {
          appendLine('✅ 操作完成', 'success')
          if (result.task.result) {
            const lines = parseLogResult(result.task.result)
            lines.forEach(l => appendLine(l.text, l.type === 'log' ? 'log' : 'info'))
          }
          if (result.task.error) {
            appendLine(`⚠️ ${result.task.error}`, 'error')
          }
        } else {
          appendLine(`❌ 操作失败: ${result.task.error || result.task.message || '未知错误'}`, 'error')
        }

        await loadTasks()
      } catch (err) {
        appendLine(`错误: ${err.message || '未知错误'}`, 'error')
        ElMessage.error('操作失败')
      } finally {
        executingOps.value.delete(op.id)
      }
    }

    // 初始化
    loadData()

    return {
      loading,
      devices,
      selectedDevice,
      operations,
      deviceTasks,
      terminalLines,
      executingOps,
      terminalRef,
      loadData,
      selectDevice,
      executeOp,
      getIconComponent,
      getDeviceTypeLabel,
      getStatusLabel,
      getHealthColor,
      getTaskLabel,
      getOperationName,
      formatTime
    }
  }
}
</script>

<style scoped>
.device-ops-page {
  padding-bottom: 72px;
}

/* 通用卡片 */
.section-card {
  background: #ffffff;
  border-radius: 12px;
  border: 1px solid #f0f0f0;
  margin-bottom: 12px;
  overflow: hidden;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid #f5f5f5;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  color: #1a1a1a;
}

.refresh-btn {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #909399;
  cursor: pointer;
  border-radius: 50%;
  transition: background 0.2s;
}

.refresh-btn:active {
  background: #f5f5f5;
}

.refresh-btn .el-icon {
  font-size: 16px;
}

.loading-tips,
.empty-tips {
  padding: 30px;
  text-align: center;
  color: #c0c4cc;
  font-size: 13px;
}

/* 设备列表 */
.device-list {
  max-height: 280px;
  overflow-y: auto;
}

.device-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid #f5f5f5;
  cursor: pointer;
  transition: background 0.2s;
}

.device-item:last-child {
  border-bottom: none;
}

.device-item:active {
  background: #f9f9f9;
}

.device-item.active {
  background: #f0f7ff;
}

.device-status {
  flex-shrink: 0;
}

.status-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  display: block;
}

.status-dot.online { background: #67c23a; }
.status-dot.offline { background: #c0c4cc; }
.status-dot.error { background: #f56c6c; }

.device-info {
  flex: 1;
  min-width: 0;
}

.device-name {
  font-size: 14px;
  font-weight: 600;
  color: #1a1a1a;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.device-meta {
  display: flex;
  gap: 8px;
  margin-top: 2px;
  font-size: 11px;
  color: #909399;
}

.device-arrow {
  color: #409eff;
  font-size: 16px;
}

/* 设备信息 */
.info-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  padding: 14px 16px;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.info-label {
  font-size: 11px;
  color: #909399;
}

.info-value {
  font-size: 14px;
  font-weight: 600;
  color: #1a1a1a;
}

.info-value.online { color: #67c23a; }
.info-value.offline { color: #c0c4cc; }
.info-value.error { color: #f56c6c; }

/* 运维按钮网格 */
.ops-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  padding: 14px 12px;
}

.op-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 14px 4px 10px;
  background: #f9fafb;
  border: 1px solid transparent;
  border-radius: 10px;
  cursor: pointer;
  transition: all 0.2s;
}

.op-btn:active {
  transform: scale(0.96);
  background: #f0f7ff;
}

.op-btn-busy {
  background: #f0f7ff;
  border-color: #b3d8ff;
}

.op-icon {
  width: 36px;
  height: 36px;
  background: #ffffff;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #409eff;
  font-size: 18px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}

.op-btn-busy .op-icon {
  color: #909399;
}

.op-name {
  font-size: 12px;
  color: #303133;
  text-align: center;
  white-space: nowrap;
}

/* 任务列表 */
.task-list {
  padding: 4px 16px 12px;
  max-height: 240px;
  overflow-y: auto;
}

.task-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 0;
  border-bottom: 1px solid #f5f5f5;
  font-size: 13px;
}

.task-row:last-child {
  border-bottom: none;
}

.task-left {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}

.task-name {
  color: #1a1a1a;
  font-weight: 500;
}

.task-time {
  font-size: 11px;
  color: #909399;
}

.task-status {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  flex-shrink: 0;
  margin-left: 8px;
}

.task-status.completed,
.task-status.success {
  background: #e6f7ed;
  color: #27ae60;
}

.task-status.failed,
.task-status.error {
  background: #fdeaea;
  color: #e74c3c;
}

.task-status.pending,
.task-status.sending,
.task-status.executing {
  background: #fff4e5;
  color: #f39c12;
}

/* 终端日志 */
.terminal-section {
  background: #1e1e1e;
  border-radius: 12px;
  overflow: hidden;
  margin-bottom: 12px;
}

.terminal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 14px;
  color: #d4d4d4;
  font-size: 13px;
  font-weight: 600;
  border-bottom: 1px solid #2d2d2d;
}

.terminal-clear {
  font-size: 11px;
  color: #6cb6ff;
  cursor: pointer;
  font-weight: normal;
}

.terminal-body {
  padding: 10px 14px;
  font-family: 'Courier New', monospace;
  font-size: 12px;
  line-height: 1.7;
  max-height: 240px;
  overflow-y: auto;
  color: #d4d4d4;
}

.terminal-line {
  word-break: break-all;
  white-space: pre-wrap;
}

.terminal-line.cmd { color: #4ec9b0; }
.terminal-line.info { color: #6cb6ff; }
.terminal-line.success { color: #6ec96e; }
.terminal-line.error { color: #f87171; }
.terminal-line.warn { color: #f0b429; }

.t-prompt {
  color: #4ec9b0;
  margin-right: 6px;
}

.t-level {
  color: #c586c0;
  font-weight: bold;
  margin-right: 4px;
}
</style>
