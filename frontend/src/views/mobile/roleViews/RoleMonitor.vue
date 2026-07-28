<template>
  <div class="mobile-agent">
    <!-- 聊天内容区 -->
    <div class="chat-body" ref="chatBodyRef">
      <!-- 欢迎消息 -->
      <div class="welcome-card" v-if="messages.length === 0">
        <div class="welcome-avatar">
          <el-icon :size="40"><MagicStick /></el-icon>
        </div>
        <h3>您好！我是 AI 交通助手</h3>
        <p>基于智能推理分析，可以帮您：</p>
        <div class="quick-prompts">
          <div
            v-for="prompt in quickPrompts"
            :key="prompt.text"
            class="prompt-chip"
            @click="sendQuickPrompt(prompt.text)"
          >
            <span class="prompt-emoji">{{ prompt.emoji }}</span>
            <span>{{ prompt.text }}</span>
          </div>
        </div>
      </div>

      <!-- 消息列表 -->
      <div
        v-for="(msg, index) in messages"
        :key="index"
        :class="['message-item', msg.role]"
      >
        <div class="msg-avatar">
          <el-icon v-if="msg.role === 'assistant'" :size="16"><MagicStick /></el-icon>
          <el-icon v-else :size="16"><User /></el-icon>
        </div>
        <div class="msg-content">
          <!-- 用户发送的图片 -->
          <img v-if="msg.imageUrl" :src="msg.imageUrl" class="msg-image" alt="图片" />
          <!-- 文本消息 -->
          <div class="msg-text" v-html="formatText(msg.content)"></div>
          <!-- 数据摘要 -->
          <div v-if="msg.dataSummary && msg.dataSummary.metrics" class="msg-metrics">
            <div
              v-for="(m, mi) in msg.dataSummary.metrics.slice(0, 4)"
              :key="mi"
              class="metric-chip"
            >
              <span class="metric-val">{{ formatVal(m.value) }}</span>
              <span class="metric-lbl">{{ m.label }}</span>
            </div>
          </div>
          <!-- 消息时间 -->
          <div class="msg-time">{{ msg.time }}</div>
        </div>
      </div>

      <!-- 思考中 -->
      <div v-if="loading" class="message-item assistant">
        <div class="msg-avatar">
          <el-icon :size="16" class="spin"><Loading /></el-icon>
        </div>
        <div class="msg-content">
          <div class="thinking-dots">
            <span></span><span></span><span></span>
          </div>
        </div>
      </div>

      <!-- 底部留白 -->
      <div style="height: 10px;"></div>
    </div>

    <!-- 快捷操作栏 -->
    <div class="quick-bar" v-if="messages.length > 0">
      <div
        v-for="action in quickActions"
        :key="action.label"
        class="quick-btn"
        @click="sendQuickPrompt(action.query)"
      >
        <span>{{ action.emoji }}</span>
        <span>{{ action.label }}</span>
      </div>
      <div class="quick-btn clear-btn" @click="clearChat">
        <span>🗑️</span>
        <span>清空</span>
      </div>
    </div>

    <!-- 图片预览区 -->
    <div v-if="selectedImageUrl" class="image-preview-bar">
      <img :src="selectedImageUrl" class="preview-thumb" />
      <span class="preview-name">{{ selectedImage?.name }}</span>
      <el-button text circle size="small" @click="removeImage">
        <el-icon><Close /></el-icon>
      </el-button>
    </div>

    <!-- 输入区 -->
    <div class="chat-footer">
      <input
        ref="imageInputRef"
        type="file"
        accept="image/jpeg,image/png,image/webp"
        style="display: none;"
        @change="handleImageSelected"
      />
      <el-input
        v-model="inputText"
        :placeholder="loading ? 'AI 分析中...' : '输入交通问题...'"
        :disabled="loading"
        @keydown.enter="sendMessage"
      />
      <el-button
        type="primary"
        circle
        :loading="loading"
        :disabled="!inputText.trim() && !selectedImage"
        @click="sendMessage"
      >
        <el-icon><Promotion /></el-icon>
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted, onUnmounted } from 'vue'
import {
  MagicStick, User, Loading, Close,
  Picture, Promotion
} from '@element-plus/icons-vue'
import { agentQuery, initAgentSession } from '@/api/agent'
import { ElMessage } from 'element-plus'

// 会话
const sessionId = ref(null)
const connectionStatus = ref('connecting')

// 聊天状态
const messages = ref([])
const inputText = ref('')
const loading = ref(false)
const chatBodyRef = ref(null)
const imageInputRef = ref(null)
const selectedImage = ref(null)
const selectedImageUrl = ref('')

