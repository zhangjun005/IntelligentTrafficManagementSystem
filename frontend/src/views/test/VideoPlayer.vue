<template>
  <div :class="['video-player-container', { small: small, fullscreen: fullscreen }]">
    <div class="video-wrapper">
      <video
        ref="videoElement"
        controls
        muted
        autoplay
        playsinline
      ></video>

      <!-- 加载动画 -->
      <div v-if="localStatus === 'connecting'" class="loading-overlay">
        <div class="spinner"></div>
        <span>正在连接...</span>
        <span v-if="retryCount > 0" class="retry-info">重试 {{ retryCount }}/{{ maxRetryAttempts }}</span>
      </div>

      <!-- 错误提示 -->
      <div v-if="localStatus === 'error'" class="error-overlay">
        <svg viewBox="0 0 24 24" width="48" height="48">
          <path fill="currentColor" d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/>
        </svg>
        <span>{{ errorMessage }}</span>
        <div class="error-actions">
          <button @click="manualReconnect" class="btn-reconnect">重连</button>
          <button v-if="hasBackup" @click="switchToBackup" class="btn-backup">切换备用源</button>
        </div>
      </div>

      <!-- 摄像头信息 -->
      <div v-if="!small && !fullscreen" class="camera-info-bar">
        <span class="camera-id">{{ cameraId }}</span>
        <span v-if="stats.speed" class="stats">{{ stats.speed }} kb/s</span>
        <span v-if="showQuality" class="quality-badge" :class="qualityClass">{{ qualityLabel }}</span>
      </div>

      <!-- 带宽指示器 -->
      <div v-if="showBandwidth && bandwidthInfo" class="bandwidth-indicator">
        <span class="bw-dot" :class="bandwidthInfo.class"></span>
        <span class="bw-label">{{ bandwidthInfo.label }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useVideoStore, StreamStatus, ErrorType, RETRY_CONFIG } from '@/stores/videoStore'
import flvjs from 'flv.js'

const props = defineProps({
  wsUrl: {
    type: String,
    required: true
  },
  cameraId: {
    type: String,
    default: 'unknown'
  },
  small: {
    type: Boolean,
    default: false
  },
  fullscreen: {
    type: Boolean,
    default: false
  },
  showQuality: {
    type: Boolean,
    default: true
  },
  showBandwidth: {
    type: Boolean,
    default: false
  },
  backupUrl: {
    type: String,
    default: null
  }
})

const emit = defineEmits(['status-change', 'error', 'retry', 'quality-change'])

const videoStore = useVideoStore()

const videoElement = ref(null)
const localStatus = ref('offline')
const errorMessage = ref('')
const stats = ref({ speed: 0, bitrate: 0, droppedFrames: 0 })
const qualityLevel = ref(-1)

let flvPlayer = null
let reconnectTimer = null
let statsTimer = null
let healthCheckTimer = null
let retryCount = 0
const maxRetryAttempts = 5

const hasBackup = computed(() => !!props.backupUrl)

const qualityClass = computed(() => {
  const level = qualityLevel.value
  if (level <= 0) return 'low'
  if (level === 1) return 'medium'
  return 'high'
})

const qualityLabel = computed(() => {
  const level = qualityLevel.value
  if (level < 0) return '自动'
  return `${level}p`
})

const bandwidthInfo = computed(() => {
  const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection
  if (!connection) return null

  const effectiveType = connection.effectiveType
  const classes = {
    'slow-2g': 'critical',
    '2g': 'critical',
    '3g': 'low',
    '4g': 'good'
  }

  return {
    class: classes[effectiveType] || 'unknown',
    label: {
      'slow-2g': '极慢',
      '2g': '慢',
      '3g': '一般',
      '4g': '良好'
    }[effectiveType] || '未知'
  }
})

