import { defineStore } from 'pinia'

export const StreamStatus = {
  IDLE: 'idle',
  CONNECTING: 'connecting',
  PLAYING: 'playing',
  PAUSED: 'paused',
  ERROR: 'error',
  OFFLINE: 'offline'
}

export const ErrorType = {
  NETWORK_ERROR: 'network_error',
  MEDIA_ERROR: 'media_error',
  TIMEOUT_ERROR: 'timeout_error',
  UNKNOWN_ERROR: 'unknown_error'
}

const RETRY_CONFIG = {
  [ErrorType.NETWORK_ERROR]: {
    maxAttempts: 5,
    baseDelay: 2000,
    backoffMultiplier: 1.5,
    maxDelay: 30000
  },
  [ErrorType.MEDIA_ERROR]: {
    maxAttempts: 3,
    baseDelay: 1000,
    shouldReload: true
  },
  [ErrorType.TIMEOUT_ERROR]: {
    maxAttempts: 3,
    baseDelay: 3000,
    backoffMultiplier: 2,
    maxDelay: 15000
  }
}

export const useVideoStore = defineStore('video', {
  state: () => ({
    config: {
      maxConcurrent: 4,
      preferWebRTC: false,
      adaptiveQuality: true,
      enableWorker: true,
      autoCleanup: true,
      cleanupInterval: 30000,
      idleTimeout: 60000
    },

    streams: {},

    // 共享流管理：同一个 URL 只创建一份 HLS 实例
    // sharedStreams[url] = { hls, viewers: Map<cameraId, element> }
    sharedStreams: {},

    stats: {
      totalPlays: 0,
      totalErrors: 0,
      totalBandwidth: 0,
      avgLatency: 0,
      lastUpdate: null
    },

    playerPool: {
      maxSize: 4,
      available: [],
      inUse: new Set()
    },

    eventListeners: new Map()
  }),

  getters: {
    getStream: (state) => (cameraId) => {
      return state.streams[cameraId] || null
    },

    getStreamStatus: (state) => (cameraId) => {
      return state.streams[cameraId]?.status || StreamStatus.OFFLINE
    },

    getPlayingCount: (state) => {
      return Object.values(state.streams).filter(s => s.status === StreamStatus.PLAYING).length
    },

    getAllStreams: (state) => {
      return Object.values(state.streams)
    },

    getErrorStreams: (state) => {
      return Object.values(state.streams).filter(s => s.status === StreamStatus.ERROR)
    },

    isPoolAvailable: (state) => (streamId) => {
      return state.playerPool.available.some(p => p.streamId === streamId)
    }
  },

  actions: {
    registerStream(cameraId, config = {}) {
      if (this.streams[cameraId]) {
        return this.streams[cameraId]
      }

      this.streams[cameraId] = {
        id: cameraId,
        name: config.name || cameraId,
        status: StreamStatus.IDLE,
        hlsInstance: null,
        element: null,
        url: null,
        sourceType: config.sourceType || 'rtsp',
        quality: config.quality || 'auto',
        errorCount: 0,
        retryCount: 0,
        lastError: null,
        lastErrorType: null,
        lastUpdate: Date.now(),
        createdAt: Date.now(),
        stats: {
          speed: 0,
          bitrate: 0,
          droppedFrames: 0,
          bufferHealth: 100
        }
      }

      this.emit('stream:registered', { cameraId, stream: this.streams[cameraId] })
      return this.streams[cameraId]
    },

    unregisterStream(cameraId) {
      if (this.streams[cameraId]) {
        this.emit('stream:unregistered', { cameraId })
        delete this.streams[cameraId]
      }
    },

    updateStatus(cameraId, status, error = null) {
      const stream = this.streams[cameraId]
      if (!stream) return

      const oldStatus = stream.status
      stream.status = status
      stream.lastUpdate = Date.now()

      if (error) {
        stream.lastError = error.message
        stream.lastErrorType = error.type
        stream.errorCount++
        this.stats.totalErrors++
      }

      if (oldStatus === StreamStatus.PLAYING && status !== StreamStatus.PLAYING) {
        this.emit('stream:stopped', { cameraId, stream })
      } else if (oldStatus !== StreamStatus.PLAYING && status === StreamStatus.PLAYING) {
        this.stats.totalPlays++
        this.emit('stream:playing', { cameraId, stream })
      }

      this.emit('stream:statusChanged', { cameraId, oldStatus, newStatus: status })
    },

    updateStats(cameraId, stats) {
      const stream = this.streams[cameraId]
      if (!stream) return

      stream.stats = { ...stream.stats, ...stats }
      this.stats.totalBandwidth = Object.values(this.streams)
        .reduce((sum, s) => sum + (s.stats?.speed || 0), 0)
      this.stats.lastUpdate = Date.now()
    },

    setStreamElement(cameraId, element) {
      const stream = this.streams[cameraId]
      if (stream) {
        stream.element = element
      }
    },

    setHlsInstance(cameraId, hlsInstance) {
      const stream = this.streams[cameraId]
      if (stream) {
        stream.hlsInstance = hlsInstance
      }
    },

    setStreamUrl(cameraId, url) {
      const stream = this.streams[cameraId]
      if (stream) {
        stream.url = url
      }
    },

    async retryStream(cameraId) {
      const stream = this.streams[cameraId]
      if (!stream) return false

      const errorType = stream.lastErrorType || ErrorType.NETWORK_ERROR
      const config = RETRY_CONFIG[errorType] || RETRY_CONFIG[ErrorType.NETWORK_ERROR]

      if (stream.retryCount >= config.maxAttempts) {
        this.emit('stream:maxRetryExceeded', { cameraId, stream })
        return false
      }

      stream.retryCount++
      const delay = Math.min(
        config.baseDelay * Math.pow(config.backoffMultiplier || 1, stream.retryCount - 1),
        config.maxDelay || Infinity
      )

      this.emit('stream:retrying', { cameraId, attempt: stream.retryCount, delay })

      await new Promise(resolve => setTimeout(resolve, delay))

      this.emit('stream:retry', { cameraId, attempt: stream.retryCount })
      return true
    },

    resetRetryCount(cameraId) {
      const stream = this.streams[cameraId]
      if (stream) {
        stream.retryCount = 0
      }
    },

    clearError(cameraId) {
      const stream = this.streams[cameraId]
      if (stream) {
        stream.lastError = null
        stream.lastErrorType = null
        stream.errorCount = 0
      }
    },

    getAdaptiveConfig(cameraId) {
      const stream = this.streams[cameraId]
      const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection

      const isMobile = /iPhone|iPad|iPod|Android/i.test(navigator.userAgent)
      const isSlowNetwork = connection?.effectiveType === '2g' || connection?.effectiveType === 'slow-2g'
      const isLowBandwidth = connection?.effectiveType === '3g' || isSlowNetwork
      const saveData = connection?.saveData || false

      let maxBufferLength = 30
      let maxBufferSize = 200 * 1024 * 1024
      let enableWorker = true
      let autoCleanup = true
      let startLevel = -1

      if (isMobile || isLowBandwidth) {
        maxBufferLength = 10
        maxBufferSize = 50 * 1024 * 1024
        enableWorker = !isMobile
        startLevel = 0
      }

      if (saveData || isSlowNetwork) {
        maxBufferLength = 5
        maxBufferSize = 20 * 1024 * 1024
        startLevel = 0
      }

      return {
        enableWorker: this.config.enableWorker && enableWorker,
        liveDurationInfinity: true,
        maxBufferLength,
        maxMaxBufferLength: maxBufferLength * 2,
        maxBufferSize,
        maxBufferHole: 0.5,
        fragLoadingMaxRetry: 6,
        manifestLoadingMaxRetry: 6,
        startLevel,
        autoCleanupSourceBuffer: autoCleanup,
        autoCleanupMaxBackwardDuration: 3,
        autoCleanupMinBackwardDuration: 2,
        ...(stream?.quality && stream.quality !== 'auto'
          ? { startLevel: stream.quality === 'low' ? 0 : stream.quality === 'medium' ? 1 : -1 }
          : {})
      }
    },

    acquirePoolPlayer() {
      if (this.playerPool.available.length > 0) {
        const player = this.playerPool.available.pop()
        this.playerPool.inUse.add(player.id)
        return player
      }
      if (this.playerPool.inUse.size < this.playerPool.maxSize) {
        const player = {
          id: `player_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`,
          streamId: null,
          createdAt: Date.now(),
          lastAccess: Date.now()
        }
        this.playerPool.inUse.add(player.id)
        return player
      }
      return null
    },

    releasePoolPlayer(playerId) {
      const player = Array.from(this.playerPool.inUse).find(id => id === playerId)
      if (player) {
        this.playerPool.inUse.delete(playerId)
        if (this.playerPool.available.length < this.playerPool.maxSize) {
          this.playerPool.available.push({ id: playerId, lastAccess: Date.now() })
        }
      }
    },

    on(event, callback) {
      if (!this.eventListeners.has(event)) {
        this.eventListeners.set(event, [])
      }
      this.eventListeners.get(event).push(callback)
    },

    off(event, callback) {
      if (this.eventListeners.has(event)) {
        const callbacks = this.eventListeners.get(event)
        const index = callbacks.indexOf(callback)
        if (index > -1) {
          callbacks.splice(index, 1)
        }
      }
    },

    emit(event, data) {
      if (this.eventListeners.has(event)) {
        this.eventListeners.get(event).forEach(callback => {
          try {
            callback(data)
          } catch (e) {
            console.error(`Error in event listener for ${event}:`, e)
          }
        })
      }
    },

    updateConfig(newConfig) {
      this.config = { ...this.config, ...newConfig }
    },

    cleanup() {
      const now = Date.now()
      const idleTimeout = this.config.idleTimeout

      Object.keys(this.streams).forEach(cameraId => {
        const stream = this.streams[cameraId]
        if (
          stream.status !== StreamStatus.PLAYING &&
          now - stream.lastUpdate > idleTimeout
        ) {
          if (stream.hlsInstance) {
            stream.hlsInstance.destroy()
          }
          this.unregisterStream(cameraId)
        }
      })
    },

    startCleanupTimer() {
      setInterval(() => {
        if (this.config.autoCleanup) {
          this.cleanup()
        }
      }, this.config.cleanupInterval)
    },

    getStreamSummary() {
      const streams = Object.values(this.streams)
      return {
        total: streams.length,
        playing: streams.filter(s => s.status === StreamStatus.PLAYING).length,
        connecting: streams.filter(s => s.status === StreamStatus.CONNECTING).length,
        error: streams.filter(s => s.status === StreamStatus.ERROR).length,
        idle: streams.filter(s => s.status === StreamStatus.IDLE).length
      }
    },

    // ========== 共享流管理 ==========

    /**
     * 获取或创建共享 HLS 实例
     * @param {string} url - 流地址
     * @param {object} options - 配置选项
     * @returns {object} 共享流对象
     */
    getOrCreateSharedStream(url, options = {}) {
      if (!url) return null

      if (this.sharedStreams[url]) {
        // 已存在，增加引用计数
        this.sharedStreams[url].refCount++
        console.log(`[共享流] 复用已有流: ${url}, 引用数: ${this.sharedStreams[url].refCount}`)
        return this.sharedStreams[url]
      }

      // 创建新实例
      console.log(`[共享流] 创建新流: ${url}`)
      const shared = {
        url,
        hls: null,
        viewers: new Map(), // cameraId -> element
        refCount: 1,
        status: StreamStatus.CONNECTING,
        error: null,
        attachQueue: [], // attach 操作队列
        isAttaching: false // 是否正在 attach
      }

      this.sharedStreams[url] = shared
      return shared
    },

    /**
     * 注册视频元素到共享流
     * @returns {Promise} attach 操作完成
     */
    attachToSharedStream(url, cameraId, element) {
      const shared = this.sharedStreams[url]
      if (!shared) {
        console.warn(`[共享流] 未找到流: ${url}`)
        return Promise.resolve(false)
      }

      shared.viewers.set(cameraId, element)
      console.log(`[共享流] 附加观看者: ${cameraId}, 当前观看数: ${shared.viewers.size}`)

      // 如果 HLS 已 attach 过这个元素，直接返回
      if (shared.hls?.media === element) {
        console.log(`[共享流] 元素已 attached: ${cameraId}`)
        return Promise.resolve(true)
      }

      // 如果 HLS 还没有 attach 过任何媒体，直接 attach
      if (!shared.hls?.media) {
        console.log(`[共享流] 直接 attach: ${cameraId}`)
        return Promise.resolve(true)
      }

      // 如果 HLS 已 attach 其他媒体，加入队列等待
      return new Promise((resolve) => {
        shared.attachQueue.push({ cameraId, element, resolve })
        this.processAttachQueue(url)
      })
    },

    /**
     * 处理 attach 队列
     */
    processAttachQueue(url) {
      const shared = this.sharedStreams[url]
      if (!shared || shared.isAttaching || shared.attachQueue.length === 0) {
        return
      }

      // 如果 HLS 已经有 attached 媒体，不再处理队列（使用同一个 HLS）
      if (shared.hls?.media) {
        // 清空队列，因为所有观众共用一个视频源
        shared.attachQueue.forEach(item => item.resolve(true))
        shared.attachQueue = []
        return
      }

      const next = shared.attachQueue.shift()
      if (!next) return

      shared.isAttaching = true
      console.log(`[共享流] 队列 attach: ${next.cameraId}`)

      try {
        shared.hls.attachMedia(next.element)
        next.resolve(true)
      } catch (e) {
        console.error(`[共享流] attach 失败: ${next.cameraId}`, e)
        next.resolve(false)
      } finally {
        shared.isAttaching = false
        this.processAttachQueue(url)
      }
    },

    /**
     * 从共享流分离视频元素
     */
    detachFromSharedStream(url, cameraId) {
      const shared = this.sharedStreams[url]
      if (!shared) return false

      shared.viewers.delete(cameraId)
      console.log(`[共享流] 分离观看者: ${cameraId}, 剩余: ${shared.viewers.size}`)

      // 如果没有观看者了，清理共享流
      if (shared.viewers.size === 0) {
        console.log(`[共享流] 无人观看，销毁流: ${url}`)
        if (shared.hls) {
          shared.hls.destroy()
        }
        delete this.sharedStreams[url]
      }
      return true
    },

    /**
     * 获取共享流
     */
    getSharedStream(url) {
      return this.sharedStreams[url] || null
    },

    /**
     * 获取观看某流的观看者数量
     */
    getViewerCount(url) {
      return this.sharedStreams[url]?.viewers.size || 0
    }
  }
})

export default useVideoStore