const quickPrompts = [
  { emoji: '🚗', text: '当前哪个路口最拥堵？' },
  { emoji: '🚨', text: '分析最近交通事故' },
  { emoji: '🚦', text: '给出信号配时优化建议' },
  { emoji: '📈', text: '预测未来2小时交通流量' },
]

const quickActions = [
  { emoji: '📊', label: '拥堵', query: '分析当前拥堵情况' },
  { emoji: '💡', label: '优化', query: '获取优化建议' },
  { emoji: '📈', label: '预测', query: '预测未来流量' },
  { emoji: '🚨', label: '事故', query: '查看最近事故' },
]

onMounted(async () => {
  try {
    const res = await initAgentSession()
    sessionId.value = res.session_id
    connectionStatus.value = 'connected'
  } catch (err) {
    console.error('会话初始化失败:', err)
    connectionStatus.value = 'error'
  }
})

function formatText(content) {
  if (!content) return ''
  return content
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\n/g, '<br>')
}

function formatVal(val) {
  if (typeof val === 'number') return val.toLocaleString('zh-CN')
  return val
}

function scrollToBottom() {
  nextTick(() => {
    if (chatBodyRef.value) {
      chatBodyRef.value.scrollTop = chatBodyRef.value.scrollHeight
    }
  })
}

function removeImage() {
  if (selectedImageUrl.value) URL.revokeObjectURL(selectedImageUrl.value)
  selectedImage.value = null
  selectedImageUrl.value = ''
  if (imageInputRef.value) imageInputRef.value.value = ''
}

function handleImageSelected(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    ElMessage.error('仅支持 JPEG、PNG、WebP 图片')
    event.target.value = ''
    return
  }
  if (file.size > 8 * 1024 * 1024) {
    ElMessage.error('图片不能超过 8MB')
    event.target.value = ''
    return
  }
  if (selectedImageUrl.value) URL.revokeObjectURL(selectedImageUrl.value)
  selectedImage.value = file
  selectedImageUrl.value = URL.createObjectURL(file)
  event.target.value = ''
}

function sendQuickPrompt(text) {
  inputText.value = text
  sendMessage()
}

async function sendMessage() {
  const text = inputText.value.trim()
  const imageFile = selectedImage.value
  if ((!text && !imageFile) || loading.value) return

  const userContent = text || '请分析这张交通现场图片'
  const imgUrl = imageFile ? selectedImageUrl.value : ''

  inputText.value = ''
  removeImage()

  messages.value.push({
    role: 'user',
    content: userContent,
    imageUrl: imgUrl,
    time: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  })
  scrollToBottom()
  loading.value = true

  try {
    const res = await agentQuery(userContent, sessionId.value, false, 5)
    messages.value.push({
      role: 'assistant',
      content: res.answer || res.response || String(res),
      dataSummary: res.data_summary || res.dataSummary,
      time: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    })
  } catch (err) {
    console.error('AI 查询失败:', err)
    messages.value.push({
      role: 'assistant',
      content: `出错了: ${err.message || '请稍后重试'}`,
      time: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    })
  } finally {
    loading.value = false
    scrollToBottom()
  }
}

function clearChat() {
  messages.value = []
  inputText.value = ''
  removeImage()
}

onUnmounted(() => {
  removeImage()
})
</script>

<style scoped>
.mobile-agent {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  background: #f5f7fa;
  overflow: hidden;
  position: relative;
}

/* 聊天区 */
.chat-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 14px 16px;
  /* 底部留出：quick-bar（约 44px）+ chat-footer（约 60px）+ navBar（约 56px + 安全区） */
  padding-bottom: calc(60px + 44px + 56px + env(safe-area-inset-bottom, 0px) + 16px);
  -webkit-overflow-scrolling: touch;
  scroll-behavior: smooth;
}

.chat-body::-webkit-scrollbar {
  width: 4px;
}

.chat-body::-webkit-scrollbar-thumb {
  background: #e4e7ed;
  border-radius: 2px;
}

/* 欢迎卡片 */
.welcome-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 30px 16px 24px;
  background: #ffffff;
  border-radius: 16px;
  margin-bottom: 16px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.06);
}

.welcome-avatar {
  width: 64px;
  height: 64px;
  background: linear-gradient(135deg, #667eea, #764ba2);
  border-radius: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
  margin-bottom: 16px;
  box-shadow: 0 4px 16px rgba(102, 126, 234, 0.3);
}

.welcome-card h3 {
  margin: 0 0 6px;
  font-size: 18px;
  color: #303133;
}

.welcome-card p {
  margin: 0 0 16px;
  font-size: 13px;
  color: #909399;
}

.quick-prompts {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  width: 100%;
}

.prompt-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  background: #f5f7fa;
  border-radius: 10px;
  cursor: pointer;
  font-size: 13px;
  color: #606266;
  transition: all 0.2s;
  border: 1px solid transparent;
}

