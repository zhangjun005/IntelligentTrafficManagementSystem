<template>
  <div class="traffic-agent-v3">
    <!-- ======== 顶部横条 ======== -->
    <div class="topbar">
      <div class="topbar-row">
        <div class="topbar-group">
          <span class="topbar-label">会话ID</span>
          <span class="session-id">{{ sessionId ? sessionId.slice(0, 16) + '...' : '新会话' }}</span>
        </div>

        <el-divider direction="vertical" />

        <div class="topbar-group">
          <span class="topbar-label">路口:</span>
          <el-select v-model="filterIntersection" placeholder="全部" clearable size="small" style="width: 130px">
            <el-option label="全部" value="" />
            <el-option v-for="i in intersections" :key="i.id" :label="i.name" :value="i.id" />
          </el-select>
        </div>

        <div class="topbar-group">
          <span class="topbar-label">设备:</span>
          <el-select v-model="filterDevice" placeholder="全部" clearable size="small" style="width: 130px">
            <el-option label="全部" value="" />
            <el-option v-for="d in devices" :key="d.id" :label="d.id" :value="d.id" />
          </el-select>
        </div>

        <el-divider direction="vertical" />

        <!-- scheduler 状态指示器 -->
        <el-popover placement="bottom" :width="380" trigger="click" @show="loadSchedulerStatus">
          <template #reference>
            <el-button size="small" plain :type="schedulerDotType">
              <el-icon><Timer /></el-icon>
              调度器
              <span class="status-dot" :class="schedulerDotClass"></span>
            </el-button>
          </template>
          <div v-loading="schedulerLoading" class="scheduler-popover">
            <div class="scheduler-header">
              <span class="scheduler-started">
                <el-icon v-if="scheduler.started"><CircleCheck /></el-icon>
                <el-icon v-else><CircleClose /></el-icon>
                {{ scheduler.started ? '已启动' : '未启动' }}
              </span>
              <el-button size="small" text @click="loadSchedulerStatus">
                <el-icon><Refresh /></el-icon>
              </el-button>
            </div>
            <div v-for="lv in ['big', 'medium', 'small', 'cleanup']" :key="lv" class="scheduler-row">
              <div class="lv-name">
                <el-tag size="small" :type="lvTagType(lv)" effect="plain">{{ lvLabel(lv) }}</el-tag>
                <small class="lv-cron">{{ scheduler.cron_specs?.[lv] || '' }}</small>
              </div>
              <div class="lv-next">
                <span v-if="scheduler.next_runs?.[lv]" class="lv-next-rel">{{ formatRelative(scheduler.next_runs_in_sec?.[lv]) }}</span>
                <span v-else class="lv-na">—</span>
                <small v-if="scheduler.next_runs?.[lv]" class="lv-next-iso">{{ fmtTime(scheduler.next_runs[lv]) }}</small>
              </div>
            </div>
            <template v-if="scheduler.recent_bigs?.length">
              <el-divider />
              <div class="recent-bigs-label">最近大级调度</div>
              <div v-for="b in scheduler.recent_bigs" :key="b.id" class="recent-big-row">
                <span class="rb-time">{{ fmtTime(b.started_at) }}</span>
                <el-tag size="small" :type="statusType(b.status)">{{ b.status }}</el-tag>
                <span class="rb-summary">{{ truncate(b.summary, 40) }}</span>
              </div>
            </template>
            <el-divider />
            <div class="scheduler-foot">
              <span>活跃 task: <b>{{ scheduler.running_tasks ?? 0 }}</b></span>
              <span>未完成: <b>{{ scheduler.active_session_count ?? 0 }}</b></span>
            </div>
            <div class="scheduler-now">当前: {{ fmtDateTime(scheduler.now_local) }} ({{ scheduler.tz }})</div>
          </div>
        </el-popover>

        <el-popover placement="bottom" :width="360" trigger="click">
          <template #reference>
            <el-button size="small" type="info" plain>
              <el-icon><Tools /></el-icon>
              工具 ({{ availableTools.length }})
            </el-button>
          </template>
          <div class="tools-popover">
            <div v-for="t in availableTools" :key="t.name" class="tool-chip">
              <strong>{{ t.name }}</strong>
              <span class="tool-cat">{{ t.category }}</span>
              <div class="tool-desc">{{ t.description }}</div>
            </div>
          </div>
        </el-popover>

        <div class="topbar-spacer" />

        <el-button-group>
          <el-button type="primary" size="small" plain :loading="triggering === 'small'" @click="onTriggerManual('small')">
            <el-icon><Lightning /></el-icon>小
          </el-button>
          <el-button type="primary" size="small" plain :loading="triggering === 'medium'" @click="onTriggerManual('medium')">
            <el-icon><Lightning /></el-icon>中
          </el-button>
          <el-button type="primary" size="small" plain :loading="triggering === 'big'" @click="onTriggerManual('big')">
            <el-icon><Lightning /></el-icon>大
          </el-button>
        </el-button-group>

        <el-divider direction="vertical" />

        <el-button size="small" plain :disabled="streaming" @click="onNewChat">
          <el-icon><Plus /></el-icon>新对话
        </el-button>
        <el-button type="success" size="small" plain @click="goToReports">
          <el-icon><Document /></el-icon>日报
        </el-button>
      </div>
    </div>

    <!-- ======== 主体 ======== -->
    <div class="main">
      <!-- ======== 左侧：历史面板 ======== -->
      <div class="history-panel">
        <!-- 切换：自动 / 手动 -->
        <div class="panel-tabs">
          <button
            class="tab-btn"
            :class="{ active: historyTab === 'auto' }"
            @click="historyTab = 'auto'; loadGrouped()"
          >
            <el-icon><Timer /></el-icon>自动调度
          </button>
          <button
            class="tab-btn"
            :class="{ active: historyTab === 'manual' }"
            @click="historyTab = 'manual'; loadManualSessions()"
          >
            <el-icon><User /></el-icon>手动会话
          </button>
        </div>

        <!-- 自动调度视图：7个大级 cascade -->
        <div v-if="historyTab === 'auto'" class="history-list">
          <div v-if="groupedLoading" class="history-loading">
            <el-icon class="is-loading"><Loading /></el-icon>加载中
          </div>
          <div v-else-if="!grouped.bigs?.length" class="empty-history">
            暂无自动调度会话
          </div>
          <template v-else>
            <!-- 循环每个大 -->
            <div v-for="big in grouped.bigs" :key="big.id" class="big-block">
              <!-- 大级 header -->
              <div class="block-header level-big" :class="{ expanded: isBigExpanded(big) }">
                <!-- 展开折叠图标 -->
                <span class="header-toggle" @click.stop="toggleBig(big.id)">
                  <el-icon v-if="isBigExpanded(big)"><CaretBottom /></el-icon>
                  <el-icon v-else><CaretRight /></el-icon>
                </span>
                <!-- 内容区：点开会话 -->
                <div class="header-content" @click="openSessionById(big.id)">
                  <el-icon><Sunny /></el-icon>
                  <div class="block-header-info">
                    <span class="block-level-tag danger">大级</span>
                    <span class="block-time">{{ fmtTime(big.started_at) }}</span>
                  </div>
                  <el-tag size="small" :type="statusType(big.status)">{{ big.status }}</el-tag>
                  <span v-if="big.summary" class="block-summary">{{ truncate(big.summary, 30) }}</span>
                  <span class="block-badge" :title="`${(big.mediums || []).length} 个中`">{{ countAllMediums(big) }}</span>
                </div>
              </div>

              <!-- 中级 + 小级 cascade -->
              <div v-show="isBigExpanded(big)" class="block-body">
                <template v-if="(big.mediums || []).length">
                  <div
                    v-for="medium in big.mediums"
                    :key="medium.id || `${big.id}::implicit`"
                    class="medium-block"
                  >
                    <!-- 中级 header -->
                    <div
                      class="block-header level-medium"
                      :class="{ expanded: isMediumExpanded(big, medium), implicit: medium.is_implicit }"
                      >
                      <!-- 展开折叠图标 -->
                      <span class="header-toggle" @click.stop="toggleMedium(medium.id)">
                        <el-icon v-if="isMediumExpanded(big, medium)"><CaretBottom /></el-icon>
                        <el-icon v-else><CaretRight /></el-icon>
                      </span>
                      <!-- 内容区：点开会话 -->
                      <div class="header-content" @click="openSessionById(medium.id)">
                        <el-icon><Clock /></el-icon>
                        <div class="block-header-info">
                          <span class="block-level-tag primary">{{ medium.is_implicit ? '直接小级' : '中级' }}</span>
                          <span class="block-time">{{ fmtTime(medium.started_at) }}</span>
                        </div>
                        <el-tag size="small" :type="statusType(medium.status)">{{ medium.status }}</el-tag>
                        <span v-if="medium.summary" class="block-summary">{{ truncate(medium.summary, 28) }}</span>
                        <span class="block-badge" :title="`${(medium.smalls || []).length} 个小`">
                          {{ (medium.smalls || []).length }}
                        </span>
                      </div>
                    </div>

                    <!-- 小级列表 -->
                    <div v-show="isMediumExpanded(big, medium)" class="small-list">
                      <div
                        v-for="small in (medium.smalls || [])"
                        :key="small.id"
                        class="auto-card level-small"
                        @click="openSessionById(small.id)"
                      >
                        <div class="auto-card-head">
                          <span class="auto-card-time">{{ fmtTime(small.started_at) }}</span>
                          <el-tag size="small" :type="statusType(small.status)">{{ small.status }}</el-tag>
                          <span v-if="small.intersection_id" class="auto-card-intersection">路口 {{ small.intersection_id }}</span>
                        </div>
                        <div v-if="small.summary" class="auto-card-summary">{{ truncate(small.summary, 55) }}</div>
                      </div>
                    </div>
                  </div>
                </template>

                <!-- 空的 big（大之后没有中也没有小） -->
                <div v-else class="big-empty">该时段暂无中小级调度</div>
              </div>
            </div>
          </template>
        </div>

        <!-- 手动会话视图 -->
        <div v-else class="history-list">
          <div v-if="manualLoading" class="history-loading">
            <el-icon class="is-loading"><Loading /></el-icon>加载中
          </div>
          <div v-else-if="!manualSessions.length" class="empty-history">暂无手动会话</div>
          <div
            v-else
            v-for="s in manualSessions"
            :key="s.id"
            class="auto-card level-manual"
            @click="openSessionById(s.id)"
          >
            <div class="auto-card-head">
              <span class="auto-card-time">{{ fmtTime(s.started_at) }}</span>
              <el-tag size="small" :type="statusType(s.status)">{{ s.status }}</el-tag>
            </div>
            <div v-if="s.user_query" class="auto-card-summary">{{ truncate(s.user_query, 55) }}</div>
            <div v-else-if="s.summary" class="auto-card-summary">{{ truncate(s.summary, 55) }}</div>
          </div>
        </div>
      </div>

      <!-- ======== 右侧：对话流 ======== -->
      <div class="chat-panel">
        <div class="messages" ref="messagesRef">
          <div v-if="!messages.length" class="empty-state">
            <el-icon size="48"><ChatLineSquare /></el-icon>
            <h3>开始新会话</h3>
            <p>输入问题，Agent 实时推理并调用工具</p>
            <p>或点击顶部"触发 大/中/小"启动自主巡检</p>
          </div>
          <AgentMessageRenderer
            v-for="msg in messages"
            :key="msg.id"
            :message="msg"
            @open-session="openSessionById"
            @approve="onApprove"
            @reject="onReject"
          />
        </div>

        <!-- 待审批工具调用（浮动面板） -->
        <div v-if="pendingApprovals.size > 0" class="approval-panel">
          <div class="approval-header">
            <el-icon><Warning /></el-icon>
            <span>待审批的操作</span>
            <span class="approval-count">{{ pendingApprovals.size }}</span>
          </div>
          <div
            v-for="(item, token) in pendingApprovals"
            :key="token"
            class="approval-item"
          >
            <div class="approval-tool-info">
              <span class="approval-tool-name">{{ item.tool_name }}</span>
              <el-tag size="small" type="danger" effect="plain">高危</el-tag>
              <span class="approval-step">步骤 {{ item.step }}</span>
            </div>
            <div class="approval-args">
              <pre>{{ JSON.stringify(item.tool_args, null, 2) }}</pre>
            </div>
            <div class="approval-actions">
              <button class="btn-allow" @click="onApprove(token)">允许执行</button>
              <button class="btn-reject" @click="onReject(token)">拒绝</button>
            </div>
          </div>
        </div>

        <!-- 输入区 -->
        <div class="input-area">
          <div class="input-toolbar">
            <el-button
              size="small"
              text
              type="primary"
              @click="insertAutoDiagnostics"
              :disabled="streaming"
              title="插入近期自动巡检摘要"
            >
              <el-icon><Lightning /></el-icon>引用自动巡检
            </el-button>
          </div>
          <el-input
            v-model="inputText"
            type="textarea"
            :rows="2"
            placeholder="输入查询，例如：现在哪个路口最堵？"
            :disabled="streaming"
            @keydown.enter.ctrl.exact="sendMessage"
          />
          <div class="input-actions">
            <span class="hint">{{ streaming ? 'Agent 推理中...' : 'Ctrl+Enter 发送' }}</span>
            <div class="action-buttons">
              <el-button v-if="streaming" plain @click="onCancel">取消</el-button>
              <el-button type="primary" :loading="streaming" :disabled="!inputText.trim()" @click="sendMessage">
                <el-icon><Promotion /></el-icon>发送
              </el-button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  Tools, Refresh, Lightning, Document, Plus,
  User, ChatLineSquare, Promotion, Timer, Sunny, Clock, Loading,
  CaretRight, CaretBottom, CircleCheck, CircleClose, Warning,
} from '@element-plus/icons-vue'
import AgentMessageRenderer from '@/components/AgentChat/AgentMessageRenderer.vue'
import {
  agentV3Stream, agentV3Trigger, agentV3Grouped,
  agentV3GetSession, agentV3ListSessions, agentV3SchedulerStatus,
  getAvailableTools, agentV3Approve,
} from '@/api/agent'
import request from '@/utils/api'

