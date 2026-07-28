import request from '@/utils/api'

/**
 * AI Agent API
 * 基于 ReAct 推理框架的智能交通助手
 */

/**
 * Agent 智能查询（非流式，保持兼容）
 */
export function agentQuery(query, sessionId = null, showReasoning = true, maxSteps = 10, intersectionId = null) {
  return request({
    url: '/agent/query',
    method: 'post',
    timeout: 120000,
    data: {
      query,
      session_id: sessionId,
      show_reasoning: showReasoning,
      max_steps: maxSteps,
      intersection_id: intersectionId
    }
  })
}

/**
 * Agent 流式查询（SSE 事件流）
 *
 * 用法：
 *   for await (const {event, data} of agentQueryStream({...})) {
 *     if (event === 'token') msg.content += data.delta
 *     if (event === 'done') ...
 *   }
 */
export async function* agentQueryStream({
  query,
  sessionId = null,
  intersectionId = null,
  maxSteps = 10,
  showReasoning = true,
} = {}) {
  const res = await fetch('/api/v1/agent/query/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Accept': 'text/event-stream',
      'Authorization': localStorage.getItem('token') || ''
    },
    body: JSON.stringify({
      query,
      session_id: sessionId,
      intersection_id: intersectionId,
      max_steps: maxSteps,
      show_reasoning: showReasoning,
    })
  })
  if (!res.ok || !res.body) {
    throw new Error(`stream failed: ${res.status}`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buf = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const parts = buf.split('\n\n')
    buf = parts.pop()
    for (const p of parts) {
      const lines = p.split('\n')
      let ev = 'message'
      let data = ''
      for (const line of lines) {
        if (line.startsWith('event: ')) ev = line.slice(7).trim()
        else if (line.startsWith('data: ')) data += line.slice(6)
      }
      if (!data) continue
      try {
        yield { event: ev, data: JSON.parse(data) }
      } catch {
        yield { event: ev, data: { raw: data } }
      }
    }
  }
}

/**
 * Edge 事件流（SSE）
 */
export async function* edgeEventsStream() {
  const res = await fetch('/api/v1/edge/events/stream', {
    headers: { 'Accept': 'text/event-stream' }
  })
  if (!res.body) return
  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buf = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const parts = buf.split('\n\n')
    buf = parts.pop()
    for (const p of parts) {
      const lines = p.split('\n')
      let ev = 'message'
      let data = ''
      for (const line of lines) {
        if (line.startsWith('event: ')) ev = line.slice(7).trim()
        else if (line.startsWith('data: ')) data += line.slice(6)
      }
      if (!data) continue
      try { yield { event: ev, data: JSON.parse(data) } }
      catch { yield { event: ev, data: { raw: data } } }
    }
  }
}

/**
 * Edge 命令接口
 */
export const edgeApi = {
  snapshot(intersectionId) {
    const url = intersectionId
      ? `/edge/snapshot?intersection_id=${encodeURIComponent(intersectionId)}`
      : '/edge/snapshot'
    return request({ url, method: 'get' })
  },
  command({ intersectionId, action, riskLevel = 'low', confirmed = false, args = {} }) {
    return request({
      url: '/edge/command',
      method: 'post',
      data: {
        intersection_id: intersectionId,
        action,
        risk_level: riskLevel,
        confirmed,
        args,
      }
    })
  },
  simulateHeartbeatTimeout(intersectionId) {
    return request({
      url: '/edge/heartbeat-timeout',
      method: 'post',
      data: { intersection_id: intersectionId }
    })
  },
  simulateFlowSpike(intersectionId, roadId, flow) {
    return request({
      url: '/edge/flow-spike',
      method: 'post',
      data: { intersection_id: intersectionId, road_id: roadId, flow }
    })
  },
  recentEvents(limit = 50, intersectionId = null) {
    const params = { limit }
    if (intersectionId) params.intersection_id = intersectionId
    return request({ url: '/edge/events/recent', method: 'get', params })
  }
}

/**
 * 初始化 Agent 会话
 * @param {string} intersectionId - 预选路口ID（可选）
 * @param {object} context - 初始上下文（可选）
 */
export function initAgentSession(intersectionId = null, context = null) {
  return request({
    url: '/agent/session/init',
    method: 'post',
    data: {
      intersection_id: intersectionId,
      context: context
    }
  })
}

/**
 * 结束 Agent 会话
 * @param {string} sessionId - 会话ID
 * @param {boolean} saveMemory - 是否保存记忆
 */
export function endAgentSession(sessionId, saveMemory = true) {
  return request({
    url: '/agent/session/end',
    method: 'post',
    data: {
      session_id: sessionId,
      save_memory: saveMemory
    }
  })
}

/**
 * 获取推理历史
 * @param {string} sessionId - 会话ID
 */
export function getReasoningHistory(sessionId) {
  return request({
    url: `/agent/reasoning/${sessionId}`,
    method: 'get'
  })
}

/**
 * 获取可用工具列表
 */
export function getAvailableTools() {
  return request({
    url: '/agent/tools',
    method: 'get'
  })
}

/**
 * 获取 Agent 设置
 */
