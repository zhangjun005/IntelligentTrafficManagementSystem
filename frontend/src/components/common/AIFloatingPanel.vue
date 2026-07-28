<template>
  <div class="ai-floating-assistant">
    <!-- 悬浮球按钮 -->
    <transition name="fab-transition">
      <div
        v-if="!isExpanded"
        class="floating-action-button"
        :class="{ 'has-notification': hasNotification }"
        @click="expandPanel"
        :title="'打开AI助手'"
      >
        <el-icon :size="24"><MagicStick /></el-icon>
        <span class="fab-pulse"></span>
      </div>
    </transition>

    <!-- 展开面板 -->
    <transition name="panel-transition">
      <div v-if="isExpanded" class="assistant-panel" :style="panelStyle">
        <!-- 面板头部 -->
        <div class="panel-header">
          <div class="panel-title">
            <el-icon :size="20"><MagicStick /></el-icon>
            <span>AI 智能助手</span>
            <el-tag size="small" :type="connectionStatus === 'connected' ? 'success' : 'danger'" class="status-tag">
              {{ connectionStatus === 'connected' ? '在线' : '离线' }}
            </el-tag>
          </div>
          <div class="panel-actions">
            <el-button text size="small" @click="minimize" title="最小化">
              <el-icon><Minus /></el-icon>
            </el-button>
            <el-button text size="small" @click="closePanel" title="关闭">
              <el-icon><Close /></el-icon>
            </el-button>
          </div>
        </div>

        <!-- 页面上下文 -->
        <div class="page-context" v-if="currentContext">
          <div class="context-label">
            <el-icon><Location /></el-icon>
            <span>当前页面：{{ currentContext.pageName }}</span>
          </div>
          <div class="context-tags" v-if="currentContext.tags">
            <el-tag
              v-for="tag in currentContext.tags.slice(0, 3)"
              :key="tag"
              size="small"
              type="info"
            >
              {{ tag }}
            </el-tag>
          </div>
        </div>

        <!-- AI发现 -->
        <div class="ai-findings" v-if="findings.length > 0">
          <div class="findings-header">
            <el-icon><ReadingLamp /></el-icon>
            <span>AI 发现</span>
            <span class="finding-count">{{ findings.length }}</span>
          </div>
          <div class="findings-list">
            <div
              v-for="(finding, index) in findings.slice(0, 3)"
              :key="index"
              class="finding-item"
              @click="applyFinding(finding)"
            >
              <div class="finding-icon">
                <el-icon><component :is="getFindingIcon(finding.type)" /></el-icon>
              </div>
              <div class="finding-content">
                <div class="finding-title">{{ finding.title }}</div>
                <div class="finding-desc">{{ finding.description }}</div>
              </div>
              <el-button
                v-if="finding.actionable"
                size="small"
                type="primary"
                @click.stop="applyFinding(finding)"
              >
                应用
              </el-button>
            </div>
          </div>
        </div>

        <!-- 消息列表 -->
        <div class="message-list" ref="messageListRef">
          <div
            v-for="(msg, index) in messages"
            :key="index"
            :class="['message-item', msg.role]"
          >
            <div class="message-avatar">
              <el-icon v-if="msg.role === 'assistant'" :size="16"><MagicStick /></el-icon>
              <el-icon v-else :size="16"><User /></el-icon>
            </div>
            <div class="message-content">
              <div class="message-text" v-html="formatMessage(msg.content)"></div>
            </div>
          </div>

          <!-- 思考中 -->
          <div v-if="loading" class="message-item assistant">
            <div class="message-avatar">
              <el-icon :size="16" class="thinking-icon"><Loading /></el-icon>
            </div>
            <div class="message-content">
              <div class="thinking-indicator">
                <span>思考中...</span>
                <span class="thinking-dots"><span></span><span></span><span></span></span>
              </div>
            </div>
          </div>
        </div>

        <!-- 快捷操作 -->
        <div class="quick-actions" v-if="quickActions.length > 0">
          <div class="quick-actions-label">快捷操作</div>
          <div class="quick-actions-grid">
            <div
              v-for="action in quickActions"
              :key="action.id"
              class="quick-action-item"
              @click="executeQuickAction(action)"
            >
              <span class="action-emoji">{{ action.emoji }}</span>
              <span class="action-label">{{ action.label }}</span>
            </div>
          </div>
        </div>

        <!-- 输入区域 -->
        <div class="input-area">
          <el-input
            v-model="inputText"
            placeholder="输入问题..."
            :disabled="loading"
            @keydown.enter="sendMessage"
            size="default"
          />
          <el-button
            type="primary"
            :disabled="!inputText.trim() || loading"
            :loading="loading"
            @click="sendMessage"
          >
            <el-icon><Promotion /></el-icon>
          </el-button>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import {
  MagicStick, Minus, Close, Location, ReadingLamp,
  User, Promotion, Loading, CircleCheck, Warning,
  Setting, TrendCharts, Document, Timer, DataLine,
  Odometer
} from '@element-plus/icons-vue'
import { agentQuery, initAgentSession } from '@/api/agent'

