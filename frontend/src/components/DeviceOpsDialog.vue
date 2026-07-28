<!--
  设备运维弹窗（公共组件）

  Props:
    modelValue   : 弹窗开关（v-model）
    deviceId     : 设备 ID（必填）
    deviceName   : 设备名称（显示用）

  用法：
    <DeviceOpsDialog v-model="open" :device-id="id" :device-name="name" />
-->
<template>
  <el-dialog
    :model-value="modelValue"
    @update:model-value="$emit('update:modelValue', $event)"
    :title="`运维操作 - ${deviceName || deviceId}`"
    width="680px"
    :close-on-click-modal="false"
    destroy-on-close
    @closed="onClosed"
  >
    <div class="ops-dialog-body">
      <!-- 运维操作网格 -->
      <div class="ops-buttons-grid">
        <div
          v-for="op in availableOperations"
          :key="op.id"
          class="op-btn"
          @click="handleOperation(op)"
        >
          <el-icon :size="22">
            <component :is="getIconComponent(op.icon)" />
          </el-icon>
          <span>{{ op.name }}</span>
        </div>
        <div class="op-btn code-btn" @click="codeBrowserExpanded = !codeBrowserExpanded">
          <el-icon :size="22"><Document /></el-icon>
          <span>{{ codeBrowserExpanded ? '收起代码' : '代码浏览' }}</span>
        </div>
      </div>

      <!-- 代码浏览（展开时） -->
      <div v-if="codeBrowserExpanded" class="code-browser-section">
        <div class="code-browser-layout">
          <div class="tree-panel">
            <div class="panel-title">
              项目目录
              <el-button
                type="primary"
                size="small"
                :loading="treeLoading"
                @click="loadProjectTree"
                style="margin-left: auto;"
              >
                刷新
              </el-button>
            </div>
            <div v-if="treeError" class="panel-empty panel-error">{{ treeError }}</div>
            <div v-else-if="treeLoading" class="panel-empty">加载中...</div>
            <div v-else-if="!projectTree.length" class="panel-empty">暂无目录</div>
            <div v-else class="tree-list">
              <div v-for="node in projectTree" :key="node.path || node.label">
                <div class="tree-node-label" :class="node.type" @click="handleTreeNodeClick(node)">
                  {{ node.type === 'directory' ? '📁' : '📄' }} {{ node.label }}
                </div>
                <div v-if="node.children?.length" class="tree-children">
                  <div v-for="child in node.children" :key="child.path || child.label">
                    <div class="tree-node-label" :class="child.type" @click="handleTreeNodeClick(child)">
                      {{ child.type === 'directory' ? '📁' : '📄' }} {{ child.label }}
                    </div>
                    <div v-if="child.children?.length" class="tree-children">
                      <div v-for="gc in child.children" :key="gc.path || gc.label">
                        <div class="tree-node-label" :class="gc.type" @click="handleTreeNodeClick(gc)">
                          {{ gc.type === 'directory' ? '📁' : '📄' }} {{ gc.label }}
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <div class="file-panel">
            <div class="panel-title">文件内容</div>
            <div v-if="selectedFilePath" class="selected-path">{{ selectedFilePath }}</div>
            <div v-if="fileError" class="panel-empty panel-error">{{ fileError }}</div>
            <div v-else-if="fileLoading" class="panel-empty">加载中...</div>
            <div v-else-if="!selectedFilePath" class="panel-empty">点击文件查看</div>
            <pre v-else class="file-content">{{ fileContent || '文件为空' }}</pre>
          </div>
        </div>
      </div>

      <!-- 命令行（流式） -->
      <div
        v-if="terminalLines.length && !codeBrowserExpanded"
        class="terminal-output"
        ref="terminalRef"
      >
        <div
          v-for="(line, idx) in displayTerminalLines"
          :key="line._id ?? idx"
          class="terminal-line"
          :class="line.type || 'info'"
        >
          <span class="t-prompt">›</span>
          <template v-if="line.type === 'log'">
            <span class="t-level">[{{ line.level }}]</span> {{ line.text }}
          </template>
          <template v-else>{{ line.text }}</template>
        </div>
      </div>

      <!-- 最近任务 -->
      <div class="tasks-section">
        <div class="section-header" @click="tasksExpanded = !tasksExpanded" style="cursor:pointer;">
          <h4>最近任务</h4>
          <el-icon class="collapse-arrow" :class="{ expanded: tasksExpanded }"><ArrowDown /></el-icon>
        </div>
        <div v-show="tasksExpanded" class="tasks-scroll">
          <div v-if="!deviceTasks.length" class="panel-empty">暂无任务记录</div>
          <div v-else>
            <div v-for="task in deviceTasks.slice(0, 10)" :key="task.task_id" class="task-row">
              <span class="task-name">{{ getOperationName(task.operation) }}</span>
              <el-tag :type="getTaskTagType(task.status)" size="small">{{ getTaskStatusLabel(task.status) }}</el-tag>
              <span class="task-time">{{ formatTime(task.created_at) }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <template #footer>
      <el-button @click="close">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, computed, watch, onBeforeUnmount, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  RefreshRight,
  RefreshLeft,
  Document,
  Monitor,
  Delete,
  Timer,
  Connection,
  Download,
  ArrowDown
} from '@element-plus/icons-vue'
import {
  getAvailableOperations,
  operateDevice,
  getDeviceOperationTasks
} from '@/api/deviceOps'
import {
  createProjectTreeCommand,
  createProjectFileCommand,
  getDeviceCommandDetail
} from '@/api/device'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  deviceId: { type: String, required: true },
  deviceName: { type: String, default: '' }
})
const emit = defineEmits(['update:modelValue'])

