import { useVideoStore, StreamStatus } from '@/stores/videoStore'
import api from '@/utils/api'

class ControlChannel {
  constructor() {
    this.ws = null
    this.reconnectTimer = null
    this.healthCheckTimer = null
    this.listeners = new Map()
    this.reconnectAttempts = 0
    this.maxReconnectAttempts = 10
    this.baseReconnectDelay = 1000
    this.isConnected = false
    this.messageQueue = []
  }

  async connect(url = null) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      console.log('[ControlChannel] 已在连接中')
      return
    }

    const wsUrl = url || this.getWebSocketUrl()

    try {
      this.ws = new WebSocket(wsUrl)
      this.setupEventHandlers()
    } catch (error) {
      console.error('[ControlChannel] 连接失败:', error)
      this.scheduleReconnect()
    }
  }

  getWebSocketUrl() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const host = window.location.host
    return `${protocol}//${host}/ws/video/control`
  }

  setupEventHandlers() {
    this.ws.onopen = () => {
      console.log('[ControlChannel] 连接已建立')
      this.isConnected = true
      this.reconnectAttempts = 0
      this.flushMessageQueue()
      this.startHealthCheck()
      this.emit('connected', {})
    }

    this.ws.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data)
        this.handleMessage(message)
      } catch (error) {
        console.error('[ControlChannel] 解析消息失败:', error)
      }
    }

    this.ws.onerror = (error) => {
      console.error('[ControlChannel] WebSocket 错误:', error)
      this.emit('error', error)
    }

    this.ws.onclose = (event) => {
      console.log('[ControlChannel] 连接已关闭:', event.code, event.reason)
      this.isConnected = false
      this.stopHealthCheck()
      this.emit('disconnected', { code: event.code, reason: event.reason })
      this.scheduleReconnect()
    }
  }

  handleMessage(message) {
    const { type, data } = message

    switch (type) {
      case 'stream_status':
        this.handleStreamStatus(data)
        break
      case 'backend_status':
        this.handleBackendStatus(data)
        break
      case 'error_report':
        this.handleErrorReport(data)
        break
      case 'health_check':
        this.handleHealthCheck(data)
        break
      case 'bandwidth_update':
        this.handleBandwidthUpdate(data)
        break
      case 'quality_change':
        this.handleQualityChange(data)
        break
      default:
        console.log('[ControlChannel] 未知消息类型:', type, data)
    }

    this.emit('message', { type, data })
  }

  handleStreamStatus(data) {
    const videoStore = useVideoStore()

    if (data.streams && Array.isArray(data.streams)) {
      data.streams.forEach(streamData => {
        const { stream_id, status, error } = streamData
        const piniaStatus = this.mapBackendStatus(status)

        if (piniaStatus === StreamStatus.ERROR) {
          videoStore.updateStatus(stream_id, piniaStatus, {
            type: 'backend_error',
            message: error || '后端报告错误'
          })
        } else {
          videoStore.updateStatus(stream_id, piniaStatus)
        }
      })
    }

    this.emit('stream_status', data)
  }

  handleBackendStatus(data) {
    const videoStore = useVideoStore()

    if (data.available === false) {
      console.warn('[ControlChannel] 后端服务不可用:', data.message)
      this.emit('backend_unavailable', data)
    }

    this.emit('backend_status', data)
  }

  handleErrorReport(data) {
    const videoStore = useVideoStore()

    if (data.stream_id) {
      videoStore.updateStatus(data.stream_id, StreamStatus.ERROR, {
        type: data.error_type || 'unknown',
        message: data.error_message || '后端错误'
      })
    }

    this.emit('error_report', data)
  }

  handleHealthCheck(data) {
    if (data.latency) {
      this.send({ type: 'health_check_ack', data: { timestamp: Date.now() } })
    }
    this.emit('health_check', data)
  }

  handleBandwidthUpdate(data) {
    const videoStore = useVideoStore()

    if (data.stream_id) {
      videoStore.updateStats(data.stream_id, {
        speed: data.bandwidth,
        bitrate: data.bitrate
      })
    }

    this.emit('bandwidth_update', data)
  }

  handleQualityChange(data) {
    const videoStore = useVideoStore()

    if (data.stream_id) {
      videoStore.updateStats(data.stream_id, {
        qualityLevel: data.level,
        qualityLabel: data.label
      })
    }

    this.emit('quality_change', data)
  }

  mapBackendStatus(status) {
    const statusMap = {
      'active': StreamStatus.PLAYING,
      'idle': StreamStatus.IDLE,
      'connecting': StreamStatus.CONNECTING,
      'error': StreamStatus.ERROR,
      'stopped': StreamStatus.IDLE
    }
    return statusMap[status] || StreamStatus.OFFLINE
  }

  send(message) {
    const payload = JSON.stringify(message)

    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(payload)
    } else {
      this.messageQueue.push(payload)
    }
  }

  flushMessageQueue() {
    while (this.messageQueue.length > 0 && this.ws.readyState === WebSocket.OPEN) {
      const message = this.messageQueue.shift()
      this.ws.send(message)
    }
  }

  scheduleReconnect() {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.log('[ControlChannel] 达到最大重连次数')
      this.emit('max_reconnect_exceeded', {})
      return
    }

    const delay = Math.min(
      this.baseReconnectDelay * Math.pow(2, this.reconnectAttempts),
      30000
    )

    console.log(`[ControlChannel] ${delay/1000}秒后尝试重连 (${this.reconnectAttempts + 1}/${this.maxReconnectAttempts})`)

    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
    }

    this.reconnectTimer = setTimeout(() => {
      this.reconnectAttempts++
      this.connect()
    }, delay)
  }

  startHealthCheck() {
    this.healthCheckTimer = setInterval(async () => {
      await this.probeBackendStatus()
    }, 10000)
  }

  stopHealthCheck() {
    if (this.healthCheckTimer) {
      clearInterval(this.healthCheckTimer)
      this.healthCheckTimer = null
    }
  }

  async probeBackendStatus() {
    try {
      const response = await api.get('/video/streams', { timeout: 5000 })
      const streams = response?.streams || []

      streams.forEach(stream => {
        if (stream.status === 'error' || !stream.available) {
          const videoStore = useVideoStore()
          videoStore.updateStatus(stream.stream_id, StreamStatus.ERROR, {
            type: 'backend_unavailable',
            message: '后端流不可用'
          })
        }
      })

      return { available: true, streams }
    } catch (error) {
      console.warn('[ControlChannel] 后端状态探测失败:', error.message)
      return { available: false, error: error.message }
    }
  }

  async subscribeStream(streamId) {
    this.send({
      type: 'subscribe',
      data: { stream_id: streamId }
    })
  }

  async unsubscribeStream(streamId) {
    this.send({
      type: 'unsubscribe',
      data: { stream_id: streamId }
    })
  }

  reportStatus(streamId, status, stats = {}) {
    this.send({
      type: 'status_report',
      data: {
        stream_id: streamId,
        status,
        stats,
        timestamp: Date.now()
      }
    })
  }

  requestQualityChange(streamId, quality) {
    this.send({
      type: 'quality_change_request',
      data: {
        stream_id: streamId,
        quality
      }
    })
  }

  on(event, callback) {
    if (!this.listeners.has(event)) {
      this.listeners.set(event, [])
    }
    this.listeners.get(event).push(callback)
  }

  off(event, callback) {
    if (this.listeners.has(event)) {
      const callbacks = this.listeners.get(event)
      const index = callbacks.indexOf(callback)
      if (index > -1) {
        callbacks.splice(index, 1)
      }
    }
  }

  emit(event, data) {
    if (this.listeners.has(event)) {
      this.listeners.get(event).forEach(callback => {
        try {
          callback(data)
        } catch (e) {
          console.error(`[ControlChannel] 事件处理错误 ${event}:`, e)
        }
      })
    }
  }

  disconnect() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }

    this.stopHealthCheck()

    if (this.ws) {
      this.ws.close(1000, '客户端主动断开')
      this.ws = null
    }

    this.isConnected = false
    this.messageQueue = []
  }

  getStatus() {
    return {
      isConnected: this.isConnected,
      readyState: this.ws?.readyState,
      reconnectAttempts: this.reconnectAttempts,
      messageQueueLength: this.messageQueue.length
    }
  }
}

const controlChannel = new ControlChannel()

export default controlChannel

export { ControlChannel }
