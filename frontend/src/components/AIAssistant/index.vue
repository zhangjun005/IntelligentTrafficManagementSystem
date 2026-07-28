<template>
  <div class="ai-assistant-container">
    <!-- 悬浮按钮 -->
    <transition name="fab-fade">
      <div
        v-if="!isPanelOpen"
        class="ai-float-button"
        :class="{ 'has-unread': unreadCount > 0 }"
        @click="openPanel"
        title="AI 智能助手"
      >
        <el-icon :size="26"><MagicStick /></el-icon>
        <span class="pulse-ring"></span>
        <span v-if="unreadCount > 0" class="unread-badge">{{ unreadCount > 9 ? '9+' : unreadCount }}</span>
      </div>
    </transition>

    <!-- AI 助手面板 -->
    <transition name="panel-slide">
      <div v-if="isPanelOpen" class="ai-panel">
        <!-- 面板头部 -->
        <div class="panel-header">
          <div class="header-left">
            <el-button text class="action-btn" @click="goToAgent">
              <el-icon><FullScreen /></el-icon>
              完整模式
            </el-button>
          </div>
          <div class="header-title">
            <el-icon><MagicStick /></el-icon>
            <span>AI 交通助手</span>
            <span class="status-dot" :class="connectionStatus"></span>
          </div>
          <div class="header-right">
            <el-button
              text
              @click="toggleAutoSpeak"
              :title="autoSpeak ? '关闭语音播报' : '开启语音播报'"
            >
              <el-icon><Bell v-if="autoSpeak" /><MuteNotification v-else /></el-icon>
            </el-button>
            <el-button text @click="minimize">
              <el-icon><Minus /></el-icon>
            </el-button>
            <el-button text @click="closePanel">
              <el-icon><Close /></el-icon>
            </el-button>
          </div>
        </div>

        <!-- 页面上下文指示 -->
        <div class="page-context-bar" v-if="currentPage">
          <el-icon><Location /></el-icon>
          <span>{{ currentPage }}</span>
          <span v-if="boardDeviceId" class="board-device-hint">
            <el-tag size="small" :type="boardDeviceStatus === 'online' ? 'success' : 'info'" style="height: 18px; line-height: 16px">
              {{ boardDeviceId }}
            </el-tag>
          </span>
        </div>

        <!-- AI 发现区域 -->
        <div class="ai-findings-section" v-if="findings.length > 0">
          <div class="section-header">
            <div class="section-title">
              <el-icon><ReadingLamp /></el-icon>
              <span>AI 发现</span>
              <span class="count-badge">{{ findings.length }}</span>
            </div>
            <el-button text size="small" @click="clearFindings">
              <el-icon><Delete /></el-icon>
            </el-button>
          </div>
          <div class="findings-scroll">
            <div
              v-for="(finding, idx) in findings.slice(0, 3)"
              :key="idx"
              class="finding-card"
              @click="applyFinding(finding)"
            >
              <div class="finding-type">
                <el-icon><component :is="getFindingIcon(finding.type)" /></el-icon>
              </div>
              <div class="finding-info">
                <div class="finding-title">{{ finding.title || '发现' }}</div>
                <div class="finding-desc">{{ truncate(finding.description || finding.text, 40) }}</div>
              </div>
            </div>
          </div>
        </div>

        <!-- 聊天内容 -->
        <div class="panel-body" ref="chatBody">
          <!-- 欢迎消息 -->
          <div class="welcome-section" v-if="messages.length === 0">
            <div class="ai-avatar">
              <el-icon :size="36"><MagicStick /></el-icon>
            </div>
            <div class="welcome-content">
              <h3>您好！我是 AI 交通助手</h3>
              <p class="welcome-desc">基于智能推理分析，可以帮您：</p>
              <div class="capability-grid">
                <div class="capability-item" @click="quickQuery('当前哪个路口最拥堵？')">
                  <span class="cap-icon">🚗</span>
                  <span>查询路况</span>
                </div>
                <div class="capability-item" @click="quickQuery('分析一下最近的交通事故')">
                  <span class="cap-icon">🚨</span>
                  <span>事故分析</span>
                </div>
                <div class="capability-item" @click="quickQuery('给出信号配时优化建议')">
                  <span class="cap-icon">🚦</span>
                  <span>信号优化</span>
                </div>
                <div class="capability-item" @click="quickQuery('预测未来2小时的交通流量')">
                  <span class="cap-icon">📈</span>
                  <span>流量预测</span>
                </div>
              </div>
            </div>
          </div>

          <!-- 消息列表 -->
          <div
            v-for="(msg, index) in messages"
            :key="index"
            :class="['message-item', msg.role]"
          >
            <div class="message-avatar">
              <el-icon v-if="msg.role === 'assistant'" :size="18"><MagicStick /></el-icon>
              <el-icon v-else :size="18"><User /></el-icon>
            </div>
            <div class="message-content">
              <img v-if="msg.imageUrl" :src="msg.imageUrl" class="message-image" alt="交通现场图片" />
              <div class="message-text" v-html="formatMessage(msg.content)"></div>
              
              <!-- 数据摘要 -->
              <div v-if="msg.dataSummary && msg.dataSummary.metrics" class="message-metrics">
                <div class="metrics-mini-grid">
                  <div
                    v-for="(metric, mIdx) in msg.dataSummary.metrics.slice(0, 3)"
                    :key="mIdx"
                    class="metric-mini"
                  >
                    <span class="metric-val">{{ formatValue(metric.value) }}</span>
                    <span class="metric-lbl">{{ metric.label }}</span>
                  </div>
                </div>
              </div>

              <div v-if="msg.sources && msg.sources.length" class="message-sources">
                <el-icon><Link /></el-icon>
                <el-tag
                  v-for="source in msg.sources"
                  :key="source"
                  size="small"
                  type="info"
                  effect="plain"
                >
                  {{ source }}
                </el-tag>
              </div>
            </div>
          </div>

          <!-- 思考中 -->
          <div v-if="loading" class="message-item assistant">
            <div class="message-avatar">
              <el-icon :size="18" class="loading-icon"><Loading /></el-icon>
            </div>
            <div class="message-content">
              <div class="thinking-indicator">
                <div class="thinking-dots">
                  <span></span><span></span><span></span>
                </div>
                <span class="thinking-text">正在分析...</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 快捷操作 -->
        <div class="quick-bar">
          <div
            v-for="action in quickActions"
            :key="action.id"
            class="quick-item"
            @click="executeQuickAction(action)"
          >
            <span class="quick-icon">{{ action.emoji }}</span>
            <span>{{ action.label }}</span>
          </div>
        </div>

        <div v-if="selectedImage" class="image-selection">
          <img :src="selectedImageUrl" alt="待分析图片" />
          <span>{{ selectedImage.name }}</span>
          <el-button text circle title="移除图片" @click="removeSelectedImage">
            <el-icon><Close /></el-icon>
          </el-button>
        </div>

        <!-- 输入区域 -->
        <div class="panel-footer">
          <input
            ref="imageInput"
            class="image-input"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            @change="handleImageSelected"
          />
          <el-button circle :disabled="loading" title="上传交通图片" @click="imageInput?.click()">
            <el-icon><Picture /></el-icon>
          </el-button>
          <el-button
            :type="conversationActive ? 'warning' : 'primary'"
            :loading="conversationStarting"
            :disabled="conversationStarting"
            :class="['voice-button', 'conversation-button', { active: conversationLoaded }]"
            @click="toggleBoardConversation"
            :title="conversationButtonTitle"
          >
            <el-icon><VideoPause v-if="conversationActive" /><Microphone v-else /></el-icon>
            <span>{{ conversationButtonText }}</span>
          </el-button>
          <el-button
            v-if="conversationLoaded"
            circle
            type="danger"
            :disabled="conversationStarting"
            title="彻底关闭板端语音助手"
            @click="shutdownBoardConversation"
          >
            <el-icon><Close /></el-icon>
          </el-button>
          <el-input
            v-model="inputText"
            :placeholder="conversationPlaceholder"
            :disabled="loading"
            @keydown.enter.ctrl="sendMessage"
            @input="handleInput"
          />
          <el-button
            type="primary"
            :loading="loading"
            :disabled="!inputText.trim() && !selectedImage"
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
import { ref, computed, nextTick, onMounted, onUnmounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  MagicStick, ChatDotRound, Close, Document, Service, User,
  Minus, FullScreen, Location, ReadingLamp, Delete, Link,
  Promotion, Loading, Lightning, Warning, TrendCharts,
  Timer, DataLine, Setting, CircleCheck, Bell, Microphone,
  MuteNotification, VideoPause, Picture
} from '@element-plus/icons-vue'
import { agentQuery, initAgentSession } from '@/api/agent'
import { aiSpeech, aiVision } from '@/api/ai'
import { createDeviceCommand, getDeviceList } from '@/api/device'
import { ElMessage } from 'element-plus'

