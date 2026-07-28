<template>
  <article class="agent-msg" :class="`role-${message.role}`">

    <!-- 用户消息 -->
    <p v-if="message.role === 'user'" class="user-text">{{ message.content }}</p>

    <!-- 助手消息 -->
    <template v-else-if="message.role === 'assistant'">

      <!--
        统一渲染：一次遍历 steps，按 ReAct 顺序：thought(内嵌) → tool → observation
        steps 格式（来自 DB 或 SSE）：
          DB:  { step, action, args, thought, observation, status }
          SSE: { type:'thinking', thought } | { type:'action', tool_name, tool_args, thought }
                | { type:'observation', observation }
        统一策略：每 step 一个卡片，thought 作为展开的副标题，observation 作为展开的正文
      -->
      <div v-if="renderedSteps.length > 0" class="steps-list">
        <div
          v-for="(item, idx) in renderedSteps"
          :key="idx"
          class="step-card"
          :class="`step-${item.statusClass}`"
        >
          <!-- 卡片头部：序号 + 工具 + 状态 + 审批按钮 / 展开箭头 -->
          <div class="step-header" @click.stop="toggleExpand(idx)">
            <span class="step-num">{{ item.stepNum }}</span>
            <span class="step-icon">{{ item.icon }}</span>
            <span class="step-tool">{{ item.toolName }}</span>
            <el-tag size="small" :type="item.tagType" effect="plain">{{ item.label }}</el-tag>
            <span v-if="item.duration" class="step-dur">{{ item.duration }}ms</span>

            <!-- 待审批 -->
            <template v-if="item.waitingApproval">
              <el-tag size="small" type="warning" effect="plain">待审批</el-tag>
              <div class="approval-btns" @click.stop>
                <button class="btn-allow" @click="onApprove(item.approvalToken)">Allow</button>
                <button class="btn-reject" @click="onReject(item.approvalToken)">Reject</button>
              </div>
            </template>

            <!-- 已拒绝 -->
            <el-tag v-else-if="item.denied" size="small" type="warning" effect="plain">已拒绝</el-tag>

            <!-- 展开箭头 -->
            <el-icon class="step-arrow" :class="{ 'arrow-open': expandedIdx.has(idx) }">
              <CaretBottom />
            </el-icon>
          </div>

          <!-- thought（推理过程），折叠时显示一行摘要 -->
          <div
            v-if="item.thought"
            class="step-thought"
            :class="{ 'thought-collapsed': !expandedIdx.has(idx) }"
            @click="toggleExpand(idx)"
          >
            <span class="thought-label">推理</span>
            <span class="thought-text">{{ item.thought }}</span>
          </div>

          <!-- 展开体：参数 + 结果 -->
          <div v-show="expandedIdx.has(idx)" class="step-body">
            <div v-if="item.hasArgs" class="step-section">
              <span class="section-label">参数</span>
              <pre class="step-pre">{{ item.formattedArgs }}</pre>
            </div>
            <div v-if="item.hasResult" class="step-section">
              <span class="section-label">结果</span>
              <pre class="step-pre">{{ item.formattedResult }}</pre>
            </div>
          </div>
        </div>
      </div>

      <!-- 正文：Markdown 渲染（浅色主题，与页面背景一致） -->
      <div class="msg-body-md">
        <MarkdownView :content="displayText" theme="light" />
        <span v-if="message.status === 'streaming'" class="cursor-blink"></span>
      </div>

      <!-- 空内容占位（工具调用但正文为空） -->
      <div
        v-if="renderedSteps.length > 0 && !displayText"
        class="empty-answer-hint"
      >
        <el-icon><Warning /></el-icon>
        <span>工具已执行完毕，但最终回答未生成（可能被截断）</span>
      </div>

      <!-- 元信息 -->
      <div v-if="message.status === 'done'" class="msg-meta">
        <span v-if="message.confidence">
          <el-icon><DataAnalysis /></el-icon>
          置信度 {{ (message.confidence * 100).toFixed(0) }}%
        </span>
        <span v-if="message.toolsUsed?.length">
          <el-icon><Tools /></el-icon>
          {{ message.toolsUsed.length }} 个工具
        </span>
        <span v-if="message.sessionId" class="session-link" @click="$emit('open-session', message.sessionId)">
          <el-icon><Link /></el-icon>
          {{ message.sessionId.slice(0, 12) }}...
        </span>
      </div>
    </template>

    <!-- 系统消息 -->
    <div v-else-if="message.role === 'system'" class="system-msg">
      <el-tag size="small" type="info" effect="plain">系统</el-tag>
      <span class="system-text">{{ message.content }}</span>
    </div>

  </article>