const close = () => emit('update:modelValue', false)

// ============== 状态 ==============
const availableOperations = ref([])
const deviceTasks = ref([])
const projectTree = ref([])
const selectedFilePath = ref('')
const fileContent = ref('')
const treeLoading = ref(false)
const fileLoading = ref(false)
const treeError = ref('')
const fileError = ref('')
const activeTreeCommandId = ref('')
const activeFileCommandId = ref('')
const codeBrowserExpanded = ref(false)
const tasksExpanded = ref(false)
const terminalLines = ref([])
const terminalRef = ref(null)
const MAX_TERMINAL_LINES = 500

const displayTerminalLines = computed(() => {
  if (terminalLines.value.length <= MAX_TERMINAL_LINES) return terminalLines.value
  return terminalLines.value.slice(-MAX_TERMINAL_LINES)
})

let commandPollingTimer = null
let taskPollingTimer = null
let operationPollingTimer = null
let terminalLineId = 0

// ============== 图标映射 ==============
const iconMap = {
  Refresh: RefreshRight,
  RefreshLeft: RefreshLeft,
  Document: Document,
  Monitor: Monitor,
  Delete: Delete,
  Timer: Timer,
  Connection: Connection,
  Download: Download
}
const getIconComponent = (iconName) => iconMap[iconName] || RefreshRight

// ============== 工具函数 ==============
const appendTerminalLine = (text, type = 'info') => {
  terminalLines.value.push({
    _id: ++terminalLineId,
    type,
    text,
    time: new Date().toLocaleTimeString()
  })
  scrollToBottom()
}

const scrollToBottom = () => {
  setTimeout(() => {
    if (terminalRef.value) {
      terminalRef.value.scrollTop = terminalRef.value.scrollHeight
    }
  }, 30)
}

const stopCommandPolling = () => {
  if (commandPollingTimer) {
    clearTimeout(commandPollingTimer)
    commandPollingTimer = null
  }
}

const stopTaskPolling = () => {
  if (taskPollingTimer) {
    clearInterval(taskPollingTimer)
    taskPollingTimer = null
  }
}

const startTaskPolling = () => {
  stopTaskPolling()
  taskPollingTimer = setInterval(async () => {
    if (!props.deviceId) return
    try {
      const tasksRes = await getDeviceOperationTasks(props.deviceId)
      deviceTasks.value = tasksRes
    } catch (e) {
      // ignore polling errors silently
    }
  }, 5000)
}

const resetCodeBrowserState = () => {
  stopCommandPolling()
  projectTree.value = []
  selectedFilePath.value = ''
  fileContent.value = ''
  treeError.value = ''
  fileError.value = ''
  treeLoading.value = false
  fileLoading.value = false
  activeTreeCommandId.value = ''
  activeFileCommandId.value = ''
}

const normalizeCommandPayload = (payload) => {
  if (!payload) return null
  if (payload.command) return payload.command
  if (payload.data?.command) return payload.data.command
  if (payload.data && payload.data.id && payload.data.status) return payload.data
  return payload
}

const extractCommandResult = (command) => {
  if (!command) return null
  const raw = command.result ?? command.data?.result ?? command.payload?.result ?? null
  if (typeof raw === 'string') {
    try { return JSON.parse(raw) } catch { return raw }
  }
  return raw
}