const router = useRouter()
const route = useRoute()

// 状态
const isPanelOpen = ref(false)
const inputText = ref('')
const messages = ref([])
const loading = ref(false)
const chatBody = ref(null)
const findings = ref([])
const unreadCount = ref(0)
const sessionId = ref(null)
const connectionStatus = ref('connected')
const voiceStateKey = 'bm1684_board_voice_state'
const savedConversationState = localStorage.getItem(voiceStateKey)
const conversationState = ref(savedConversationState || 'running')
const conversationStarting = ref(false)
const autoSpeak = ref(localStorage.getItem('ai_auto_speak') !== 'false')
const imageInput = ref(null)
const selectedImage = ref(null)
const selectedImageUrl = ref('')
const boardDeviceId = ref(null)
const boardDeviceStatus = ref(null)

let activeAudio = null
let activeAudioUrl = ''
let activeSpeechFinish = null
const conversationActive = computed(() => conversationState.value === 'running')
const conversationPaused = computed(() => conversationState.value === 'paused')
const conversationLoaded = computed(() => conversationState.value !== 'stopped')
const conversationButtonText = computed(() => {
  if (conversationActive.value) return '暂停对话'
  return conversationPaused.value ? '继续对话' : '开始对话'
})
const conversationButtonTitle = computed(() => {
  if (conversationActive.value) return '暂停语音监听并保留模型'
  return conversationPaused.value ? '继续板端语音对话' : '启动板端语音对话'
})

