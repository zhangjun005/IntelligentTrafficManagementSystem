<template>
  <div class="mobile-agent-page">
    <!-- 顶部工具栏 -->
    <div class="topbar">
      <div class="topbar-left">
        <span class="title">AI Agent</span>
        <span v-if="sessionId" class="session-tag">
          会话 {{ sessionId.slice(0, 8) }}
        </span>
      </div>
      <div class="topbar-right">
        <el-button text @click="openHistory" :title="'历史会话'">
          <el-icon><Clock /></el-icon>
        </el-button>
        <el-button text @click="onNewChat" :disabled="streaming" :title="'新对话'">
          <el-icon><Plus /></el-icon>
        </el-button>
      </div>
    </div>

    <!-- 路口过滤栏 -->
    <div class="filter-bar">
      <span class="filter-label">路口</span>
      <el-select v-model="filterIntersection" placeholder="全部" clearable size="small" class="intersection-select">
        <el-option label="全部" value="" />
        <el-option v-for="i in intersections" :key="i.id" :label="i.name" :value="i.id" />
      </el-select>
    </div>

    <!-- 消息流 -->
    <div class="messages" ref="messagesRef">
      <div v-if="!messages.length" class="empty-state">
        <el-icon :size="48"><ChatLineSquare /></el-icon>
        <h3>开始新会话</h3>
        <p>输入问题，Agent 实时推理并调用工具</p>
      </div>

      <AgentMessageRenderer
        v-for="msg in messages"
        :key="msg.id"
        :message="msg"
        @approve="onApprove"
        @reject="onReject"
      />
    </div>

    <!-- 输入区 -->
    <div class="input-area">
      <div class="input-row">
        <el-input
          v-model="inputText"
          type="textarea"
          :rows="1"
          :autosize="{ minRows: 1, maxRows: 4 }"
          placeholder="输入问题..."
          :disabled="streaming"
          @keydown.enter.exact.prevent="sendMessage"
        />
        <div class="input-actions">
          <el-button v-if="streaming" plain @click="onCancel">取消</el-button>
          <el-button
            type="primary"
            :loading="streaming"
            :disabled="!inputText.trim()"
            @click="sendMessage"
          >
            <el-icon><Promotion /></el-icon>
          </el-button>
        </div>
      </div>
    </div>

    <!-- 审批弹窗 -->
    <el-dialog
      v-model="approvalDialogVisible"
      title="⚠️ 待审批"
      width="90%"
      :show-close="false"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
    >
      <div v-if="currentApproval" class="approval-content">
        <div class="approval-tool-info">
          <span class="tool-name">{{ currentApproval.tool_name }}</span>
          <el-tag size="small" type="danger" effect="plain">高危操作</el-tag>
        </div>
        <div class="approval-step">步骤 {{ currentApproval.step }}</div>
        <div class="approval-args">
          <div class="args-label">调用参数</div>
          <pre>{{ JSON.stringify(currentApproval.tool_args, null, 2) }}</pre>
        </div>
      </div>
      <template #footer>
        <div class="approval-footer">
          <el-button @click="onReject(currentApproval?.token)">拒绝</el-button>
          <el-button type="primary" @click="onApprove(currentApproval?.token)">允许执行</el-button>
        </div>
      </template>
    </el-dialog>

    <!-- 历史抽屉 -->
    <el-drawer
      v-model="historyVisible"
      title="手动会话历史"
      direction="btt"
      size="70%"
      :with-header="true"
    >
      <div v-if="manualLoading" class="history-loading">
        <el-icon class="is-loading"><Loading /></el-icon>加载中
      </div>
      <div v-else-if="!manualSessions.length" class="history-empty">
        暂无手动会话
      </div>
      <div v-else class="history-list">
        <div
          v-for="s in manualSessions"
          :key="s.id"
          class="history-item"
          @click="openSessionById(s.id)"
        >
          <div class="history-item-head">
            <span class="history-time">{{ fmtTime(s.started_at) }}</span>
            <el-tag size="small" :type="statusType(s.status)">{{ s.status }}</el-tag>
          </div>
          <div v-if="s.user_query" class="history-summary">
            {{ truncate(s.user_query, 60) }}
          </div>
          <div v-else-if="s.summary" class="history-summary">
            {{ truncate(s.summary, 60) }}
          </div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import {
  Clock, Plus, ChatLineSquare, Promotion, Loading,
} from '@element-plus/icons-vue'
import AgentMessageRenderer from '@/components/AgentChat/AgentMessageRenderer.vue'
import {
  agentV3Stream, agentV3ListSessions, agentV3GetSession, agentV3Approve,
} from '@/api/agent'
import request from '@/utils/api'

