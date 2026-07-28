/**
 * useAgentAI - AI助手Composable钩子
 * 用于在各页面中集成AI功能
 */

import { ref, computed, watch } from 'vue'
import { agentQuery, initAgentSession, getAvailableTools } from '@/api/agent'

// 全局会话状态
const globalSessionId = ref(null)
const globalMessages = ref([])
const isInitialized = ref(false)

export function useAgentAI(options = {}) {
  const {
    autoInit = true,
    maxHistory = 20,
    onMessage = null,
    onError = null
  } = options

  // 状态
  const loading = ref(false)
  const error = ref(null)
  const findings = ref([])
  const suggestions = ref([])
  const conversationHistory = ref([])

  // 初始化会话
  async function initialize() {
    if (isInitialized.value && globalSessionId.value) {
      return globalSessionId.value
    }

    try {
      const res = await initAgentSession()
      globalSessionId.value = res.session_id
      isInitialized.value = true
      return res.session_id
    } catch (err) {
      error.value = err
      onError?.(err)
      throw err
    }
  }

  // 发送查询
  async function query(userMessage, context = null) {
    loading.value = true
    error.value = null

    try {
      // 确保会话已初始化
      if (!globalSessionId.value) {
        await initialize()
      }

      // 添加用户消息到历史
      conversationHistory.value.push({
        role: 'user',
        content: userMessage,
        timestamp: Date.now()
      })

      // 限制历史长度
      if (conversationHistory.value.length > maxHistory) {
        conversationHistory.value = conversationHistory.value.slice(-maxHistory)
      }

      // 构建带上下文的查询
      let finalQuery = userMessage
      if (context) {
        finalQuery = `[页面: ${context.pageName || '未知'}] ${userMessage}`
        if (context.data) {
          finalQuery += `\n上下文数据: ${JSON.stringify(context.data)}`
        }
      }

      // 调用API
      const response = await agentQuery(finalQuery, globalSessionId.value, false, 5)

      // 添加助手回复到历史
      conversationHistory.value.push({
        role: 'assistant',
        content: response.answer,
        timestamp: Date.now(),
        data: response.data_summary
      })

      // 更新发现和建议
      if (response.data_summary?.key_findings) {
        findings.value = response.data_summary.key_findings
      }
      if (response.options) {
        suggestions.value = response.options
      }

      // 回调
      onMessage?.(response)

      return response

    } catch (err) {
      error.value = err
      onError?.(err)
      throw err
    } finally {
      loading.value = false
    }
  }

  // 清空对话
  function clearHistory() {
    conversationHistory.value = []
    findings.value = []
    suggestions.value = []
  }

  // 上下文感知分析
  async function analyzePageContext(pageName, pageData) {
    const promptTemplates = {
      dashboard: '分析当前仪表盘数据，识别异常和优化建议',
      signal: '分析当前信号控制状态，给出优化建议',
      traffic: '分析当前交通流量数据，识别拥堵模式',
      live: '分析当前监控画面，识别异常情况'
    }

    const prompt = promptTemplates[pageName] || '分析当前数据'
    return await query(prompt, { pageName, data: pageData })
  }

  // 页面特定的快捷查询
  const quickQueries = {
    dashboard: [
      { label: '异常检测', query: '检测当前数据中的异常' },
      { label: '趋势分析', query: '分析近期趋势' },
      { label: '优化建议', query: '给出优化建议' }
    ],
    signal: [
      { label: '配时优化', query: '分析信号配时，给出优化建议' },
      { label: '拥堵预警', query: '预测可能出现的拥堵' },
      { label: '方案对比', query: '对比不同配时方案' }
    ],
    traffic: [
      { label: '拥堵分析', query: '分析当前拥堵情况' },
      { label: '流量预测', query: '预测未来流量' },
      { label: '事故影响', query: '评估事故影响范围' }
    ],
    live: [
      { label: '异常检测', query: '检测视频中的异常' },
      { label: '安全评估', query: '评估当前安全状况' },
      { label: '行为分析', query: '分析车辆行为' }
    ]
  }

  // 获取当前页面的快捷操作
  function getQuickActions(pageName) {
    return quickQueries[pageName] || []
  }

  // 计算属性
  const hasFindings = computed(() => findings.value.length > 0)
  const hasHistory = computed(() => conversationHistory.value.length > 0)
  const lastResponse = computed(() => {
    const history = conversationHistory.value.filter(m => m.role === 'assistant')
    return history[history.length - 1] || null
  })

  // 自动初始化
  if (autoInit) {
    initialize().catch(console.error)
  }

  return {
    // 状态
    loading,
    error,
    findings,
    suggestions,
    conversationHistory,
    hasFindings,
    hasHistory,
    lastResponse,
    isInitialized,

    // 方法
    initialize,
    query,
    clearHistory,
    analyzePageContext,
    getQuickActions
  }
}

// 页面上下文工厂函数
export function createPageContext(pageName, pageData = {}) {
  return {
    pageName,
    data: pageData,
    timestamp: Date.now()
  }
}

// 全局状态管理
export function useGlobalAIState() {
  return {
    sessionId: globalSessionId,
    messages: globalMessages,
    isInitialized
  }
}