</template>

<script setup>
import { computed, ref } from 'vue'
import { CaretBottom, DataAnalysis, Tools, Link, Warning } from '@element-plus/icons-vue'
import MarkdownView from './MarkdownView.vue'
import { ElMessage } from 'element-plus'
import { agentV3Approve } from '@/api/agent'

const props = defineProps({
  message: { type: Object, required: true },
})
const emit = defineEmits(['open-session', 'approve', 'reject'])

const expandedIdx = ref(new Set())

function toggleExpand(idx) {
  if (expandedIdx.value.has(idx)) {
    expandedIdx.value.delete(idx)
  } else {
    expandedIdx.value.add(idx)
  }
}

// ---- 工具图标 ----
function toolIcon(name) {
  const t = (name || '').toLowerCase()
  if (t.includes('signal')) return '🚦'
  if (t.includes('device') || t.includes('command') || t.includes('restart')) return '⚙️'
  if (t.includes('report')) return '📊'
  if (t.includes('alert') || t.includes('plan') || t.includes('emergency')) return '🛡️'
  if (t.includes('predict') || t.includes('cascade')) return '📈'
  if (t.includes('traffic') || t.includes('flow') || t.includes('forecast')) return '🚗'
  if (t.includes('incident') || t.includes('accident')) return '🚨'
  if (t.includes('intersection') || t.includes('road')) return '🔀'
  if (t.includes('broadcast')) return '📢'
  if (t.includes('diagnostic') || t.includes('auto_diag')) return '🔍'
  return '🔧'
}

// ---- 格式化工具 ----
function fmt(v) {
  if (v === null || v === undefined) return ''
  if (typeof v === 'string') return v
  try { return JSON.stringify(v, null, 2) } catch { return String(v) }
}