const sessionId = ref(null)
const filterIntersection = ref('')
const inputText = ref('')
const streaming = ref(false)
const messages = ref([])
const messagesRef = ref(null)
const intersections = ref([])

const pendingApprovals = ref({})
const currentApproval = ref(null)
const approvalDialogVisible = ref(false)

const historyVisible = ref(false)
const manualLoading = ref(false)
const manualSessions = ref([])

const SH_TZ = 'Asia/Shanghai'

function fmtTime(isoStr) {
  if (!isoStr) return ''
  try {
    const d = new Date(isoStr)
    const now = new Date()
    const isToday = d.toDateString() === now.toDateString()
    if (isToday) {
      return d.toLocaleString('zh-CN', { timeZone: SH_TZ, hour: '2-digit', minute: '2-digit' })
    }
    return d.toLocaleString('zh-CN', { timeZone: SH_TZ, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
  } catch { return isoStr }
}

function truncate(s, n) {
  if (!s) return ''
  return s.length > n ? s.slice(0, n) + '...' : s
}

function statusType(s) {
  return { running: 'warning', done: 'success', failed: 'danger' }[s] || 'info'
}

async function loadIntersections() {
  try {
    const res = await request({ url: '/intersections/', method: 'get' })
    intersections.value = res.intersections || res.items || (Array.isArray(res) ? res : [])
  } catch (e) { intersections.value = [] }
}

async function loadManualSessions() {
  manualLoading.value = true
  try {
    const res = await agentV3ListSessions({ limit: 50 })
    if (res.success) {
      manualSessions.value = (res.sessions || []).filter(
        s => !['big', 'medium', 'small'].includes(s.trigger_type)
      ).slice(0, 30)
    }
  } catch (e) {
    console.error('loadManualSessions error', e)
  } finally {
    manualLoading.value = false
  }
}

function openHistory() {
  historyVisible.value = true
  loadManualSessions()
}

function reactiveMsg() {
  return reactive({
    id: `a-${Date.now()}`,
    role: 'assistant',
    content: '',
    streamingText: '',
    sessionId: null,
    steps: [],
    status: 'streaming',
    confidence: 0,
    toolsUsed: [],
    error: null,
  })
}

async function sendMessage() {
  const query = inputText.value.trim()
  if (!query || streaming.value) return

  messages.value.push({
    id: `u-${Date.now()}`,
    role: 'user',
    content: query,
  })
  inputText.value = ''

  const assistant = reactiveMsg()
  messages.value.push(assistant)
  streaming.value = true

  try {
    for await (const { event, data } of agentV3Stream({
      query,
      intersectionId: filterIntersection.value || null,
      sessionId: sessionId.value,
    })) {
      switch (event) {
        case 'init':
          sessionId.value = data.session_id
          assistant.sessionId = data.session_id
          break
        case 'thinking':
          assistant.steps.push({ step: data.step, type: 'thinking', content: data.thought })
          break
        case 'action':
          assistant.steps.push({ step: data.step, type: 'action', tool: data.tool_name, args: data.tool_args, thought: data.thought })
          break
        case 'waiting_approval': {
          pendingApprovals.value[data.approval_token] = {
            tool_name: data.tool_name,
            tool_args: data.tool_args,
            step: data.step,
            token: data.approval_token,
          }
          // 立即弹出第一个待审批项
          if (!approvalDialogVisible.value) {
            currentApproval.value = { ...pendingApprovals.value[data.approval_token], token: data.approval_token }
            approvalDialogVisible.value = true
          }
          assistant.steps.push({
            step: data.step,
            type: 'action',
            tool: data.tool_name,
            args: data.tool_args,
            thought: data.thought,
            _waiting: true,
            _approval_token: data.approval_token,
          })
          break
        }
        case 'observation': {
          const last = assistant.steps[assistant.steps.length - 1]
          if (last?.type === 'action') {
            Object.assign(last, { observation: data.result, observationText: data.observation, success: data.success, duration: data.duration_ms, denied: data.denied })
          } else {
            assistant.steps.push({ step: data.step, type: 'observation', tool: data.tool_name, content: data.observation, raw: data.result })
          }
          break
        }
        case 'token':
          assistant.streamingText += data.text || ''
          break
        case 'done':
          Object.assign(assistant, { content: data.answer, confidence: data.confidence, status: 'done', toolsUsed: data.tools_called || [] })
          break
        case 'error':
          assistant.content += `\n\n[错误] ${data.message || JSON.stringify(data)}`
          assistant.status = 'failed'
          assistant.error = data.message
          break
      }
      scrollToBottom()
    }
  } catch (e) {
    assistant.content += `\n\n[连接错误] ${e.message}`
    assistant.status = 'failed'
  } finally {
    streaming.value = false
    if (historyVisible.value) loadManualSessions()
  }
}

function onCancel() {
  streaming.value = false
  ElMessage.info('已取消（前端断开，需等待后端超时）')
}

async function onApprove(approvalToken) {
  if (!approvalToken) return
  try {
    await agentV3Approve(approvalToken, true)
    ElMessage.success('已允许执行')
    delete pendingApprovals.value[approvalToken]
    approvalDialogVisible.value = false
    currentApproval.value = null
    // 弹下一个待审批
    const nextKey = Object.keys(pendingApprovals.value)[0]
    if (nextKey) {
      currentApproval.value = { ...pendingApprovals.value[nextKey], token: nextKey }
      approvalDialogVisible.value = true
    }
  } catch (e) {
    ElMessage.error(`审批失败: ${e.message}`)
  }
}

async function onReject(approvalToken) {
  if (!approvalToken) return
  try {
    await agentV3Approve(approvalToken, false)
    ElMessage.info('已拒绝执行')
    delete pendingApprovals.value[approvalToken]
    approvalDialogVisible.value = false
    currentApproval.value = null
    const nextKey = Object.keys(pendingApprovals.value)[0]
    if (nextKey) {
      currentApproval.value = { ...pendingApprovals.value[nextKey], token: nextKey }
      approvalDialogVisible.value = true
    }
  } catch (e) {
    ElMessage.error(`审批失败: ${e.message}`)
  }
}

async function openSessionById(id) {
  if (!id) return
  historyVisible.value = false
  try {
    const detail = await agentV3GetSession(id)
    const msgs = detail.messages || []
    messages.value = []
    for (const m of msgs) {
      if (m.role === 'user') {
        messages.value.push({ id: `u-${m.timestamp || Date.now()}`, role: 'user', content: m.content })
      } else if (m.role === 'assistant') {
        messages.value.push({
          id: `a-${m.timestamp || Date.now()}`,
          role: 'assistant',
          content: m.content,
          sessionId: id,
          steps: m.steps || [],
          streamingText: '',
          status: 'done',
          toolsUsed: m.tools_used || [],
          is_history: true,
        })
      }
    }
    sessionId.value = id
    scrollToBottom()
  } catch (e) {
    ElMessage.error(`加载会话失败: ${e.message || e}`)
  }
}

function onNewChat() {
  if (streaming.value) { ElMessage.warning('正在执行中'); return }
  messages.value = []
  sessionId.value = null
  inputText.value = ''
  pendingApprovals.value = {}
  approvalDialogVisible.value = false
  currentApproval.value = null
}

function scrollToBottom() {
  nextTick(() => {
    if (messagesRef.value) messagesRef.value.scrollTop = messagesRef.value.scrollHeight
  })
}

onMounted(() => {
  loadIntersections()
})
</script>

<style scoped>
.mobile-agent-page {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 56px);
  background: #f1f5f9;
  font-family: 'PingFang SC', 'Microsoft YaHei', sans-serif;
}

/* ---- topbar ---- */
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  background: #ffffff;
  border-bottom: 1px solid #e2e8f0;
  flex-shrink: 0;
}
.topbar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.title {
  font-size: 17px;
  font-weight: 600;
  color: #0f172a;
}
.session-tag {
  font-size: 12px;
  color: #0369a1;
  background: #e0f2fe;
  padding: 2px 8px;
  font-family: monospace;
}
.topbar-right {
  display: flex;
  gap: 4px;
}