.prompt-chip:hover,
.prompt-chip:active {
  background: #ecf5ff;
  color: #409eff;
  border-color: #409eff;
}

.prompt-emoji {
  font-size: 16px;
  flex-shrink: 0;
}

/* 消息 */
.message-item {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
  align-items: flex-start;
}

.msg-avatar {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.message-item.assistant .msg-avatar {
  background: linear-gradient(135deg, #667eea, #764ba2);
  color: white;
}

.message-item.user .msg-avatar {
  background: #409eff;
  color: white;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.msg-content {
  max-width: 76%;
  min-width: 0;
}

.msg-image {
  display: block;
  max-width: 100%;
  width: 180px;
  aspect-ratio: 16/9;
  object-fit: cover;
  border-radius: 10px;
  margin-bottom: 6px;
  background: #f5f7fa;
}

.msg-text {
  padding: 11px 14px;
  border-radius: 14px;
  font-size: 14px;
  line-height: 1.6;
  word-break: break-word;
  box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}

.message-item.assistant .msg-text {
  background: #ffffff;
  border-bottom-left-radius: 4px;
  color: #303133;
}

.message-item.user .msg-text {
  background: linear-gradient(135deg, #409eff, #66b1ff);
  border-bottom-right-radius: 4px;
  color: white;
}

/* 数据指标 */
.msg-metrics {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.metric-chip {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 6px 10px;
  background: #ffffff;
  border-radius: 8px;
  border: 1px solid #ebeef5;
  min-width: 52px;
}

.metric-val {
  font-size: 14px;
  font-weight: 700;
  color: #409eff;
}

.metric-lbl {
  font-size: 10px;
  color: #909399;
  margin-top: 2px;
}

/* 消息时间 */
.msg-time {
  font-size: 10px;
  color: #c0c4cc;
  margin-top: 4px;
}

/* 思考中动画 */
.thinking-dots {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 12px 14px;
  background: #ffffff;
  border-radius: 14px;
  border-bottom-left-radius: 4px;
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

/* 快捷操作栏 - 固定在输入框上方 */
.quick-bar {
  display: flex;
  gap: 6px;
  padding: 8px 16px;
  background: #ffffff;
  border-top: 1px solid #f0f0f0;
  overflow-x: auto;
  flex-shrink: 0;
  /* 固定在 footer 之上 */
  position: fixed;
  bottom: calc(56px + 60px + env(safe-area-inset-bottom, 0px));
  left: 0;
  right: 0;
  z-index: 10;
}

.quick-bar::-webkit-scrollbar { height: 0; }

.quick-btn {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 7px 12px;
  background: #f5f7fa;
  border-radius: 20px;
  cursor: pointer;
  font-size: 12px;
  color: #606266;
  white-space: nowrap;
  flex-shrink: 0;
  transition: all 0.2s;
}

.quick-btn:hover,
.quick-btn:active {
  background: #667eea;
  color: white;
}

.quick-btn.clear-btn {
  margin-left: auto;
  background: #fef0f0;
  color: #f56c6c;
}

.quick-btn.clear-btn:hover,
.quick-btn.clear-btn:active {
  background: #f56c6c;
  color: white;
}

/* 图片预览 - 固定在 footer 之上 */
.image-preview-bar {
  position: fixed;
  bottom: calc(56px + 60px + env(safe-area-inset-bottom, 0px));
  left: 0;
  right: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: #f5f7fa;
  border-top: 1px solid #ebeef5;
  flex-shrink: 0;
  z-index: 11;
}

.preview-thumb {
  width: 44px;
  height: 36px;
  object-fit: cover;
  border-radius: 4px;
}

.preview-name {
  flex: 1;
  font-size: 12px;
  color: #909399;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 输入区 - 固定在底部 NavBar 上方 */
.chat-footer {
  position: fixed;
  bottom: calc(56px + env(safe-area-inset-bottom, 0px));
  left: 0;
  right: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: #ffffff;
  border-top: 1px solid #f0f0f0;
  flex-shrink: 0;
  z-index: 20;
  padding-bottom: calc(10px + env(safe-area-inset-bottom, 0px));
}

.chat-footer .el-input {
  flex: 1;
  min-width: 0;
}

/* 锁定 Element Plus 输入框自身宽度 */
.chat-footer :deep(.el-input) {
  width: auto;
}

.chat-footer :deep(.el-input__wrapper) {
  border-radius: 22px;
  padding: 4px 12px;
}
</style>