// ---- 统一渲染步骤 ----
// 策略：每个 DB step(stepN) → 一个卡片
//       SSE steps：每 type:'thinking' → thought-only 块 | type:'action' → 卡片
// 自动展开前 3 个或包含失败/拒绝的
const renderedSteps = computed(() => {
  const steps = props.message.steps || []
  const out = []

  for (const s of steps) {
    const type = s.type

    // 纯 thinking 块（SSE 格式，且无 tool 字段）
    if (type === 'thinking' || (s.thought && !s.action && !s.tool_name && !s.tool)) {
      out.push({
        stepNum: s.step ?? (out.length + 1),
        toolName: null,
        icon: '💭',
        thought: s.thought || s.content || '',
        formattedArgs: '',
        hasArgs: false,
        formattedResult: '',
        hasResult: false,
        duration: s.duration || null,
        status: 'thinking',
        statusClass: 'thinking',
        tagType: 'info',
        label: '思考',
        denied: false,
        waitingApproval: false,
        approvalToken: null,
        _isThoughtOnly: true,
      })
      continue
    }

    // 工具调用步骤
    const tool = s.action || s.tool_name || s.tool
    const args = s.args || s.tool_args
    const thought = s.thought || ''
    const obsRaw = s.observation ?? s.raw ?? null
    const obsText = s.content ?? null
    const obsSuccess = s.success ?? null
    const obsDur = s.duration ?? s.duration_ms ?? null
    const rawStatus = s.status

    // 审批状态
    if (s._waiting === true || s._approval_token) {
      out.push({
        stepNum: s.step ?? (out.length + 1),
        toolName: tool,
        icon: toolIcon(tool),
        thought,
        formattedArgs: fmt(args),
        hasArgs: args != null && !(typeof args === 'object' && Object.keys(args).length === 0),
        formattedResult: obsRaw !== null ? fmt(obsRaw) : '',
        hasResult: obsRaw !== null,
        duration: obsDur,
        status: 'waiting',
        statusClass: 'waiting',
        tagType: 'warning',
        label: '待审批',
        denied: false,
        waitingApproval: true,
        approvalToken: s._approval_token,
        _isThoughtOnly: false,
      })
      continue
    }

    // 已拒绝
    if (s.denied === true || rawStatus === 'skipped') {
      out.push({
        stepNum: s.step ?? (out.length + 1),
        toolName: tool,
        icon: toolIcon(tool),
        thought,
        formattedArgs: fmt(args),
        hasArgs: args != null,
        formattedResult: obsRaw !== null ? fmt(obsRaw) : '用户拒绝执行',
        hasResult: true,
        duration: obsDur,
        status: 'denied',
        statusClass: 'denied',
        tagType: 'warning',
        label: '已拒绝',
        denied: true,
        waitingApproval: false,
        approvalToken: null,
        _isThoughtOnly: false,
      })
      continue
    }

    // 成功/失败
    const success = obsSuccess ?? (rawStatus === 'completed' ? true : rawStatus === 'failed' ? false : null)
    const status = success === false ? 'fail' : success === true ? 'ok' : 'running'
    const tagType = { ok: 'success', fail: 'danger', running: 'warning', thinking: 'info' }[status] || 'info'
    const label = { ok: '成功', fail: '失败', running: '执行中', thinking: '思考' }[status] || status

    out.push({
      stepNum: s.step ?? (out.length + 1),
      toolName: tool,
      icon: toolIcon(tool),
      thought,
      formattedArgs: fmt(args),
      hasArgs: args != null && !(typeof args === 'object' && Object.keys(args).length === 0),
      formattedResult: obsRaw !== null ? fmt(obsRaw) : (obsText || ''),
      hasResult: obsRaw !== null || obsText !== null,
      duration: obsDur,
      status,
      statusClass: status,
      tagType,
      label,
      denied: false,
      waitingApproval: false,
      approvalToken: null,
      _isThoughtOnly: false,
    })
  }

  // 自动展开前 3 个，或包含失败/拒绝/待审批的
  const autoExpand = new Set()
  for (let i = 0; i < out.length; i++) {
    if (i < 3) autoExpand.add(i)
    if (['fail', 'denied', 'waiting'].includes(out[i].status)) autoExpand.add(i)
  }
  // 初始化 expandedIdx
  expandedIdx.value = autoExpand

  return out
})

// 正文显示
const displayText = computed(() => {
  if (props.message.status === 'streaming') return props.message.streamingText || ''
  return props.message.content || ''
})

async function onApprove(approvalToken) {
  try {
    await agentV3Approve(approvalToken, true)
    ElMessage.success('已允许执行')
  } catch (e) {
    ElMessage.error(`允许失败: ${e.message}`)
  }
}

async function onReject(approvalToken) {
  try {
    await agentV3Approve(approvalToken, false)
    ElMessage.info('已拒绝执行')
  } catch (e) {
    ElMessage.error(`拒绝失败: ${e.message}`)
  }
}
</script>