const getAdaptiveConfig = () => {
  const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection

  const isMobile = /iPhone|iPad|iPod|Android/i.test(navigator.userAgent)
  const isSlowNetwork = connection?.effectiveType === '2g' || connection?.effectiveType === 'slow-2g'
  const isLowBandwidth = connection?.effectiveType === '3g' || isSlowNetwork
  const saveData = connection?.saveData || false

  let enableWorker = true
  let stashInitialSize = 128
  let autoCleanup = true

  if (isMobile || isLowBandwidth) {
    enableWorker = false
    stashInitialSize = 256
  }

  if (saveData || isSlowNetwork) {
    stashInitialSize = 512
  }

  return {
    enableWorker,
    enableStashBuffer: !isMobile,
    stashInitialSize,
    autoCleanupSourceBuffer: autoCleanup,
    autoCleanupMaxBackwardDuration: 3,
    autoCleanupMinBackwardDuration: 2
  }
}

const initPlayer = () => {
  if (!videoElement.value) return

  destroyPlayer()

  if (!flvjs.isSupported()) {
    handleError(ErrorType.UNKNOWN_ERROR, '您的浏览器不支持 flv.js')
    return
  }

  localStatus.value = 'connecting'
  videoStore.updateStatus(props.cameraId, StreamStatus.CONNECTING)

  try {
    const config = {
      type: 'flv',
      url: props.wsUrl,
      isLive: true,
      hasAudio: false,
      hasVideo: true,
    }

    const playerConfig = {
      ...getAdaptiveConfig(),
      lazyLoad: true,
      lazyLoadMaxDuration: 3 * 60,
      lazyLoadRecoverDuration: 30,
    }

    flvPlayer = flvjs.createPlayer(config, playerConfig)
    flvPlayer.attachMediaElement(videoElement.value)

    flvPlayer.on(flvjs.Events.ERROR, (errType, errDetail) => {
      const errorType = mapErrorType(errType, errDetail)
      console.error(`[${props.cameraId}] flv.js 错误:`, errType, errDetail)
      handleError(errorType, errDetail)
    })

    flvPlayer.on(flvjs.Events.LOADING_COMPLETE, () => {
      console.log(`[${props.cameraId}] 加载完成`)
      localStatus.value = 'online'
      videoStore.updateStatus(props.cameraId, StreamStatus.PLAYING)
      emit('status-change', 'online')
      retryCount = 0
    })

    flvPlayer.on(flvjs.Events.MEDIA_INFO, (info) => {
      console.log(`[${props.cameraId}] 媒体信息:`, info)
      localStatus.value = 'online'
      videoStore.updateStatus(props.cameraId, StreamStatus.PLAYING)
      emit('status-change', 'online')
      videoStore.clearError(props.cameraId)
      retryCount = 0
    })

    flvPlayer.on(flvjs.Events.STATISTICS_INFO, (info) => {
      stats.value.speed = info.speed ? info.speed.toFixed(0) : 0
      videoStore.updateStats(props.cameraId, {
        speed: info.speed,
        bitrate: info.bitrate,
        droppedFrames: info.droppedFrames
      })

      if (info.speed) {
        emit('quality-change', {
          speed: info.speed,
          bitrate: info.bitrate,
          droppedFrames: info.droppedFrames
        })
      }
    })

    flvPlayer.on(flvjs.Events.LEVEL_SWITCHED, (event, data) => {
      qualityLevel.value = data.level
    })

    flvPlayer.load()
    videoStore.setHlsInstance(props.cameraId, flvPlayer)
    videoStore.setStreamUrl(props.cameraId, props.wsUrl)
    videoStore.setStreamElement(props.cameraId, videoElement.value)

    videoElement.value.play().catch(err => {
      console.warn(`[${props.cameraId}] 自动播放失败:`, err)
      videoElement.value.addEventListener('click', attemptPlay, { once: true })
    })

  } catch (e) {
    console.error(`[${props.cameraId}] flv.js 初始化失败:`, e)
    handleError(ErrorType.UNKNOWN_ERROR, '播放器初始化失败')
  }
}