const conversationPlaceholder = computed(() => {
  if (conversationActive.value) return '板端语音助手运行中...'
  if (conversationPaused.value) return '语音模型已保留，点击继续对话'
  return '输入交通问题... (Ctrl+Enter 发送)'
})

// 当前页面
const currentPage = computed(() => {
  const routeMap = {
    '/dashboard': '仪表盘',
    '/admin/traffic': '车流监控',
    '/admin/traffic/signal': '信号控制',
    '/admin/live/demo': '现场演示',
    '/admin/traffic/agent': 'AI对话'
  }
  return routeMap[route.path] || null
})

// 快捷操作
const quickActions = [
  { id: 'congestion', label: '拥堵', emoji: '📊', query: '分析当前拥堵情况' },
  { id: 'optimize', label: '优化', emoji: '💡', query: '获取优化建议' },
  { id: 'predict', label: '预测', emoji: '📈', query: '预测未来流量' },
  { id: 'incident', label: '事故', emoji: '🚨', query: '查看最近事故' }
]

// 初始化
onMounted(async () => {
  try {
    const res = await initAgentSession()
    sessionId.value = res.session_id
  } catch (error) {
    console.error('会话初始化失败:', error)
    connectionStatus.value = 'error'
  }

  // 自动加载第一个在线设备
  loadBoardDevice()

  // 监听路由变化，更新上下文
  watch(route, () => {
    // 可以在这里触发上下文相关的分析
  })
})