<style scoped>
.agent-msg { margin: 14px 0; padding: 0; line-height: 1.7; color: #1f2937; }

/* 用户消息 */
.user-text { margin: 0; padding: 5px 0; color: #0f172a; font-size: 16.5px; line-height: 1.7; word-break: break-word; }

/* 系统消息 */
.system-msg { display: flex; align-items: center; gap: 9px; padding: 5px 0; color: #475569; font-size: 16.5px; }
.system-text { color: #1f2937; }

/* ===== 统一步骤列表 ===== */
.steps-list { margin: 8px 0; display: flex; flex-direction: column; gap: 8px; }

.step-card {
  border-radius: 0;
  border: 1px solid #e2e8f0;
  background: #fff;
  overflow: hidden;
  transition: border-color 0.15s, box-shadow 0.15s;
  font-size: 16.5px;
  color: #1f2937;
}
.step-card:hover { box-shadow: 0 2px 8px rgba(0,0,0,0.06); }
.step-card.step-ok     { border-left: 3px solid #22c55e; }
.step-card.step-fail   { border-left: 3px solid #ef4444; }
.step-card.step-running{ border-left: 3px solid #f59e0b; }
.step-card.step-denied { border-left: 3px solid #f59e0b; background: #fffbeb; }
.step-card.step-waiting{ border-left: 3px solid #f59e0b; background: #fffbeb; }
.step-card.step-thinking{ border-left: 3px solid #94a3b8; background: #f8fafc; }

/* 卡片头部 */
.step-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: #f8fafc;
  font-size: 16.5px;
  color: #1f2937;
  cursor: pointer;
  user-select: none;
}
.step-card.step-ok    .step-header { background: #f0fdf4; }
.step-card.step-fail   .step-header { background: #fef2f2; }
.step-card.step-thinking .step-header { background: #f8fafc; }

.step-num {
  font-size: 15px;
  color: #94a3b8;
  font-family: monospace;
  min-width: 24px;
  text-align: center;
}
.step-icon { font-size: 16.5px; line-height: 1; }
.step-tool {
  color: #0369a1;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 15px;
  font-weight: 700;
}
.step-dur { color: #94a3b8; font-size: 15px; font-family: monospace; margin-left: auto; }
.step-arrow {
  margin-left: auto;
  color: #94a3b8;
  transition: transform 0.2s;
  flex-shrink: 0;
}
.step-arrow.arrow-open { transform: rotate(180deg); }

/* 推理过程 */
.step-thought {
  padding: 8px 14px 10px 48px;
  background: #fafbfc;
  border-top: 1px solid #f1f5f9;
  font-size: 16.5px;
  color: #1f2937;
  display: flex;
  gap: 7px;
  align-items: flex-start;
  cursor: pointer;
}
.thought-label {
  font-size: 13.5px;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  white-space: nowrap;
  flex-shrink: 0;
  margin-top: 2px;
  font-weight: 600;
}
.thought-text {
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.6;
  color: #1f2937;
}
.step-thought.thought-collapsed .thought-text {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* 展开体 */
.step-body { padding: 12px 16px 14px; border-top: 1px solid #f1f5f9; }
.step-section { margin: 6px 0; }
.section-label {
  display: inline-block;
  font-size: 13.5px;
  color: #475569;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 5px;
  font-weight: 600;
}
.step-pre {
  margin: 0;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 0;
  padding: 10px 14px;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 15px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 320px;
  overflow-y: auto;
  color: #1f2937;
}

/* 正文 */
.msg-body-md { color: #1f2937; font-size: 16.5px; margin-top: 8px; }

/* 空内容提示 */
.empty-answer-hint {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 7px;
  padding: 8px 14px;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: 0;
  font-size: 15px;
  color: #92400e;
}

/* 审批按钮 */
.approval-btns { display: flex; gap: 7px; margin-left: auto; flex-shrink: 0; }
.btn-allow, .btn-reject {
  border: none; border-radius: 0; padding: 6px 14px;
  font-size: 15px; font-weight: 600; cursor: pointer;
  transition: opacity 0.12s, transform 0.1s; letter-spacing: 0.02em;
}
.btn-allow { background: #22c55e; color: #fff; }
.btn-allow:hover { background: #16a34a; transform: translateY(-1px); }
.btn-allow:active { transform: translateY(0); }
.btn-reject { background: #ef4444; color: #fff; }
.btn-reject:hover { background: #dc2626; transform: translateY(-1px); }
.btn-reject:active { transform: translateY(0); }

/* 光标 */
.cursor-blink {
  display: inline-block; width: 8px; height: 16px; background: #0ea5e9;
  animation: blink 1s infinite; vertical-align: text-bottom; margin-left: 2px;
}
@keyframes blink { 50% { opacity: 0; } }

/* 元信息 */
.msg-meta {
  display: flex; flex-wrap: wrap; gap: 14px; margin-top: 10px;
  padding-top: 7px; border-top: 1px solid #e2e8f0;
  font-size: 15px; color: #475569;
}
.msg-meta span { display: flex; align-items: center; gap: 5px; }
.session-link { cursor: pointer; font-family: monospace; color: #0369a1; }
.session-link:hover { color: #0c4a6e; text-decoration: underline; }
</style>