const pollCommandUntilDone = async (deviceId, commandId, onSuccess, onFailed) => {
  const maxAttempts = 30
  let attempt = 0

  stopCommandPolling()

  const poll = async () => {
    attempt += 1

    try {
      const response = await getDeviceCommandDetail(deviceId, commandId)
      const command = normalizeCommandPayload(response)
      const status = command?.status

      if (status === 'executed' || status === 'completed') {
        stopCommandPolling()
        onSuccess(command)
        return
      }

      if (['failed', 'expired', 'cancelled'].includes(status)) {
        stopCommandPolling()
        onFailed(command)
        return
      }

      if (attempt >= maxAttempts) {
        stopCommandPolling()
        onFailed({ error_message: '命令执行超时，请稍后重试。' })
        return
      }

      commandPollingTimer = window.setTimeout(poll, 2000)
    } catch (error) {
      stopCommandPolling()
      onFailed({ error_message: error.message || '获取命令结果失败' })
    }
  }

  await poll()
}

const normalizeTreeNodes = (nodes = []) => {
  return nodes.map(node => {
    const children = normalizeTreeNodes(node.children || node.items || [])
    const nodePath = node.path || node.full_path || node.name || ''
    const isDirectory = node.type === 'directory' || node.is_dir || node.kind === 'directory' || children.length > 0
    return {
      label: node.name || node.label || nodePath || '未命名',
      path: nodePath,
      type: isDirectory ? 'directory' : 'file',
      children
    }
  })
}

const applyProjectTreeResult = (command) => {
  const result = extractCommandResult(command)
  const treeNodes = result?.tree || result?.items || result?.nodes || result?.entries || []
  projectTree.value = normalizeTreeNodes(treeNodes)
  treeError.value = projectTree.value.length ? '' : '设备未返回可展示的目录结构。'
}

const applyProjectFileResult = (command) => {
  const result = extractCommandResult(command)
  fileContent.value = result?.content || result?.text || result?.file_content || ''
  if (!fileContent.value) {
    fileError.value = '设备未返回文件内容。'
  }
}

const loadProjectTree = async () => {
  if (!props.deviceId) return

  treeLoading.value = true
  treeError.value = ''
  projectTree.value = []
  selectedFilePath.value = ''
  fileContent.value = ''
  fileError.value = ''

  try {
    const sessionId = `session_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    const response = await createProjectTreeCommand(props.deviceId, {
      session_id: sessionId,
      root: 'docs',
      max_depth: 3
    })
    const command = normalizeCommandPayload(response)
    const commandId = command?.id || command?.command_id

    if (!commandId) {
      throw new Error('未获取到目录查询命令ID')
    }

    activeTreeCommandId.value = commandId

    await pollCommandUntilDone(
      props.deviceId,
      commandId,
      (resolvedCommand) => {
        activeTreeCommandId.value = ''
        treeLoading.value = false
        applyProjectTreeResult(resolvedCommand)
      },
      (failedCommand) => {
        activeTreeCommandId.value = ''
        treeLoading.value = false
        treeError.value = failedCommand?.error_message || failedCommand?.error || '目录加载失败'
      }
    )
  } catch (error) {
    treeLoading.value = false
    treeError.value = error.message || '目录加载失败'
  }
}

const handleTreeNodeClick = async (node) => {
  if (!props.deviceId || !node || node.type === 'directory' || !node.path) return

  selectedFilePath.value = node.path
  fileLoading.value = true
  fileError.value = ''
  fileContent.value = ''

  try {
    const fileSessionId = `session_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    const response = await createProjectFileCommand(props.deviceId, {
      session_id: fileSessionId,
      root: 'docs',
      path: node.path,
      start_line: 1,
      limit_lines: 200,
      max_bytes: 32768
    })
    const command = normalizeCommandPayload(response)
    const commandId = command?.id || command?.command_id

    if (!commandId) {
      throw new Error('未获取到文件读取命令ID')
    }

    activeFileCommandId.value = commandId

    await pollCommandUntilDone(
      props.deviceId,
      commandId,
      (resolvedCommand) => {
        activeFileCommandId.value = ''
        fileLoading.value = false
        applyProjectFileResult(resolvedCommand)
      },
      (failedCommand) => {
        activeFileCommandId.value = ''
        fileLoading.value = false
        fileError.value = failedCommand?.error_message || failedCommand?.error || '文件加载失败'
      }
    )
  } catch (error) {
    fileLoading.value = false
    fileError.value = error.message || '文件加载失败'
  }
}