const mapErrorType = (errType, errDetail) => {
  if (errType === flvjs.ErrorTypes.NETWORK_ERROR) {
    return ErrorType.NETWORK_ERROR
  }
  if (errType === flvjs.ErrorTypes.MEDIA_ERROR) {
    return ErrorType.MEDIA_ERROR
  }
  if (errType === flvjs.ErrorTypes.OTHER_ERROR) {
    if (errDetail === 'TimeoutError' || errDetail === 'NetworkFailure') {
      return ErrorType.TIMEOUT_ERROR
    }
  }
  return ErrorType.UNKNOWN_ERROR
}

const handleError = (errorType, errDetail) => {
  const messages = {
    [ErrorType.NETWORK_ERROR]: '网络错误，请检查网络连接',
    [ErrorType.MEDIA_ERROR]: '媒体错误，正在恢复...',
    [ErrorType.TIMEOUT_ERROR]: '连接超时，请检查网络',
    [ErrorType.UNKNOWN_ERROR]: `播放错误: ${errDetail}`
  }

  errorMessage.value = messages[errorType] || `未知错误: ${errDetail}`
  localStatus.value = 'error'
  videoStore.updateStatus(props.cameraId, StreamStatus.ERROR, { type: errorType, message: errDetail })
  emit('status-change', 'error')
  emit('error', { type: errorType, message: errDetail })

  scheduleRetry(errorType)
}

const scheduleRetry = async (errorType) => {
  const config = RETRY_CONFIG[errorType] || RETRY_CONFIG[ErrorType.NETWORK_ERROR]

  if (retryCount >= maxRetryAttempts) {
    console.log(`[${props.cameraId}] 已达到最大重试次数`)
    emit('error', { type: 'max_retry', message: '最大重试次数已超过' })
    return
  }

  retryCount++
  emit('retry', { count: retryCount, max: maxRetryAttempts, type: errorType })

  const delay = Math.min(
    config.baseDelay * Math.pow(1.5, retryCount - 1),
    config.maxDelay || 30000
  )

  console.log(`[${props.cameraId}] ${delay/1000}秒后重试 (${retryCount}/${maxRetryAttempts})`)

  if (reconnectTimer) clearTimeout(reconnectTimer)
  reconnectTimer = setTimeout(() => {
    if (config.shouldReload) {
      destroyPlayer()
    }
    initPlayer()
  }, delay)
}

const attemptPlay = async () => {
  if (videoElement.value) {
    try {
      await videoElement.value.play()
    } catch (e) {
      console.warn(`[${props.cameraId}] 点击播放失败:`, e)
    }
  }
}

const destroyPlayer = () => {
  if (flvPlayer) {
    try {
      flvPlayer.pause()
      flvPlayer.unload()
      flvPlayer.detachMediaElement()
      flvPlayer.destroy()
    } catch (e) {
      console.warn(`[${props.cameraId}] 销毁播放器时出错:`, e)
    }
    flvPlayer = null
    videoStore.setHlsInstance(props.cameraId, null)
  }

  if (videoElement.value) {
    try {
      videoElement.value.removeEventListener('click', attemptPlay)
      videoElement.value.pause()
      videoElement.value.src = ''
      videoElement.value.load()
    } catch (e) {}
  }
}

const manualReconnect = () => {
  retryCount = 0
  destroyPlayer()
  setTimeout(initPlayer, 500)
}

const switchToBackup = () => {
  if (props.backupUrl) {
    console.log(`[${props.cameraId}] 切换到备用源`)
    emit('status-change', 'switching')
    destroyPlayer()
    setTimeout(initPlayer, 500)
  }
}

const startStats = () => {
  if (statsTimer) clearInterval(statsTimer)
  statsTimer = setInterval(() => {
    if (flvPlayer && localStatus.value === 'online') {
      const info = flvPlayer.getStatisticsInfo()
      if (info) {
        stats.value.speed = info.speed ? info.speed.toFixed(0) : 0
        videoStore.updateStats(props.cameraId, {
          speed: info.speed,
          bitrate: info.bitrate,
          droppedFrames: info.droppedFrames
        })
      }
    }
  }, 1000)
}