export function getAgentSettings() {
  return request({
    url: '/agent/settings',
    method: 'get'
  })
}

/**
 * Agent 状态管理
 */
export const agentStore = {
  sessionId: null,
  reasoningSteps: [],

  setSessionId(id) {
    this.sessionId = id
    localStorage.setItem('agent_session_id', id)
  },

  getSessionId() {
    if (!this.sessionId) {
      this.sessionId = localStorage.getItem('agent_session_id')
    }
    return this.sessionId
  },

  clearSession() {
    this.sessionId = null
    this.reasoningSteps = []
    localStorage.removeItem('agent_session_id')
  },

  addReasoningStep(step) {
    this.reasoningSteps.push(step)
  },

  getReasoningSteps() {
    return this.reasoningSteps
  },

  clearReasoningSteps() {
    this.reasoningSteps = []
  }
}

// ==================== Agent V3 (2026-07-21 改造) ====================

/**
 * Agent V3 流式 SSE 查询（新接口）
 */
export async function* agentV3Stream({
  query,
  sessionId = null,
  intersectionId = null,
  maxSteps = 12,
} = {}) {
  const res = await fetch('/api/v1/agent/v3/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Accept': 'text/event-stream',
      'Authorization': localStorage.getItem('token') || ''
    },
    body: JSON.stringify({
      query,
      session_id: sessionId,
      intersection_id: intersectionId,
      max_steps: maxSteps,
    })
  })
  if (!res.ok || !res.body) {
    throw new Error(`v3 stream failed: ${res.status}`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buf = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const parts = buf.split('\n\n')
    buf = parts.pop()
    for (const p of parts) {
      const lines = p.split('\n')
      let ev = 'message'
      let data = ''
      for (const line of lines) {
        if (line.startsWith('event: ')) ev = line.slice(7).trim()
        else if (line.startsWith('data: ')) data += line.slice(6)
      }
      if (!data) continue
      try { yield { event: ev, data: JSON.parse(data) } }
      catch { yield { event: ev, data: { raw: data } } }
    }
  }
}

/**
 * Agent V3 手动触发（前端按钮用）
 */
export function agentV3Trigger(level, query = null) {
  return request({
    url: `/agent/v3/trigger?level=${level}${query ? `&query=${encodeURIComponent(query)}` : ''}`,
    method: 'post',
    timeout: 30000
  })
}

/**
 * Agent V3 sessions 列表
 */
export function agentV3ListSessions(params = {}) {
  return request({
    url: '/agent/v3/sessions',
    method: 'get',
    params
  })
}

/**
 * Agent V3 会话详情
 */
export function agentV3GetSession(sessionId) {
  return request({
    url: `/agent/v3/sessions/${sessionId}`,
    method: 'get'
  })
}

/**
 * Agent V3 分组历史（大 → 中 → 小）
 */
export function agentV3Grouped() {
  return request({
    url: '/agent/v3/grouped',
    method: 'get'
  })
}

/**
 * Agent V3 日报列表
 */
export function agentV3ListReports(params = {}) {
  return request({
    url: '/agent/v3/reports',
    method: 'get',
    params
  })
}

/**
 * Agent V3 日报内容预览（返回 .md 文本）
 */
export function agentV3PreviewReport(reportId) {
  return request({
    url: `/agent/v3/reports/${reportId}/preview`,
    method: 'get'
  })
}

/**
 * Agent V3 删除日报
 */
export function agentV3DeleteReport(reportId) {
  return request({
    url: `/agent/v3/reports/${reportId}`,
    method: 'delete'
  })
}

/**
 * Agent V3 日报下载（直接返回 blob URL）
 */
export async function agentV3DownloadReport(reportId, fileName) {
  const res = await fetch(`/api/v1/agent/v3/reports/${reportId}/download`, {
    headers: { 'Authorization': localStorage.getItem('token') || '' }
  })
  if (!res.ok) throw new Error('download failed')
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = fileName || `${reportId}.md`
  document.body.appendChild(a)
  a.click()
  setTimeout(() => {
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }, 100)
}

/**
 * Agent V3 调度器状态（顶部状态指示器用）
 *
 * 返回:
 *   - started: boolean
 *   - cron_specs: { big, medium, small, cleanup }
 *   - next_runs: { big, medium, small, cleanup } ISO 时间
 *   - next_runs_in_sec: { big, medium, small, cleanup } 还有多久（秒）
 *   - running_tasks: number
 *   - active_session_count: number
 *   - now_local: ISO
 */
export function agentV3SchedulerStatus() {
  return request({
    url: '/agent/v3/scheduler/status',
    method: 'get'
  })
}

/**
 * Agent V3 工具调用审批
 * @param {string} approvalToken - waiting_approval 事件中的 approval_token
 * @param {boolean} approved - true=允许，false=拒绝
 */
export function agentV3Approve(approvalToken, approved) {
  return request({
    url: '/agent/v3/approve',
    method: 'post',
    params: { approval_token: approvalToken, approved }
  })
}

/**
 * 命令历史（device_commands 表）
 */
export function getCommandHistory(params = {}) {
  return request({
    url: '/devices/commands/history',
    method: 'get',
    params
  })
}