const props = defineProps({
  pageContext: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['finding-applied', 'panel-toggle'])

// 状态
const isExpanded = ref(false)
const inputText = ref('')
const messages = ref([])
const loading = ref(false)
const connectionStatus = ref('connected')
const hasNotification = ref(false)
const messageListRef = ref(null)
const sessionId = ref(null)

// 位置
const panelPosition = ref({ bottom: 100, right: 20 })
const panelStyle = computed(() => ({
  bottom: `${panelPosition.value.bottom}px`,
  right: `${panelPosition.value.right}px`
}))

// 上下文
const currentContext = computed(() => props.pageContext || getDefaultContext())

// AI发现
const findings = ref([])

// 快捷操作
const quickActions = ref([
  { id: 'congestion', label: '拥堵分析', emoji: '📊', action: '分析当前拥堵情况' },
  { id: 'optimize', label: '优化建议', emoji: '💡', action: '获取优化建议' },
  { id: 'prediction', label: '流量预测', emoji: '📈', action: '预测未来流量' },
  { id: 'incident', label: '事故分析', emoji: '🚨', action: '分析最近事故' }
])

// 获取默认上下文
function getDefaultContext() {
  return {
    pageName: '通用助手',
    tags: ['交通监控', '实时分析']
  }
}

// 面板控制
function expandPanel() {
  isExpanded.value = true
  emit('panel-toggle', true)
}

function minimize() {
  isExpanded.value = false
  hasNotification.value = true
  emit('panel-toggle', false)
}

function closePanel() {
  isExpanded.value = false
  emit('panel-toggle', false)
}

// 发送消息
async function sendMessage() {
  if (!inputText.value.trim() || loading.value) return

  const userMessage = inputText.value.trim()
  inputText.value = ''

  messages.value.push({
    role: 'user',
    content: userMessage
  })

  scrollToBottom()
  loading.value = true

  try {
    // 构建带上下文的查询
    const query = buildContextualQuery(userMessage)
    const response = await agentQuery(query, sessionId.value, false, 5)

    messages.value.push({
      role: 'assistant',
      content: response.answer || '抱歉，暂时无法回答这个问题。'
    })

    // 更新发现
    if (response.data_summary?.key_findings) {
      updateFindings(response.data_summary.key_findings)
    }

  } catch (error) {
    console.error('AI查询失败:', error)
    messages.value.push({
      role: 'assistant',
      content: `出错了: ${error.message || '未知错误'}`
    })
  } finally {
    loading.value = false
    scrollToBottom()
  }
}

// 构建上下文感知查询
function buildContextualQuery(query) {
  const context = currentContext.value
  if (context && context.pageName !== '通用助手') {
    return `[当前页面: ${context.pageName}] ${query}`
  }
  return query
}

// 更新AI发现
function updateFindings(keyFindings) {
  findings.value = keyFindings.map(f => ({
    title: f.title || f.text || '发现',
    description: f.description || '',
    type: f.type || 'info',
    actionable: f.actionable || false,
    data: f.data
  }))
}

// 应用发现
function applyFinding(finding) {
  emit('finding-applied', finding)
}

// 获取发现图标
function getFindingIcon(type) {
  const iconMap = {
    congestion: 'TrendCharts',
    warning: 'Warning',
    suggestion: 'ReadingLamp',
    report: 'Document',
    prediction: 'Timer',
    traffic: 'DataLine'
  }
  return iconMap[type] || 'CircleCheck'
}

// 快捷操作
function executeQuickAction(action) {
  inputText.value = action.action
  sendMessage()
}

// 格式化消息
function formatMessage(content) {
  if (!content) return ''
  return content
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br>')
}

// 滚动到底部
function scrollToBottom() {
  nextTick(() => {
    if (messageListRef.value) {
      messageListRef.value.scrollTop = messageListRef.value.scrollHeight
    }
  })
}

// 初始化
onMounted(async () => {
  // 初始化会话
  try {
    const res = await initAgentSession()
    sessionId.value = res.session_id
  } catch (error) {
    console.error('会话初始化失败:', error)
    connectionStatus.value = 'disconnected'
  }
})

// 暴露方法
defineExpose({
  expand: expandPanel,
  minimize,
  addFinding: (finding) => findings.value.unshift(finding),
  setContext: (context) => {
    // 外部设置上下文
  }
})
</script>

<style scoped>
.ai-floating-assistant {
  position: fixed;
  z-index: 9999;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

/* 悬浮按钮 */
.floating-action-button {
  position: fixed;
  bottom: 100px;
  right: 20px;
  width: 56px;
  height: 56px;
  background: #409eff;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.3);
  transition: all 0.3s ease;
}

.floating-action-button:hover {
  transform: scale(1.1);
  box-shadow: 0 6px 16px rgba(64, 158, 255, 0.4);
}

.fab-pulse {
  position: absolute;
  width: 100%;
  height: 100%;
  border-radius: 50%;
  background: #409eff;
  animation: fab-pulse 2s infinite;
  z-index: -1;
}

@keyframes fab-pulse {
  0% {
    transform: scale(1);
    opacity: 0.5;
  }
  100% {
    transform: scale(1.5);
    opacity: 0;
  }
}

.has-notification::after {
  content: '';
  position: absolute;
  top: 0;
  right: 0;
  width: 12px;
  height: 12px;
  background: #f56c6c;
  border-radius: 50%;
  border: 2px solid white;
}

/* 面板 */
.assistant-panel {
  position: fixed;
  width: 380px;
  height: 520px;
  background: white;
  border-radius: 16px;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.15);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* 面板头部 */
.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  background: #ffffff;
  border-bottom: 1px solid #ebeef5;
  color: #303133;
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 600;
}

.status-tag {
  font-size: 11px;
}

.panel-actions {
  display: flex;
  gap: 4px;
}

.panel-actions .el-button {
  color: #606266;
}

/* 页面上下文 */
.page-context {
  padding: 12px 16px;
  background: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
}

.context-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #606266;
  margin-bottom: 8px;
}