const startHealthCheck = () => {
  if (healthCheckTimer) clearInterval(healthCheckTimer)
  healthCheckTimer = setInterval(async () => {
    if (flvPlayer && localStatus.value === 'online') {
      const info = flvPlayer.getStatisticsInfo()
      if (info && info.speed === 0) {
        console.warn(`[${props.cameraId}] 检测到无数据流，可能连接已断开`)
        handleError(ErrorType.NETWORK_ERROR, '数据流中断')
      }
    }
  }, 15000)
}

const stopAllTimers = () => {
  if (reconnectTimer) clearTimeout(reconnectTimer)
  if (statsTimer) clearInterval(statsTimer)
  if (healthCheckTimer) clearInterval(healthCheckTimer)
}

watch(() => props.wsUrl, (newUrl, oldUrl) => {
  if (newUrl && newUrl !== oldUrl) {
    console.log(`[${props.cameraId}] URL 变化: ${oldUrl} -> ${newUrl}`)
    retryCount = 0
    destroyPlayer()
    setTimeout(initPlayer, 500)
  }
})

defineExpose({
  stop: () => {
    destroyPlayer()
    stopAllTimers()
    localStatus.value = 'offline'
    videoStore.updateStatus(props.cameraId, StreamStatus.IDLE)
    emit('status-change', 'offline')
  },
  reconnect: manualReconnect,
  getPlayer: () => flvPlayer,
  getStats: () => stats.value,
  getStatus: () => localStatus.value
})

onMounted(() => {
  videoStore.registerStream(props.cameraId, { name: props.cameraId })
  initPlayer()
  startStats()
  startHealthCheck()
  videoStore.startCleanupTimer()
})

onUnmounted(() => {
  stopAllTimers()
  destroyPlayer()
  videoStore.unregisterStream(props.cameraId)
})
</script>

<style scoped>
.video-player-container {
  width: 100%;
}

.video-player-container.small .video-wrapper {
  aspect-ratio: 16 / 9;
  border-radius: 8px;
  overflow: hidden;
}

.video-player-container.fullscreen .video-wrapper {
  width: 100%;
  height: 100%;
}

.video-wrapper {
  position: relative;
  background: #000;
  border-radius: 8px;
  overflow: hidden;
}

.video-wrapper video {
  width: 100%;
  display: block;
}

.loading-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: white;
  gap: 12px;
}

.spinner {
  width: 40px;
  height: 40px;
  border: 3px solid rgba(255, 255, 255, 0.3);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

.retry-info {
  font-size: 12px;
  color: #909399;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.error-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.85);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #f56c6c;
  gap: 12px;
}

.error-overlay svg {
  opacity: 0.8;
}

.error-actions {
  display: flex;
  gap: 12px;
  margin-top: 8px;
}

.btn-reconnect,
.btn-backup {
  padding: 8px 24px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  transition: background-color 0.2s;
}

.btn-reconnect {
  background: #409eff;
  color: white;
}

.btn-reconnect:hover {
  background: #66b1ff;
}

.btn-backup {
  background: #67c23a;
  color: white;
}

.btn-backup:hover {
  background: #85ce61;
}

.camera-info-bar {
  position: absolute;
  top: 8px;
  left: 8px;
  right: 8px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 12px;
  background: rgba(0, 0, 0, 0.5);
  border-radius: 4px;
  font-size: 12px;
  color: white;
}

.camera-id {
  font-weight: 500;
}

.stats {
  color: #67c23a;
}

.quality-badge {
  padding: 2px 6px;
  border-radius: 3px;
  font-size: 10px;
  font-weight: 500;
}

.quality-badge.low {
  background: #f56c6c;
}

.quality-badge.medium {
  background: #e6a23c;
}

.quality-badge.high {
  background: #67c23a;
}

.bandwidth-indicator {
  position: absolute;
  top: 8px;
  right: 8px;
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  background: rgba(0, 0, 0, 0.6);
  border-radius: 10px;
  font-size: 10px;
  color: white;
}

.bw-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.bw-dot.critical {
  background: #f56c6c;
  animation: blink 1s infinite;
}

.bw-dot.low {
  background: #e6a23c;
}

.bw-dot.good {
  background: #67c23a;
}

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.3; }
}
</style>
