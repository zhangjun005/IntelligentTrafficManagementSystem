<template>
  <div class="live-stream-player">
    <video
      ref="videoRef"
      class="live-stream-player__video"
      muted
      autoplay
      playsinline
      @playing="handlePlaying"
    ></video>
    <div v-if="showOverlay" class="live-stream-player__overlay">
      <div class="overlay-content">
        <el-icon class="is-loading" v-if="status === STREAM_PROTOCOL_STATUS.CONNECTING_WEBRTC || status === STREAM_PROTOCOL_STATUS.FALLBACK_HLS" :size="32"><Loading /></el-icon>
        <el-icon v-else :size="32"><Warning /></el-icon>
        <span>{{ overlayText }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Loading } from '@element-plus/icons-vue'
import Hls from 'hls.js'
import { createWebRtcSession, destroyPlaybackSession, STREAM_PROTOCOL_STATUS } from '@/utils/videoPlayback'

const props = defineProps({
  playback: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['status-change', 'error'])

const videoRef = ref(null)
const status = ref(STREAM_PROTOCOL_STATUS.IDLE)
const currentSession = ref(null)
const hlsInstance = ref(null)

const overlayText = computed(() => {
  switch (status.value) {
    case STREAM_PROTOCOL_STATUS.CONNECTING_WEBRTC:
      return '正在连接 WebRTC...'
    case STREAM_PROTOCOL_STATUS.FALLBACK_HLS:
      return 'WebRTC 失败，正在回退 HLS...'
    case STREAM_PROTOCOL_STATUS.ERROR:
      return '直播播放失败'
    default:
      return ''
  }
})

const showOverlay = computed(() => {
  return [
    STREAM_PROTOCOL_STATUS.CONNECTING_WEBRTC,
    STREAM_PROTOCOL_STATUS.FALLBACK_HLS,
    STREAM_PROTOCOL_STATUS.ERROR,
  ].includes(status.value)
})

const hasPlayback = computed(() => {
  return props.playback && (
    props.playback?.protocols?.webrtc?.enabled ||
    props.playback?.protocols?.hls?.enabled
  )
})

const emitStatus = (nextStatus, extra = {}) => {
  status.value = nextStatus
  console.log('[LiveStreamPlayer] status change', {
    status: nextStatus,
    ...extra
  })
  emit('status-change', { status: nextStatus, ...extra })
}

const destroyHls = () => {
  if (hlsInstance.value) {
    hlsInstance.value.destroy()
    hlsInstance.value = null
  }
}

const cleanup = () => {
  console.log('[LiveStreamPlayer] cleanup current session')
  destroyHls()
  destroyPlaybackSession(currentSession.value, videoRef.value)
  currentSession.value = null
}

defineExpose({
  reset() {
    cleanup()
    status.value = STREAM_PROTOCOL_STATUS.IDLE
    const video = videoRef.value
    if (video) {
      try { video.pause() } catch (_) {}
      video.removeAttribute('src')
      video.load()
    }
  }
})

const playWithHls = async (url) => {
  const video = videoRef.value
  if (!video || !url) {
    throw new Error('缺少 HLS 播放地址')
  }

  console.log('[LiveStreamPlayer] playWithHls start', { url })

  destroyHls()

  if (Hls.isSupported()) {
    const hls = new Hls({
      enableWorker: true,
      liveDurationInfinity: true,
      maxBufferLength: 10,
      maxMaxBufferLength: 20,
      fragLoadingMaxRetry: 4,
      manifestLoadingMaxRetry: 4,
      autoCleanupSourceBuffer: true,
    })

    hlsInstance.value = hls
    hls.loadSource(url)
    hls.attachMedia(video)

    await new Promise((resolve, reject) => {
      const onParsed = () => {
        hls.off(Hls.Events.MANIFEST_PARSED, onParsed)
        hls.off(Hls.Events.ERROR, onError)
        console.log('[LiveStreamPlayer] HLS manifest parsed')
        resolve()
      }
      const onError = (_, data) => {
        if (!data?.fatal) return
        hls.off(Hls.Events.MANIFEST_PARSED, onParsed)
        hls.off(Hls.Events.ERROR, onError)
        console.error('[LiveStreamPlayer] HLS fatal error', data)
        reject(new Error(data.details || 'HLS 播放失败'))
      }
      hls.on(Hls.Events.MANIFEST_PARSED, onParsed)
      hls.on(Hls.Events.ERROR, onError)
    })

    await video.play().catch(() => {})
    emitStatus(STREAM_PROTOCOL_STATUS.PLAYING_HLS, { protocol: 'hls' })
    return
  }

  if (video.canPlayType('application/vnd.apple.mpegurl')) {
    video.src = url
    await video.play().catch(() => {})
    emitStatus(STREAM_PROTOCOL_STATUS.PLAYING_HLS, { protocol: 'hls' })
    return
  }

  throw new Error('当前浏览器不支持 HLS')
}

const startPlayback = async () => {
  cleanup()

  const video = videoRef.value
  const playback = props.playback
  if (!video || !playback) {
    console.warn('[LiveStreamPlayer] startPlayback aborted', {
      hasVideo: Boolean(video),
      hasPlayback: Boolean(playback)
    })
    emitStatus(STREAM_PROTOCOL_STATUS.IDLE)
    return
  }

  const webrtcUrl = playback?.protocols?.webrtc?.enabled ? playback.protocols.webrtc.url : ''
  const hlsUrl = playback?.protocols?.hls?.enabled ? playback.protocols.hls.url : ''

  console.log('[LiveStreamPlayer] startPlayback', {
    preferredProtocol: playback?.preferred_protocol,
    webrtcUrl,
    hlsUrl,
    mode: playback?.mode
  })

  if (webrtcUrl) {
    try {
      emitStatus(STREAM_PROTOCOL_STATUS.CONNECTING_WEBRTC, { protocol: 'webrtc' })
      currentSession.value = await createWebRtcSession(video, webrtcUrl)
      emitStatus(STREAM_PROTOCOL_STATUS.PLAYING_WEBRTC, { protocol: 'webrtc' })
      return
    } catch (error) {
      cleanup()
      if (!hlsUrl) {
        emitStatus(STREAM_PROTOCOL_STATUS.ERROR, { protocol: 'webrtc', error: error.message })
        emit('error', error)
        return
      }
      emitStatus(STREAM_PROTOCOL_STATUS.FALLBACK_HLS, {
        protocol: 'hls',
        webrtcError: error.message
      })
    }
  }

  if (hlsUrl) {
    try {
      await playWithHls(hlsUrl)
      return
    } catch (error) {
      cleanup()
      emitStatus(STREAM_PROTOCOL_STATUS.ERROR, { error: error.message })
      emit('error', error)
      return
    }
  }

  emitStatus(STREAM_PROTOCOL_STATUS.ERROR, { error: '无可用直播协议' })
  emit('error', new Error('无可用直播协议'))
}

const handlePlaying = () => {
  if (status.value === STREAM_PROTOCOL_STATUS.CONNECTING_WEBRTC) {
    emitStatus(STREAM_PROTOCOL_STATUS.PLAYING_WEBRTC, { protocol: 'webrtc' })
  }
}

watch(
  () => props.playback,
  () => {
    startPlayback()
  },
  { immediate: true, deep: true }
)

onBeforeUnmount(() => {
  cleanup()
})
</script>

<style scoped>
.live-stream-player {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  background: #000;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.live-stream-player__video {
  max-width: 100%;
  max-height: 100%;
  width: auto;
  height: auto;
  object-fit: contain;
  background: #000;
  aspect-ratio: 16 / 9;
}

.live-stream-player__overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.7);
  color: #fff;
}

.overlay-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  font-size: 14px;
}

.overlay-content .el-icon {
  color: #409EFF;
}

.is-loading {
  animation: rotate 1s linear infinite;
}

@keyframes rotate {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