/* ---- filter bar ---- */
.filter-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  background: #ffffff;
  border-bottom: 1px solid #e2e8f0;
  flex-shrink: 0;
}
.filter-label {
  font-size: 13px;
  color: #475569;
  flex-shrink: 0;
}
.intersection-select {
  flex: 1;
}

/* ---- messages ---- */
.messages {
  flex: 1;
  overflow-y: auto;
  padding: 12px 14px;
  -webkit-overflow-scrolling: touch;
}
.empty-state {
  text-align: center;
  color: #94a3b8;
  padding: 60px 16px;
}
.empty-state h3 {
  margin: 16px 0 8px;
  color: #0f172a;
  font-size: 18px;
}
.empty-state p {
  font-size: 14px;
  margin: 4px 0;
  color: #475569;
}

/* ---- input area ---- */
.input-area {
  background: #ffffff;
  border-top: 1px solid #e2e8f0;
  padding: 10px 12px;
  padding-bottom: calc(10px + env(safe-area-inset-bottom));
  flex-shrink: 0;
}
.input-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}
.input-row :deep(.el-textarea) {
  flex: 1;
}
.input-row :deep(.el-textarea__inner) {
  resize: none;
  border-radius: 18px;
  padding: 8px 14px;
  font-size: 15px;
  line-height: 1.5;
  min-height: 36px !important;
}
.input-actions {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
}

