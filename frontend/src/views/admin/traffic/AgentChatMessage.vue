<template>
  <!-- Agent Chat 单条消息组件
       支持角色：user / assistant / system
  -->
  <div class="chat-message" :class="`role-${message.role}`">
    <!-- 用户消息 -->
    <template v-if="message.role === 'user'">
      <div class="msg-avatar user">
        <el-icon><User /></el-icon>
      </div>
      <div class="msg-body user">
        <div class="msg-content">{{ message.content }}</div>
        <div class="msg-meta">{{ formatTime(message.timestamp) }}</div>
      </div>
    </template>

    <!-- 系统/历史 -->
    <template v-else-if="message.role === 'system'">
      <div class="msg-avatar system">
        <el-icon><Clock /></el-icon>
      </div>
      <div class="msg-body system">
        <div class="msg-content">
          <el-tag size="small" type="info">
            历史会话 {{ triggerLabel(message.triggerType) }} - {{ message.sessionId?.slice(0, 12) }}
          </el-tag>
          <div style="margin-top: 4px">{{ message.content }}</div>
        </div>
      </div>
    </template>

    <!-- Assistant (含流式与步骤) -->
    <template v-else>
      <div class="msg-avatar assistant">
        <el-icon><MagicStick /></el-icon>
      </div>
      <div class="msg-body assistant">
        <!-- 步骤列表 -->
        <div v-if="message.steps?.length" class="steps">
          <el-collapse v-model="activeSteps">
            <el-collapse-item
              v-for="(step, i) in message.steps"
              :key="i"
              :name="String(i)"
              :class="`step-${step.type}`"
            >
              <template #title>
                <span class="step-title">
                  <el-tag :type="stepTagType(step.type)" size="small">{{ stepTypeLabel(step.type) }}</el-tag>
                  <span class="step-num">#{{ step.step }}</span>
                  <span class="step-text">{{ stepContent(step) }}</span>
                </span>
              </template>
              <!-- 子内容 -->
              <div v-if="step.type === 'thinking'" class="step-detail thinking">
                <div v-if="step.history" class="step-history">
                  <el-alert type="info" :closable="false" show-icon>
                    历史上下文: <pre>{{ step.history }}</pre>
                  </el-alert>
                </div>
                <div class="step-thought">{{ step.content }}</div>
              </div>

              <div v-else-if="step.type === 'action'" class="step-detail action">
                <div class="step-tool">
                  <strong>{{ step.tool }}</strong>
                  <span v-if="step.thought" class="step-thought-mini">→ {{ step.thought }}</span>
                </div>
                <pre class="step-args">{{ formatJson(step.args) }}</pre>
              </div>

              <div v-else-if="step.type === 'observation'" class="step-detail observation">
                <component
                  :is="resolveToolComponent(step.tool)"
                  :data="step.raw || step.content"
                />
              </div>
            </el-collapse-item>
          </el-collapse>
        </div>

        <!-- 主体内容 -->
        <div class="main-content">
          <div v-if="message.streamingText && !message.content" class="streaming">
            <span class="cursor-blink"></span>
            {{ message.streamingText }}
          </div>
          <div v-else class="final-content">
            {{ message.content }}
          </div>
        </div>

        <!-- 元信息 -->
        <div v-if="message.status === 'done'" class="msg-meta">
          <span v-if="message.confidence">
            <el-icon><DataAnalysis /></el-icon> 置信度 {{ Math.round(message.confidence * 100) }}%
          </span>
          <span v-if="message.toolsUsed?.length">
            <el-icon><Tools /></el-icon> {{ message.toolsUsed.length }} 个工具
          </span>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { User, MagicStick, Clock, DataAnalysis, Tools } from '@element-plus/icons-vue'
import SignalDecisionCard from '@/components/AgentToolCards/SignalDecisionCard.vue'
import TrafficFlowCard from '@/components/AgentToolCards/TrafficFlowCard.vue'
import DeviceCommandCard from '@/components/AgentToolCards/DeviceCommandCard.vue'
import JsonCard from '@/components/AgentToolCards/JsonCard.vue'

const props = defineProps({
  message: { type: Object, required: true }
})

const activeSteps = ref([])

const toolComponents = {
  signal_decision: SignalDecisionCard,
  get_traffic_status: TrafficFlowCard,
  get_congestion_ranking: TrafficFlowCard,
  compare_intersections: TrafficFlowCard,
  query_command_history: DeviceCommandCard,
  query_command_status: DeviceCommandCard,
  generate_report: TrafficFlowCard,
  generate_persistent_report: TrafficFlowCard,
  predict_next_n_periods: TrafficFlowCard,
  prediction_hybrid: TrafficFlowCard,
  trajectory_prediction: TrafficFlowCard,
}