// 面板控制
function openPanel() {
  isPanelOpen.value = true
  unreadCount.value = 0
}

function minimize() {
  isPanelOpen.value = false
}

function closePanel() {
  pauseBoardConversation(false)
  stopSpeaking()
  isPanelOpen.value = false
}

function goToAgent() {
  closePanel()
  router.push('/admin/traffic/agent')
}

function removeSelectedImage() {
  if (selectedImageUrl.value) URL.revokeObjectURL(selectedImageUrl.value)
  selectedImage.value = null
  selectedImageUrl.value = ''
  if (imageInput.value) imageInput.value.value = ''
}

function handleImageSelected(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    ElMessage.error('仅支持JPEG、PNG和WebP图片')
    event.target.value = ''
    return
  }
  if (file.size > 8 * 1024 * 1024) {
    ElMessage.error('图片不能超过8MB')
    event.target.value = ''
    return
  }
  if (selectedImageUrl.value) URL.revokeObjectURL(selectedImageUrl.value)
  selectedImage.value = file
  selectedImageUrl.value = URL.createObjectURL(file)
}

// 发送消息
async function sendMessage(voiceText = '') {
  const candidate = typeof voiceText === 'string' && voiceText.trim() ? voiceText : inputText.value
  const imageFile = selectedImage.value
  if ((!candidate.trim() && !imageFile) || loading.value) return

  const userMessage = candidate.trim() || '请分析这张交通现场图片'
  const messageImageUrl = imageFile ? selectedImageUrl.value : ''
  inputText.value = ''
  selectedImage.value = null
  selectedImageUrl.value = ''
  if (imageInput.value) imageInput.value.value = ''

  messages.value.push({
    role: 'user',
    content: userMessage,
    imageUrl: messageImageUrl
  })

  scrollToBottom()
  loading.value = true

  try {
    // 构建上下文感知查询
    let query = userMessage
    if (currentPage.value) {
      query = `[${currentPage.value}] ${userMessage}`
    }

    const response = imageFile
      ? await aiVision(imageFile, query)
      : await agentQuery(query, sessionId.value, false, 5)

    messages.value.push({
      role: 'assistant',
      content: response.answer,
      sources: response.sources || [],
      dataSummary: response.data_summary
    })

    // 更新发现
    if (response.data_summary?.key_findings) {
      updateFindings(response.data_summary.key_findings)
    }

    speakAnswer(response.answer)

  } catch (error) {
    console.error('AI查询失败:', error)
    messages.value.push({
      role: 'assistant',
      content: `出错了: ${error.message || '请稍后重试'}`
    })
    ElMessage.error('查询失败，请稍后重试')
  } finally {
    loading.value = false
    scrollToBottom()
  }
}

// 快捷查询
function quickQuery(query) {
  if (isPanelOpen.value) {
    inputText.value = query
    sendMessage()
  } else {
    inputText.value = query
    openPanel()
    // 等待面板打开后再发送
    setTimeout(() => sendMessage(), 100)
  }
}

function executeQuickAction(action) {
  quickQuery(action.query)
}

function handleInput() {
  // 输入处理
}

function clearActiveAudio() {
  if (activeAudio) {
    activeAudio.pause()
    activeAudio.onended = null
    activeAudio.onerror = null
    activeAudio = null
  }
  if (activeAudioUrl) {
    URL.revokeObjectURL(activeAudioUrl)
    activeAudioUrl = ''
  }
}

function stopSpeaking() {
  const finish = activeSpeechFinish
  if (finish) finish('cancelled')
  clearActiveAudio()
  window.speechSynthesis?.cancel()
}