const router = useRouter()

const sessionId = ref(null)
const filterIntersection = ref('')
const filterDevice = ref('')
const inputText = ref('')
const streaming = ref(false)
const triggering = ref(null)
const abortController = ref(null)
const messages = ref([])
const messagesRef = ref(null)
const availableTools = ref([])
const intersections = ref([])
const devices = ref([])

const pendingApprovals = ref({})

// ==================== 历史面板 ====================
const historyTab = ref('auto') // 'auto' | 'manual'
const groupedLoading = ref(false)
const manualLoading = ref(false)

// grouped.bigs: 来自 /v3/grouped，新 cascade 结构
const grouped = reactive({ bigs: [] })

// 折叠状态：按 id 持久化，避免 loadGrouped 重新拉数据后丢失
const expandedBigs = ref(new Set())
const expandedMediums = ref(new Set())

function toggleBig(id) {
  if (!id) return
  const s = expandedBigs.value
  if (s.has(id)) s.delete(id); else s.add(id)
}
function toggleMedium(id) {
  // 中级可能是 implicit (id 为 null)，按 `${bigId}::implicit` 区分
  const key = id || '__implicit__'
  const s = expandedMediums.value
  if (s.has(key)) s.delete(key); else s.add(key)
}

// 把 implicit medium 也算在所属 big 的折叠里
function isBigExpanded(big) {
  return expandedBigs.value.has(big.id)
}
function isMediumExpanded(big, medium) {
  const key = medium.id || `${big.id}::implicit`
  return expandedMediums.value.has(key)
}