.context-tags {
  display: flex;
  gap: 6px;
}

/* AI发现 */
.ai-findings {
  padding: 12px 16px;
  background: #fafbfd;
  border-bottom: 1px solid #ebeef5;
}

.findings-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 10px;
}

.findings-header .el-icon {
  color: #e6a23c;
}

.finding-count {
  background: #e6a23c;
  color: white;
  padding: 0 6px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: normal;
}

.findings-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.finding-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  background: white;
  border-radius: 10px;
  border: 1px solid #ebeef5;
  cursor: pointer;
  transition: all 0.2s;
}

.finding-item:hover {
  border-color: #409eff;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.15);
}

.finding-icon {
  width: 32px;
  height: 32px;
  background: #ecf5ff;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #409eff;
  flex-shrink: 0;
}

.finding-content {
  flex: 1;
  min-width: 0;
}

.finding-title {
  font-size: 13px;
  font-weight: 500;
  color: #303133;
  margin-bottom: 2px;
}

.finding-desc {
  font-size: 11px;
  color: #909399;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 消息列表 */
.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 12px 16px;
  background: #f5f7fa;
}

.message-item {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
  animation: slideIn 0.2s ease;
}

@keyframes slideIn {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.message-item.user {
  flex-direction: row-reverse;
}

.message-avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.message-item.assistant .message-avatar {
  background: #ecf5ff;
  color: #409eff;
}

.message-item.user .message-avatar {
  background: #409eff;
  color: white;
}

.thinking-icon {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.message-content {
  max-width: 80%;
}

.message-text {
  padding: 10px 14px;
  border-radius: 14px;
  font-size: 13px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
}

.message-item.assistant .message-text {
  background: white;
  border-bottom-left-radius: 4px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}

.message-item.user .message-text {
  background: #409eff;
  color: white;
  border-bottom-right-radius: 4px;
}

.thinking-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: white;
  border-radius: 14px;
  border-bottom-left-radius: 4px;
  font-size: 13px;
  color: #909399;
}

.thinking-dots {
  display: flex;
  gap: 3px;
}

.thinking-dots span {
  width: 4px;
  height: 4px;
  background: #667eea;
  border-radius: 50%;
  animation: bounce 1.4s infinite ease-in-out both;
}

.thinking-dots span:nth-child(1) { animation-delay: -0.32s; }
.thinking-dots span:nth-child(2) { animation-delay: -0.16s; }

@keyframes bounce {
  0%, 80%, 100% { transform: scale(0); }
  40% { transform: scale(1); }
}

/* 快捷操作 */
.quick-actions {
  padding: 10px 16px;
  background: white;
  border-top: 1px solid #ebeef5;
}

.quick-actions-label {
  font-size: 11px;
  color: #909399;
  margin-bottom: 8px;
}

.quick-actions-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}

.quick-action-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 8px 4px;
  background: #f5f7fa;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
}

.quick-action-item:hover {
  background: #409eff;
  color: white;
}

.quick-action-item:hover .action-emoji,
.quick-action-item:hover .action-label {
  color: white;
}

.action-emoji {
  font-size: 18px;
}

.action-label {
  font-size: 11px;
  color: #606266;
}

/* 输入区域 */
.input-area {
  display: flex;
  gap: 8px;
  padding: 12px 16px;
  background: white;
  border-top: 1px solid #ebeef5;
}

.input-area .el-input {
  flex: 1;
}

/* 过渡动画 */
.fab-transition-enter-active,
.fab-transition-leave-active {
  transition: all 0.3s ease;
}

.fab-transition-enter-from,
.fab-transition-leave-to {
  opacity: 0;
  transform: scale(0.5);
}

.panel-transition-enter-active,
.panel-transition-leave-active {
  transition: all 0.3s ease;
}

.panel-transition-enter-from,
.panel-transition-leave-to {
  opacity: 0;
  transform: translateY(20px) scale(0.95);
}
</style>