function resolveToolComponent(toolName) {
  // 模糊匹配
  for (const [key, comp] of Object.entries(toolComponents)) {
    if (toolName && toolName.includes(key)) return comp
  }
  return JsonCard
}

function stepTagType(type) {
  return { thinking: 'info', action: 'primary', observation: 'success' }[type] || 'info'
}

function stepTypeLabel(type) {
  return { thinking: '思考', action: '行动', observation: '观察' }[type] || type
}

function stepContent(step) {
  if (step.type === 'thinking') return step.content?.slice(0, 40) || ''
  if (step.type === 'action') return `${step.tool}(${JSON.stringify(step.args).slice(0, 30)}...)`
  if (step.type === 'observation') return step.tool
  return ''
}

function formatJson(obj) {
  try {
    return JSON.stringify(obj, null, 2)
  } catch {
    return String(obj)
  }
}

function formatTime(t) {
  if (!t) return ''
  return new Date(t).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function triggerLabel(t) {
  return { user: '用户', manual: '手动', big: '大', medium: '中', small: '小', system: '系统' }[t] || t
}
</script>

<style scoped>
.chat-message {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
  max-width: 100%;
}
.msg-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 16px;
}
.msg-avatar.user { background: #2563eb; color: white; }
.msg-avatar.assistant { background: #7c3aed; color: white; }
.msg-avatar.system { background: #475569; color: #e2e8f0; }

.msg-body {
  flex: 1;
  border-radius: 8px;
  padding: 8px 12px;
  min-width: 0;
}
.msg-body.user {
  background: rgba(37, 99, 235, 0.2);
  border-left: 3px solid #2563eb;
}
.msg-body.assistant {
  background: rgba(124, 58, 237, 0.05);
  border-left: 3px solid #7c3aed;
}
.msg-body.system {
  background: rgba(71, 85, 105, 0.3);
  border-left: 3px solid #64748b;
}

.msg-content {
  white-space: pre-wrap;
  font-size: 13px;
  line-height: 1.6;
  word-break: break-word;
}
.msg-meta {
  margin-top: 8px;
  font-size: 11px;
  color: #94a3b8;
  display: flex;
  gap: 12px;
}
.msg-meta span { display: flex; align-items: center; gap: 4px; }

.steps {
  margin-bottom: 8px;
}
.step-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.step-num { color: #94a3b8; }
.step-text {
  color: #cbd5e1;
  font-family: monospace;
  font-size: 11px;
}
.step-detail {
  padding: 8px;
  font-size: 12px;
}
.step-detail.thinking .step-thought {
  background: rgba(0,0,0,0.2);
  padding: 8px;
  border-radius: 4px;
}
.step-detail.action .step-tool {
  display: flex; gap: 6px; align-items: center;
  margin-bottom: 4px;
}
.step-detail.action .step-tool strong { color: #67e8f9; }
.step-detail.action .step-thought-mini { color: #94a3b8; }
.step-args {
  font-family: monospace;
  font-size: 11px;
  background: rgba(0,0,0,0.2);
  padding: 6px;
  border-radius: 4px;
  margin: 0;
  overflow-x: auto;
}
.step-history pre {
  font-size: 10px;
  max-height: 100px;
  overflow-y: auto;
}

.main-content {
  margin-top: 8px;
  padding: 8px;
  background: rgba(255,255,255,0.04);
  border-radius: 6px;
}
.streaming .cursor-blink {
  display: inline-block;
  width: 6px;
  height: 14px;
  background: #67e8f9;
  animation: blink 1s infinite;
  vertical-align: middle;
  margin-right: 4px;
}
@keyframes blink { 50% { opacity: 0; } }

.final-content { white-space: pre-wrap; word-break: break-word; }

:deep(.el-collapse) {
  --el-collapse-border-color: rgba(255,255,255,0.06);
}
:deep(.el-collapse-item__header) {
  background: rgba(255,255,255,0.03);
  border-radius: 4px;
  padding: 0 12px;
  height: auto;
  min-height: 36px;
  line-height: 36px;
}
:deep(.el-collapse-item__wrap) {
  border: none;
  background: transparent;
}
.step-thinking :deep(.el-collapse-item__header) { color: #67e8f9; }
.step-action :deep(.el-collapse-item__header) { color: #bae6fd; }
.step-observation :deep(.el-collapse-item__header) { color: #86efac; }
</style>