/* ---- 审批弹窗内容 ---- */
.approval-content {
  font-size: 14px;
}
.approval-tool-info {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.tool-name {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 15px;
  color: #0369a1;
  font-weight: 600;
}
.approval-step {
  font-size: 12px;
  color: #94a3b8;
  margin-bottom: 14px;
}
.approval-args {
  margin-top: 12px;
}
.args-label {
  font-size: 12px;
  color: #64748b;
  margin-bottom: 6px;
}
.approval-args pre {
  margin: 0;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  padding: 10px 12px;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  max-height: 200px;
  overflow-y: auto;
  color: #1f2937;
  border-radius: 6px;
  word-break: break-all;
  white-space: pre-wrap;
}
.approval-footer {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
}

/* ---- 历史抽屉 ---- */
.history-loading,
.history-empty {
  text-align: center;
  padding: 40px 16px;
  color: #94a3b8;
  font-size: 14px;
}
.history-list {
  padding: 8px 0;
}
.history-item {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-left: 3px solid #06b6d4;
  padding: 10px 14px;
  margin: 8px 14px;
  border-radius: 6px;
  cursor: pointer;
}
.history-item:active {
  background: #f1f5f9;
}
.history-item-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
}
.history-time {
  color: #475569;
  font-family: monospace;
  font-size: 12px;
}
.history-summary {
  font-size: 13px;
  color: #1f2937;
  line-height: 1.5;
  word-break: break-word;
}
</style>