function browserSpeak(text) {
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
    return Promise.resolve('error')
  }
  const utterance = new SpeechSynthesisUtterance(text)
  const voices = window.speechSynthesis.getVoices()
  utterance.voice = voices.find(voice => /Xiaoxiao|Yunxi|Ting-Ting|Meijia/i.test(voice.name))
    || voices.find(voice => voice.lang?.toLowerCase().startsWith('zh'))
    || null
  utterance.lang = 'zh-CN'
  utterance.rate = 1
  utterance.pitch = 1
  return new Promise(resolve => {
    let settled = false
    const finish = status => {
      if (settled) return
      settled = true
      if (activeSpeechFinish === finish) activeSpeechFinish = null
      resolve(status)
    }
    activeSpeechFinish = finish
    utterance.onend = () => finish('ended')
    utterance.onerror = () => finish('error')
    try {
      window.speechSynthesis.speak(utterance)
    } catch {
      finish('error')
    }
  })
}

async function speakAnswer(text) {
  if (!autoSpeak.value || !text) return
  stopSpeaking()
  const plainText = text.replace(/[`*_#>|]/g, '').replace(/\s+/g, ' ').trim()
  try {
    const audioBlob = await aiSpeech(plainText)
    if (!(audioBlob instanceof Blob) || audioBlob.size === 0) throw new Error('empty audio')
    activeAudioUrl = URL.createObjectURL(audioBlob)
    activeAudio = new Audio(activeAudioUrl)
    const status = await new Promise(resolve => {
      let settled = false
      const finish = result => {
        if (settled) return
        settled = true
        if (activeSpeechFinish === finish) activeSpeechFinish = null
        resolve(result)
      }
      activeSpeechFinish = finish
      activeAudio.onended = () => finish('ended')
      activeAudio.onerror = () => finish('error')
      activeAudio.play().catch(() => finish('error'))
    })
    clearActiveAudio()
    if (status === 'error') {
      await browserSpeak(plainText)
    }
  } catch {
    clearActiveAudio()
    await browserSpeak(plainText)
  }
}

function toggleAutoSpeak() {
  autoSpeak.value = !autoSpeak.value
  localStorage.setItem('ai_auto_speak', String(autoSpeak.value))
  if (!autoSpeak.value) stopSpeaking()
}

async function loadBoardDevice() {
  try {
    const res = await getDeviceList({ status: 'online', limit: 5 })
    const devices = res?.devices || res?.items || res || []
    const primary = devices.find(d => d.id === 'BM1684_001')
      || devices.find(d => String(d.id || '').startsWith('BM1684'))
      || devices.find(d => d.is_primary)
      || devices[0]
    if (primary) {
      boardDeviceId.value = primary.id
      boardDeviceStatus.value = primary.status || 'online'
    }
  } catch (e) {
    console.warn('loadBoardDevice failed:', e)
  }
}

async function setBoardConversation(command, state, message, showMessage = true) {
  if (!boardDeviceId.value) {
    ElMessage.warning('未找到可用设备，请刷新页面重试')
    return
  }
  if (conversationStarting.value) return
  conversationStarting.value = true
  try {
    await createDeviceCommand(boardDeviceId.value, command, { source: 'frontend' })
    conversationState.value = state
    localStorage.setItem(voiceStateKey, state)
    if (showMessage) ElMessage.success(message)
  } catch (error) {
    console.error('板端语音命令发送失败:', error)
    ElMessage.error('板端语音命令发送失败')
  } finally {
    conversationStarting.value = false
  }
}

function pauseBoardConversation(showMessage = true) {
  if (!conversationActive.value) return
  return setBoardConversation(
    'pause_voice_dialogue',
    'paused',
    '语音对话已暂停，模型继续保留',
    showMessage
  )
}

function toggleBoardConversation() {
  if (conversationActive.value) return pauseBoardConversation()
  if (conversationPaused.value) {
    return setBoardConversation(
      'resume_voice_dialogue',
      'running',
      '语音对话已继续，无需重新加载模型'
    )
  }
  return setBoardConversation(
    'start_voice_dialogue',
    'running',
    '板端语音助手启动中，模型加载完成后请说“你好”'
  )
}

function shutdownBoardConversation() {
  return setBoardConversation(
    'stop_voice_dialogue',
    'stopped',
    '板端语音助手已关闭'
  )
}

// 更新发现
function updateFindings(keyFindings) {
  const newFindings = keyFindings.map(f => ({
    title: f.title || f.text?.substring(0, 30) || '发现',
    description: f.description || '',
    type: f.type || 'info',
    data: f.data
  }))
  
  // 去重
  const existing = findings.value.map(f => f.title)
  const unique = newFindings.filter(f => !existing.includes(f.title))
  
  findings.value = [...unique, ...findings.value].slice(0, 5)
  
  // 如果面板关闭，增加未读数
  if (!isPanelOpen.value && unique.length > 0) {
    unreadCount.value += unique.length
  }
}

function clearFindings() {
  findings.value = []
}

function applyFinding(finding) {
  if (finding.title) {
    quickQuery(finding.description || finding.title)
  }
}

// 工具函数
function getFindingIcon(type) {
  const icons = {
    congestion: 'TrendCharts',
    warning: 'Warning',
    suggestion: 'ReadingLamp',
    prediction: 'Timer',
    incident: 'Warning',
    traffic: 'DataLine',
    signal: 'Setting'
  }
  return icons[type] || 'CircleCheck'
}

function formatMessage(content) {
  if (!content) return ''
  return content
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
}

function formatValue(value) {
  if (typeof value === 'number') {
    return value.toLocaleString('zh-CN')
  }
  return value
}

function truncate(str, len) {
  if (!str) return ''
  return str.length > len ? str.substring(0, len) + '...' : str
}

function scrollToBottom() {
  nextTick(() => {
    if (chatBody.value) {
      chatBody.value.scrollTop = chatBody.value.scrollHeight
    }
  })
}

onUnmounted(() => {
  stopSpeaking()
  if (selectedImageUrl.value) URL.revokeObjectURL(selectedImageUrl.value)
  messages.value.forEach(message => {
    if (message.imageUrl) URL.revokeObjectURL(message.imageUrl)
  })
})
</script>

<style scoped>
.ai-assistant-container {
  position: fixed;
  z-index: 9999;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

/* ========== 悬浮按钮 ========== */
.ai-float-button {
  position: fixed;
  right: 30px;
  bottom: 100px;
  width: 56px;
  height: 56px;
  background: #409eff;
  border-radius: 16px;
  color: white;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.3);
  transition: all 0.3s ease;
}

.ai-float-button:hover {
  transform: scale(1.08);
  box-shadow: 0 6px 16px rgba(64, 158, 255, 0.4);
}

.pulse-ring {
  position: absolute;
  width: 100%;
  height: 100%;
  border-radius: 16px;
  border: 2px solid #409eff;
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0% { transform: scale(1); opacity: 1; }
  100% { transform: scale(1.4); opacity: 0; }
}

.unread-badge {
  position: absolute;
  top: -4px;
  right: -4px;
  min-width: 18px;
  height: 18px;
  background: #f56c6c;
  color: white;
  font-size: 11px;
  font-weight: 600;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0 4px;
}

/* ========== AI 面板 ========== */
.ai-panel {
  position: fixed;
  right: 30px;
  bottom: 30px;
  width: 400px;
  height: 580px;
  background: white;
  border-radius: 20px;
  box-shadow: 0 12px 48px rgba(0, 0, 0, 0.18);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* ========== 面板头部 ========== */
.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  background: #ffffff;
  border-bottom: 1px solid #ebeef5;
  color: #303133;
}

.header-left {
  flex: 1;
}

.action-btn {
  color: #606266 !important;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 4px;
}

.action-btn:hover {
  color: #409eff !important;
}

.header-title {
  flex: 2;
  text-align: center;
  font-weight: 600;
  font-size: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #67c23a;
}

.status-dot.error { background: #f56c6c; }
.status-dot.warning { background: #e6a23c; }

.header-right {
  flex: 1;
  display: flex;
  justify-content: flex-end;
  gap: 2px;
}

.header-right .el-button {
  color: rgba(255, 255, 255, 0.8);
  padding: 4px;
  font-size: 16px;
}

.header-right .el-button:hover {
  color: #fff;
  background: rgba(255,255,255,0.15);
}

/* ========== 页面上下文 ========== */
.page-context-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: #f5f7fa;
  font-size: 12px;
  color: #606266;
  border-bottom: 1px solid #ebeef5;
}

.page-context-bar .el-icon {
  color: #409eff;
}

/* ========== AI 发现 ========== */
.ai-findings-section {
  background: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
  max-height: 140px;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 16px 4px;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}

.section-title .el-icon {
  color: #e6a23c;
}

.count-badge {
  background: #e6a23c;
  color: white;
  padding: 0 6px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: normal;
}

.findings-scroll {
  display: flex;
  gap: 10px;
  padding: 0 16px 10px;
  overflow-x: auto;
}

.findings-scroll::-webkit-scrollbar {
  height: 4px;
}

.findings-scroll::-webkit-scrollbar-thumb {
  background: #ddd;
  border-radius: 2px;
}

.finding-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  background: white;
  border-radius: 10px;
  border: 1px solid #f0e6d2;
  cursor: pointer;
  transition: all 0.2s;
  flex-shrink: 0;
  min-width: 160px;
}

.finding-card:hover {
  border-color: #667eea;
  box-shadow: 0 2px 8px rgba(102, 126, 234, 0.15);
  transform: translateY(-1px);
}

.finding-type {
  width: 32px;
  height: 32px;
  background: #ecf5ff;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #409eff;
}

.finding-info {
  flex: 1;
  min-width: 0;
}

.finding-title {
  font-size: 12px;
  font-weight: 600;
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

/* ========== 面板内容 ========== */
.panel-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  background: #f5f7fa;
}

/* 欢迎区域 */
.welcome-section {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 20px 0;
}

.ai-avatar {
  width: 64px;
  height: 64px;
  background: #ecf5ff;
  border-radius: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #409eff;
  margin-bottom: 16px;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.2);
}

.welcome-content h3 {
  margin: 0 0 8px;
  font-size: 18px;
  color: #303133;
}

.welcome-desc {
  font-size: 13px;
  color: #909399;
  margin: 0 0 16px;
}

.capability-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  width: 100%;
  max-width: 280px;
}

.capability-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px;
  background: white;
  border-radius: 10px;
  cursor: pointer;
  transition: all 0.2s;
  font-size: 13px;
  color: #606266;
  border: 1px solid #ebeef5;
}

.capability-item:hover {
  border-color: #667eea;
  color: #667eea;
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.15);
}

.cap-icon {
  font-size: 18px;
}

/* 消息 */
.message-item {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
  animation: slideUp 0.2s ease;
}

@keyframes slideUp {
  from { opacity: 0; transform: translateY(10px); }
  to { opacity: 1; transform: translateY(0); }
}

.message-item.user {
  flex-direction: row-reverse;
}

.message-avatar {
  width: 32px;
  height: 32px;
  border-radius: 10px;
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

.loading-icon {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.message-content {
  max-width: 78%;
}

.message-image {
  display: block;
  width: 220px;
  max-width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  border-radius: 6px;
  margin-bottom: 6px;
}

.message-text {
  padding: 12px 14px;
  border-radius: 14px;
  font-size: 13px;
  line-height: 1.6;
  word-break: break-word;
}

.message-item.assistant .message-text {
  background: white;
  border-bottom-left-radius: 4px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.08);
}

.message-item.user .message-text {
  background: linear-gradient(135deg, #409eff 0%, #66b1ff 100%);
  color: white;
  border-bottom-right-radius: 4px;
}

/* 数据指标 */
.message-metrics {
  margin-top: 8px;
  padding: 8px 12px;
  background: white;
  border-radius: 8px;
  border: 1px solid #ebeef5;
}

.metrics-mini-grid {
  display: flex;
  gap: 12px;
}

.metric-mini {
  display: flex;
  flex-direction: column;
  text-align: center;
}

.metric-val {
  font-size: 14px;
  font-weight: 700;
  color: #303133;
}

.metric-lbl {
  font-size: 10px;
  color: #909399;
}

/* 数据来源 */
.message-sources {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
  margin-top: 6px;
  font-size: 11px;
}

.message-sources .el-icon {
  color: #909399;
}

/* 思考指示器 */
.thinking-indicator {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  background: white;
  border-radius: 14px;
  border-bottom-left-radius: 4px;
}

.thinking-dots {
  display: flex;
  gap: 4px;
}

.thinking-dots span {
  width: 6px;
  height: 6px;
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

.thinking-text {
  font-size: 13px;
  color: #909399;
}

/* ========== 快捷操作栏 ========== */
.quick-bar {
  display: flex;
  gap: 8px;
  padding: 10px 16px;
  background: white;
  border-top: 1px solid #ebeef5;
  overflow-x: auto;
}

.quick-bar::-webkit-scrollbar {
  height: 0;
}

.quick-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  background: #f5f7fa;
  border-radius: 20px;
  cursor: pointer;
  transition: all 0.2s;
  font-size: 12px;
  color: #606266;
  white-space: nowrap;
  flex-shrink: 0;
}

.quick-item:hover {
  background: #409eff;
  color: white;
}

.quick-icon {
  font-size: 14px;
}

/* ========== 输入区域 ========== */
.image-selection {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr) 36px;
  align-items: center;
  gap: 10px;
  min-height: 56px;
  padding: 6px 16px;
  background: #f5f7fa;
  border-top: 1px solid #ebeef5;
  color: #606266;
  font-size: 12px;
}

.image-selection img {
  width: 48px;
  height: 40px;
  object-fit: cover;
  border-radius: 4px;
}

.image-selection span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-input {
  display: none;
}

.panel-footer {
  display: flex;
  gap: 10px;
  padding: 12px 16px;
  background: white;
  border-top: 1px solid #ebeef5;
}

.panel-footer .el-input {
  flex: 1;
}

.panel-footer .el-button {
  width: 36px;
  height: 36px;
  flex: 0 0 36px;
}

.panel-footer .conversation-button {
  width: auto;
  flex: 0 0 auto;
  padding: 0 10px;
}

.conversation-button.active:not(.listening) {
  box-shadow: 0 0 0 3px rgba(245, 108, 108, 0.12);
}

.voice-button.listening {
  animation: voice-pulse 1.2s ease-in-out infinite;
}

@keyframes voice-pulse {
  50% { box-shadow: 0 0 0 5px rgba(245, 108, 108, 0.18); }
}

/* ========== 动画 ========== */
.fab-fade-enter-active,
.fab-fade-leave-active {
  transition: all 0.3s ease;
}

.fab-fade-enter-from,
.fab-fade-leave-to {
  opacity: 0;
  transform: scale(0.5);
}

.panel-slide-enter-active {
  transition: all 0.3s ease-out;
}

.panel-slide-leave-active {
  transition: all 0.2s ease-in;
}

.panel-slide-enter-from {
  opacity: 0;
  transform: translateY(20px) scale(0.95);
}

.panel-slide-leave-to {
  opacity: 0;
  transform: translateY(10px) scale(0.95);
}

@media (max-width: 520px) {
  .ai-float-button {
    right: 16px;
    bottom: 76px;
  }

  .ai-panel {
    right: 8px;
    bottom: 8px;
    width: calc(100vw - 16px);
    height: min(680px, calc(100dvh - 16px));
  }

  .panel-header {
    padding: 10px 8px;
  }

  .header-title {
    font-size: 14px;
  }
}
</style>