const pollOperationUntilDone = async (deviceId, taskId, onSuccess, onFailed) => {
  const maxAttempts = 30
  let attempt = 0

  if (operationPollingTimer) {
    clearTimeout(operationPollingTimer)
  }

  const poll = async () => {
    attempt += 1

    try {
      const tasksRes = await getDeviceOperationTasks(deviceId)
      const task = tasksRes.find(t => t.task_id === taskId)

      if (!task) {
        if (attempt >= maxAttempts) {
          onFailed({ error_message: '未找到任务记录' })
          return
        }
        operationPollingTimer = window.setTimeout(poll, 2000)
        return
      }

      const status = task.status
      appendTerminalLine(`[${attempt}] 状态: ${status} - ${task.message || ''}`, 'info')

      if (['completed', 'success'].includes(status)) {
        onSuccess(task)
        return
      }

      if (['failed', 'error', 'cancelled'].includes(status)) {
        onFailed(task)
        return
      }

      if (attempt >= maxAttempts) {
        onFailed({ error_message: '命令执行超时，请稍后重试。' })
        return
      }

      operationPollingTimer = window.setTimeout(poll, 2000)
    } catch (error) {
      if (attempt >= maxAttempts) {
        onFailed({ error_message: error.message || '获取任务状态失败' })
      } else {
        operationPollingTimer = window.setTimeout(poll, 2000)
      }
    }
  }

  await poll()
}

const handleOperation = async (op) => {
  if (!props.deviceId) return

  if (op.confirm_required) {
    try {
      await ElMessageBox.confirm(`确定要执行 "${op.name}" 操作吗？`, '确认操作', { type: 'warning' })
    } catch {
      return
    }
  }

  terminalLines.value = []
  terminalLines.value.push({
    _id: ++terminalLineId,
    type: 'cmd',
    text: `$ ${op.name}`,
    time: new Date().toLocaleTimeString()
  })
  scrollToBottom()

  try {
    const res = await operateDevice(props.deviceId, { operation: op.id, params: {} })
    const taskId = res.task_id
    appendTerminalLine(`任务已创建: ${taskId}，等待设备响应...`, 'info')

    await pollOperationUntilDone(
      props.deviceId,
      taskId,
      (task) => {
        appendTerminalLine(`✅ 操作完成`, 'success')
        if (task.result) {
          try {
            const parsed = JSON.parse(task.result)
            appendTerminalLine('📋 返回数据:', 'info')
            if (typeof parsed === 'object') {
              Object.entries(parsed).forEach(([k, v]) => {
                appendTerminalLine(`  ${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`, 'info')
              })
            } else {
              appendTerminalLine(`  ${parsed}`, 'info')
            }
          } catch {
            appendTerminalLine(`  ${task.result}`, 'info')
          }
        }
        if (task.error) {
          appendTerminalLine(`⚠️ 错误信息: ${task.error}`, 'error')
        }
        getDeviceOperationTasks(props.deviceId).then(tasksRes => {
          deviceTasks.value = tasksRes
        })
      },
      (task) => {
        appendTerminalLine(`❌ 操作失败: ${task?.error || task?.message || '未知错误'}`, 'error')
        getDeviceOperationTasks(props.deviceId).then(tasksRes => {
          deviceTasks.value = tasksRes
        })
      }
    )
  } catch (error) {
    ElMessage.error('操作失败: ' + (error.message || '未知错误'))
    appendTerminalLine('错误: ' + (error.message || '未知错误'), 'error')
  }

  scrollToBottom()
}

const formatTime = (timeStr) => {
  if (!timeStr) return '-'
  return new Date(timeStr).toLocaleString('zh-CN')
}

const getTaskTagType = (status) => {
  const types = {
    pending: 'info',
    sending: 'warning',
    executing: '',
    completed: 'success',
    failed: 'danger'
  }
  return types[status] || 'info'
}

const getTaskStatusLabel = (status) => {
  const labels = {
    pending: '等待',
    sending: '发送',
    executing: '执行',
    completed: '完成',
    failed: '失败'
  }
  return labels[status] || status
}

const getOperationName = (opId) => {
  const op = availableOperations.value.find(o => o.id === opId)
  return op?.name || opId
}

// ============== 生命周期 ==============
const loadAvailableOperations = async () => {
  try {
    const opsRes = await getAvailableOperations()
    availableOperations.value = opsRes || []
  } catch (e) {
    availableOperations.value = []
  }
}

const loadDeviceTasks = async () => {
  if (!props.deviceId) return
  try {
    const tasksRes = await getDeviceOperationTasks(props.deviceId)
    deviceTasks.value = tasksRes || []
  } catch (e) {
    deviceTasks.value = []
  }
}