// manualSessions: 来自 /v3/sessions?trigger_type=user,manual
const manualSessions = ref([])

// scheduler 状态
const schedulerLoading = ref(false)
const scheduler = reactive({
  started: false,
  cron_specs: {},
  next_runs: {},
  next_runs_in_sec: {},
  running_tasks: 0,
  active_session_count: 0,
  now_local: null,
  tz: 'Asia/Shanghai',
  recent_bigs: [],
})

// ==================== 统一时间格式化（Asia/Shanghai）====================
const SH_TZ = 'Asia/Shanghai'

function fmtDateTime(isoStr) {
  if (!isoStr) return ''
  try {
    const d = new Date(isoStr)
    return d.toLocaleString('zh-CN', { timeZone: SH_TZ, hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch { return isoStr }
}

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

function formatRelative(sec) {
  if (sec == null) return ''
  if (sec <= 0) return '即将'
  if (sec < 60) return `${sec}s后`
  if (sec < 3600) return `${Math.round(sec / 60)}min后`
  if (sec < 86400) return `${Math.round(sec / 3600)}h后`
  return `${Math.round(sec / 86400)}d后`
}

// ==================== 辅助 ====================
function truncate(s, n) {
  if (!s) return ''
  return s.length > n ? s.slice(0, n) + '...' : s
}

function statusType(s) {
  return { running: 'warning', done: 'success', failed: 'danger' }[s] || 'info'
}

function lvLabel(lv) {
  return { big: '大级', medium: '中级', small: '小级', cleanup: '清理' }[lv] || lv
}

function lvTagType(lv) {
  return { big: 'danger', medium: 'primary', small: 'warning', cleanup: 'info' }[lv] || 'info'
}

function countAllMediums(big) {
  if (!big.mediums) return 0
  return big.mediums.reduce((acc, m) => acc + 1 + (m.smalls || []).length, 0)
}

function schedulerDotType() {
  return scheduler.started ? 'success' : 'danger'
}

function schedulerDotClass() {
  return scheduler.started ? 'on' : 'off'
}

// ==================== 数据加载 ====================

/**
 * 客户端兜底归组：即使后端数据有点偏差，前端也要保证
 * 「每个 big 之后、下个 big 之前的所有 medium/small 都归到这个 big 下」。
 *
 * 算法：
 *  1. 把 bigs 升序排（按 started_at asc）
 *  2. 把全量 medium/small 也升序排
 *  3. 每个 big 抓 (big.started_at, next_big.started_at] 区间内的 medium
 *  4. 每个 medium 抓 (medium.started_at, next_medium.started_at 或 next_big.started_at] 区间内的 small
 *  5. medium 自身按 asc 拼回 mediums；终极 small 落到 implicit medium
 *  6. 最后 result bbs desc 排序，最新的在前
 */
async function loadGrouped() {
  groupedLoading.value = true
  try {
    const res = await agentV3Grouped()
    if (!res.success) return

    const bigs = (res.bigs || []).slice()
      // 没有 started_at 的放最后，避免拖崩排序
      .sort((a, b) => new Date(a.started_at || 0) - new Date(b.started_at || 0))

    // 拉全量 sessions 用于客户端兜底
    let all = []
    try {
      const list = await agentV3ListSessions({ limit: 200 })
      all = list.sessions || []
    } catch (e) {
      console.warn('[loadGrouped] list sessions failed, fallback to server data only', e)
    }

    const allMediums = all
      .filter(s => s.trigger_type === 'medium')
      .sort((a, b) => new Date(a.started_at || 0) - new Date(b.started_at || 0))
    const allSmalls = all
      .filter(s => s.trigger_type === 'small')
      .sort((a, b) => new Date(a.started_at || 0) - new Date(b.started_at || 0))

    const toMs = (s) => new Date(s.started_at || 0).getTime()
    const inRange = (t, lo, hi) => t > lo && t <= hi

    const regrouped = bigs.map((big, i) => {
      const lo = toMs(big)
      const hi = i + 1 < bigs.length ? toMs(bigs[i + 1]) : Number.POSITIVE_INFINITY

      // 抓 (big.started_at, hi] 之间的 medium
      const mediumsRaw = allMediums.filter(m => inRange(toMs(m), lo, hi))

      // 抓 (big.started_at, hi] 之间的 small（用于 fallback 到 implicit medium）
      const smallsInBig = allSmalls.filter(s => inRange(toMs(s), lo, hi))

      let mediums
      if (mediumsRaw.length > 0) {
        mediums = mediumsRaw.map((m, j, arr) => {
          const medLo = toMs(m)
          const medHi = j + 1 < arr.length ? toMs(arr[j + 1]) : hi
          const smalls = allSmalls.filter(s => inRange(toMs(s), medLo, medHi))
          return { ...m, smalls }
        })
      } else if (smallsInBig.length > 0) {
        // 没有 medium 但有 small → implicit medium
        mediums = [{
          id: null,
          started_at: big.started_at,
          status: 'done',
          summary: null,
          is_implicit: true,
          smalls: smallsInBig,
        }]
      } else {
        mediums = []
      }

      return { ...big, mediums }
    })

    // desc 排序，最新的在最上方
    regrouped.sort((a, b) => toMs(b) - toMs(a))
    grouped.bigs = regrouped
  } catch (e) {
    console.error('loadGrouped error', e)
  } finally {
    groupedLoading.value = false
  }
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

async function loadSchedulerStatus() {
  schedulerLoading.value = true
  try {
    const res = await agentV3SchedulerStatus()
    if (res.success) {
      Object.assign(scheduler, res)
    }
  } catch (e) {
    console.error('loadSchedulerStatus error', e)
  } finally {
    schedulerLoading.value = false
  }
}

async function loadTools() {
  try {
    const res = await getAvailableTools()
    availableTools.value = res.tools || res.data?.tools || []
  } catch (e) { availableTools.value = [] }
}

async function loadIntersections() {
  try {
    const res = await request({ url: '/intersections/', method: 'get' })
    intersections.value = res.intersections || res.items || (Array.isArray(res) ? res : [])
  } catch (e) { intersections.value = [] }
}

async function loadDevices() {
  try {
    const res = await request({ url: '/devices/list', method: 'get' })
    devices.value = res.devices || res.items || (Array.isArray(res) ? res : [])
  } catch (e) { devices.value = [] }
}

// ==================== 发送消息 ====================

function insertAutoDiagnostics() {
  inputText.value = '帮我查看近期自动巡检的情况，总结一下今天大级、中级、小级各自做了什么。'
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
  abortController.value = new AbortController()

  try {
    for await (const { event, data } of agentV3Stream({
      query,
      intersectionId: filterIntersection.value || null,
      sessionId: sessionId.value,
    })) {
      if (abortController.value?.signal.aborted) break
      console.log('[TrafficAgent] SSE event:', event, 'keys:', Object.keys(data || {}))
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
          console.log('[TrafficAgent] waiting_approval received:', data)
          // 工具调用需用户审批：显示按钮，协程暂停
          pendingApprovals.value[data.approval_token] = {
            tool_name: data.tool_name,
            tool_args: data.tool_args,
            step: data.step,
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
    abortController.value = null
    if (historyTab.value === 'auto') loadGrouped()
    else loadManualSessions()
    loadSchedulerStatus()
  }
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

function onCancel() {
  abortController.value?.abort()
  abortController.value = null
  streaming.value = false
  ElMessage.info('已取消')
}

async function onApprove(approvalToken) {
  try {
    await agentV3Approve(approvalToken, true)
    ElMessage.success('已允许执行')
  } catch (e) {
    ElMessage.error(`审批失败: ${e.message}`)
  }
}

async function onReject(approvalToken) {
  try {
    await agentV3Approve(approvalToken, false)
    ElMessage.info('已拒绝执行')
  } catch (e) {
    ElMessage.error(`审批失败: ${e.message}`)
  }
}

// ==================== 手动触发 ====================
async function onTriggerManual(level) {
  if (triggering.value) return
  triggering.value = level
  try {
    const res = await agentV3Trigger(level)
    if (res.success) {
      ElMessage.success(`[${levelLabel(level)}] 已触发`)
      setTimeout(() => { loadGrouped(); loadSchedulerStatus() }, 2000)
    } else {
      ElMessage.error('触发失败')
    }
  } catch (e) {
    ElMessage.error(`触发失败: ${e.message}`)
  } finally {
    triggering.value = null
  }
}

// ==================== 历史会话详情 ====================
async function openSessionById(id) {
  if (!id) return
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

// ==================== 其他 ====================
function onNewChat() {
  if (streaming.value) { ElMessage.warning('正在执行中'); return }
  messages.value = []
  sessionId.value = null
  inputText.value = ''
}

function goToReports() {
  router.push('/admin/traffic/reports')
}

function scrollToBottom() {
  nextTick(() => {
    if (messagesRef.value) messagesRef.value.scrollTop = messagesRef.value.scrollHeight
  })
}

// ==================== 生命周期 ====================
onMounted(async () => {
  await Promise.all([
    loadGrouped(),
    loadTools(),
    loadIntersections(),
    loadDevices(),
    loadSchedulerStatus(),
  ])
  // 首次进入：所有 big 默认展开，中级默认收起
  expandedBigs.value = new Set(grouped.bigs.map(b => b.id).filter(Boolean))
})
</script>

<style scoped>
.traffic-agent-v3 {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: #f1f5f9;
  color: #1f2937;
  font-family: 'HarmonyOS Sans', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 16.5px; /* 放大 1.5 倍: 基准 11px → 16.5px */
}

/* ---- topbar ---- */
.topbar {
  background: #ffffff;
  border-bottom: 1px solid #e2e8f0;
  padding: 10px 18px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
}
.topbar-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.topbar-group { display: flex; align-items: center; gap: 5px; }
.topbar-label { font-size: 15px; color: #475569; }
.topbar-spacer { flex: 1; }
/* 2026-07-25：会话ID 一栏字体加粗 */
.topbar-group:has(.session-id) .topbar-label { font-weight: 700; color: #1e293b; }
.session-id {
  font-family: monospace; font-size: 15px; color: #0369a1;
  font-weight: 700;
  background: #e0f2fe; padding: 2px 8px; border-radius: 0;
}

/* scheduler dot */
.status-dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-left: 4px; }
.status-dot.on  { background: #22c55e; box-shadow: 0 0 5px rgba(34,197,94,0.5); }
.status-dot.off { background: #94a3b8; }

/* scheduler popover */
.scheduler-popover { max-height: 480px; overflow-y: auto; }
.scheduler-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.scheduler-started { display: inline-flex; align-items: center; gap: 4px; font-size: 16.5px; color: #0f172a; }
.scheduler-row { display: flex; justify-content: space-between; align-items: center; padding: 8px 0; border-bottom: 1px solid #f1f5f9; font-size: 16.5px; color: #1f2937; }
.lv-name { display: flex; align-items: center; gap: 5px; }
.lv-cron { color: #64748b; font-family: monospace; font-size: 15px; }
.lv-next { display: flex; flex-direction: column; align-items: flex-end; }
.lv-next-rel { color: #0369a1; font-weight: 600; }
.lv-next-iso { color: #94a3b8; font-size: 15px; font-family: monospace; }
.lv-na { color: #94a3b8; }
.recent-bigs-label { font-size: 16.5px; color: #475569; margin-bottom: 5px; font-weight: 600; }
.recent-big-row { display: flex; align-items: center; gap: 7px; padding: 4px 0; font-size: 16.5px; color: #1f2937; }
.rb-time { color: #0369a1; font-family: monospace; min-width: 80px; }
.rb-summary { color: #475569; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.scheduler-foot, .scheduler-now { font-size: 16.5px; color: #475569; display: flex; justify-content: space-between; }
.scheduler-foot b { color: #0f172a; }
.scheduler-now { display: block; margin-top: 5px; }

.tools-popover { max-height: 400px; overflow-y: auto; }
.tool-chip { padding: 8px 0; border-bottom: 1px solid #f1f5f9; font-size: 16.5px; }
.tool-chip strong { color: #0369a1; }
.tool-cat { font-size: 15px; background: #e2e8f0; padding: 2px 6px; border-radius: 0; margin-left: 5px; color: #475569; }
.tool-desc { color: #64748b; margin-top: 3px; font-size: 15px; }

/* ---- main ---- */
.main { flex: 1; display: flex; overflow: hidden; }

/* ---- history panel ---- */
.history-panel {
  width: 340px;
  border-right: 1px solid #e2e8f0;
  background: #ffffff;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* tabs */
.panel-tabs {
  display: flex;
  border-bottom: 1px solid #e2e8f0;
  background: #f8fafc;
  flex-shrink: 0;
}
.tab-btn {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 11px;
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  color: #64748b;
  font-size: 16.5px;
  font-family: 'HarmonyOS Sans', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  cursor: pointer;
  transition: all 0.15s;
}
.tab-btn:hover { color: #1f2937; background: #f1f5f9; }
.tab-btn.active { color: #0369a1; border-bottom-color: #0284c7; background: #e0f2fe; }

.history-list { flex: 1; overflow-y: auto; padding: 10px; }
.history-loading, .empty-history {
  text-align: center; padding: 24px; color: #94a3b8; font-size: 16.5px;
}

/* cascade blocks */
.big-block { margin-bottom: 8px; }

.block-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 12px;
  cursor: pointer;
  border-radius: 0;
  border-left: 3px solid transparent;
  font-size: 16.5px;
  user-select: none;
  background: #f8fafc;
  color: #1f2937;
  transition: background 0.12s;
}
.block-header:hover { background: #f1f5f9; }
.header-toggle {
  display: flex;
  align-items: center;
  cursor: pointer;
  flex-shrink: 0;
}
.header-content {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
  min-width: 0;
  cursor: pointer;
}
.level-big  { border-left-color: #dc2626; }
.level-medium { border-left-color: #0284c7; margin-left: 10px; }

.block-header-info { display: flex; flex-direction: column; flex: 1; min-width: 0; }
.block-level-tag { font-size: 15px; font-weight: 600; padding: 2px 8px; border-radius: 0; }
.block-level-tag.danger { background: #fee2e2; color: #b91c1c; }
.block-level-tag.primary { background: #dbeafe; color: #1d4ed8; }
.block-time { color: #475569; font-family: monospace; font-size: 15px; }
.block-summary { color: #64748b; font-size: 15px; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.block-badge {
  background: #e2e8f0; color: #475569; font-size: 14px;
  padding: 1px 8px; border-radius: 0; min-width: 24px; text-align: center; font-weight: 600;
}
.block-header.implicit .block-level-tag { background: #fef3c7; color: #b45309; }

.block-body { padding: 5px 0 5px 14px; }
.medium-block { margin: 5px 0; }
.small-list { padding: 3px 0 5px 18px; }
.big-empty { padding: 7px 10px; color: #94a3b8; font-size: 15px; font-style: italic; }

.auto-card {
  background: #ffffff;
  border-left: 2px solid #cbd5e1;
  border: 1px solid #e2e8f0;
  border-left-width: 2px;
  border-radius: 0;
  padding: 8px 12px;
  margin: 4px 0;
  cursor: pointer;
  font-size: 16.5px;
  color: #1f2937;
  transition: background 0.12s, border-color 0.12s;
}
.auto-card:hover { background: #f8fafc; border-left-color: #94a3b8; }
.level-small  { border-left-color: #f59e0b; }
.level-manual { border-left-color: #06b6d4; }

.auto-card-head { display: flex; justify-content: space-between; align-items: center; gap: 5px; flex-wrap: wrap; }
.auto-card-time { color: #475569; font-family: monospace; font-size: 15px; }
.auto-card-intersection { font-size: 15px; color: #0369a1; }
.auto-card-summary { color: #1f2937; font-size: 16.5px; line-height: 1.5; word-break: break-word; margin-top: 3px; }

/* ---- chat panel ---- */
.chat-panel { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.messages { flex: 1; overflow-y: auto; padding: 18px 22px; background: #f1f5f9; }
.empty-state { text-align: center; color: #94a3b8; padding: 70px 24px; background: #f1f5f9; min-height: 100%; }
.empty-state h3 { margin: 14px 0 8px; color: #0f172a; font-size: 24px; }
.empty-state p { font-size: 16.5px; margin: 5px 0; color: #475569; }

.input-area {
  border-top: 1px solid #e2e8f0;
  background: #ffffff;
  padding: 14px 16px;
}
.input-toolbar { margin-bottom: 7px; }
.input-actions { margin-top: 7px; display: flex; justify-content: space-between; align-items: center; }
.hint { font-size: 15px; color: #64748b; }
.action-buttons { display: flex; gap: 7px; }

/* ===== 审批面板 ===== */
.approval-panel {
  position: sticky;
  top: 0;
  z-index: 10;
  background: #fffbeb;
  border-bottom: 2px solid #f59e0b;
  padding: 14px 16px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.08);
}
.approval-header {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 16.5px;
  font-weight: 600;
  color: #92400e;
  margin-bottom: 10px;
}
.approval-count {
  background: #f59e0b;
  color: #fff;
  border-radius: 0;
  padding: 0 8px;
  font-size: 15px;
  line-height: 22px;
}
.approval-item {
  background: #ffffff;
  border: 1px solid #fde68a;
  border-radius: 0;
  padding: 12px 14px;
  margin-bottom: 10px;
}
.approval-tool-info {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 6px;
}
.approval-tool-name {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 16.5px;
  color: #0369a1;
  font-weight: 600;
}
.approval-step {
  font-size: 15px;
  color: #94a3b8;
  margin-left: auto;
}
.approval-args pre {
  margin: 0;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 0;
  padding: 8px 12px;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 15px;
  max-height: 160px;
  overflow-y: auto;
  color: #1f2937;
}
.approval-actions {
  display: flex;
  gap: 10px;
  margin-top: 10px;
}
.btn-allow, .btn-reject {
  border: none;
  border-radius: 0;
  padding: 8px 22px;
  font-size: 16.5px;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.12s, transform 0.1s;
}
.btn-allow {
  background: #22c55e;
  color: #ffffff;
}
.btn-allow:hover { background: #16a34a; transform: translateY(-1px); }
.btn-allow:active { transform: translateY(0); }
.btn-reject {
  background: #ef4444;
  color: #ffffff;
}
.btn-reject:hover { background: #dc2626; transform: translateY(-1px); }
.btn-reject:active { transform: translateY(0); }
</style>