const onClosed = () => {
  stopCommandPolling()
  stopTaskPolling()
  if (operationPollingTimer) {
    clearTimeout(operationPollingTimer)
    operationPollingTimer = null
  }
  terminalLines.value = []
  resetCodeBrowserState()
}

// 打开弹窗时加载
watch(() => props.modelValue, async (val) => {
  if (val) {
    await nextTick()
    await loadAvailableOperations()
    await loadDeviceTasks()
    startTaskPolling()
  } else {
    stopTaskPolling()
  }
})

watch(() => props.deviceId, async () => {
  if (props.modelValue) {
    await loadAvailableOperations()
    await loadDeviceTasks()
  }
})

onBeforeUnmount(() => {
  stopCommandPolling()
  stopTaskPolling()
  if (operationPollingTimer) {
    clearTimeout(operationPollingTimer)
    operationPollingTimer = null
  }
})
</script>

<style scoped>
.ops-dialog-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.ops-buttons-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 10px;
}

.op-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 12px 6px;
  background: #f5f7fa;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  color: #606266;
  gap: 6px;
}

.op-btn:hover {
  background: #ecf5ff;
  border-color: #409eff;
  color: #409eff;
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.15);
}

.op-btn.code-btn {
  background: #fdf6ec;
  border-color: #faecd8;
  color: #e6a23c;
}

.op-btn.code-btn:hover {
  background: #fdf0d9;
  border-color: #e6a23c;
}

.code-browser-section {
  border: 1px solid #ebeef5;
  border-radius: 6px;
  overflow: hidden;
}

.code-browser-layout {
  display: grid;
  grid-template-columns: 220px 1fr;
  min-height: 260px;
}

.tree-panel,
.file-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.tree-panel {
  border-right: 1px solid #ebeef5;
  background: #fafbfc;
}

.panel-title {
  padding: 8px 12px;
  background: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  display: flex;
  align-items: center;
}

.tree-list {
  padding: 8px 0;
  overflow-y: auto;
  flex: 1;
  max-height: 320px;
}

.tree-node-label {
  padding: 5px 12px;
  cursor: pointer;
  font-size: 13px;
  color: #606266;
  transition: background 0.15s;
  user-select: none;
}

.tree-node-label:hover {
  background: #ecf5ff;
  color: #409eff;
}

.tree-node-label.file {
  color: #606266;
}

.tree-children {
  padding-left: 16px;
}

.file-panel {
  background: #fff;
}

.selected-path {
  padding: 6px 12px;
  background: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
  font-size: 12px;
  color: #909399;
  font-family: 'Courier New', monospace;
}

.file-content {
  flex: 1;
  margin: 0;
  padding: 12px;
  background: #1e1e1e;
  color: #d4d4d4;
  font-family: 'Courier New', monospace;
  font-size: 12px;
  line-height: 1.6;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 320px;
}

.panel-empty {
  padding: 20px;
  text-align: center;
  color: #909399;
  font-size: 13px;
}

.panel-empty.panel-error {
  color: #f56c6c;
}

.terminal-output {
  background: #1e1e1e;
  border-radius: 6px;
  padding: 10px 12px;
  max-height: 240px;
  overflow-y: auto;
  font-family: 'Courier New', monospace;
  font-size: 12px;
}

.terminal-line {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 2px 0;
  color: #d4d4d4;
  line-height: 1.5;
}

.terminal-line.cmd {
  color: #67c23a;
  font-weight: 600;
}

.terminal-line.success {
  color: #67c23a;
}

.terminal-line.error {
  color: #f56c6c;
}

.terminal-line.info {
  color: #d4d4d4;
}

.t-prompt {
  color: #67c23a;
  font-weight: 700;
}

.t-level {
  color: #e6a23c;
  margin-right: 4px;
}

.tasks-section {
  border: 1px solid #ebeef5;
  border-radius: 6px;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 14px;
  background: #f5f7fa;
  border-radius: 6px 6px 0 0;
}

.section-header h4 {
  margin: 0;
  font-size: 14px;
  color: #303133;
}

.collapse-arrow {
  transition: transform 0.2s;
  color: #909399;
}

.collapse-arrow.expanded {
  transform: rotate(180deg);
}

.tasks-scroll {
  padding: 8px 0;
  max-height: 240px;
  overflow-y: auto;
}

.task-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 14px;
  font-size: 13px;
}

.task-name {
  flex: 1;
  color: #606266;
}

.task-time {
  color: #909399;
  font-size: 12px;
}
</style>