<template>
  <div class="monitor-video-container" v-loading="loading">
    <!-- 全局状态栏 -->
    <div class="global-status-bar" v-if="showGlobalStatus">
      <div class="status-item">
        <span class="status-dot" :class="streamSummary.playing > 0 ? 'playing' : 'idle'"></span>
        <span>{{ streamSummary.playing }}/{{ streamSummary.total }} 播放中</span>
      </div>
      <div class="status-item" v-if="streamSummary.error > 0">
        <span class="status-dot error"></span>
        <span>{{ streamSummary.error }} 个错误</span>
      </div>
      <div class="status-item" v-if="bandwidthInfo">
        <span class="bw-label">{{ bandwidthInfo.label }}</span>
        <span class="bw-speed">{{ totalBandwidth.toFixed(0) }} kb/s</span>
      </div>
      <div class="status-item">
        <el-switch v-model="autoReconnect" active-text="自动重连" />
      </div>
    </div>

    <div class="header">
      <h2>监控画面</h2>
      <div class="header-actions">
        <el-button type="primary" @click="refreshStreams" :loading="refreshing">
          <el-icon><Refresh /></el-icon> 刷新视频流
        </el-button>
        <el-button type="success" @click="showUploadDialog = true">
          <el-icon><Upload /></el-icon> 上传视频
        </el-button>
        <el-button
          circle
          style="background-color: #c0c4cc; border-color: #c0c4cc;"
          @click="showVideoManager = true"
        >
          <el-icon style="color: #fff;"><VideoCamera /></el-icon>
        </el-button>
        <el-badge v-if="staticVideos.length > 0" :value="staticVideos.length" class="video-badge" style="position: absolute; top: -5px; right: -5px;" />
      </div>
    </div>

    <!-- 视频管理对话框 -->
    <el-dialog v-model="showVideoManager" title="静态视频库" width="800px">
      <div class="video-manager">
        <div class="manager-header">
          <el-button type="primary" @click="showUploadDialog = true">
            <el-icon><Upload /></el-icon> 上传新视频
          </el-button>
          <el-tag type="info">当前带宽: {{ totalBandwidth.toFixed(0) }} kb/s</el-tag>
        </div>

        <el-table :data="staticVideos" stripe style="width: 100%">
          <el-table-column prop="name" label="名称" width="150" />
          <el-table-column prop="filename" label="文件名" width="180" />
          <el-table-column label="分辨率" width="120">
            <template #default="{ row }">
              {{ row.width }}x{{ row.height }}
            </template>
          </el-table-column>
          <el-table-column label="时长" width="100">
            <template #default="{ row }">
              {{ row.duration ? row.duration.toFixed(1) + 's' : '-' }}
            </template>
          </el-table-column>
          <el-table-column prop="play_count" label="播放次数" width="80" />
          <el-table-column label="操作" width="150">
            <template #default="{ row }">
              <el-button type="primary" size="small" @click="playVideo(row)">
                播放
              </el-button>
              <el-button type="danger" size="small" @click="deleteVideo(row)">
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </el-dialog>

    <!-- 上传对话框 -->
    <el-dialog v-model="showUploadDialog" title="上传静态视频" width="500px">
      <el-form :model="uploadForm" label-width="100px">
        <el-form-item label="视频名称">
          <el-input v-model="uploadForm.name" placeholder="输入视频名称" />
        </el-form-item>
        <el-form-item label="视频文件">
          <el-upload
            ref="uploadRef"
            :auto-upload="false"
            :limit="1"
            :on-change="handleFileChange"
            :on-remove="handleFileRemove"
            accept="video/*,image/gif,image/webp,image/apng"
            class="video-upload"
          >
            <el-button type="primary">选择演示媒体文件</el-button>
            <template #tip>
              <div class="el-upload__tip">支持 MP4, AVI, MKV, MOV, WEBM, GIF, WEBP, APNG</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item label="标签">
          <el-input v-model="uploadForm.tags" placeholder="多个标签用逗号分隔" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="uploadForm.description" type="textarea" rows="3" placeholder="视频描述" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showUploadDialog = false">取消</el-button>
        <el-button type="primary" :loading="uploading" @click="handleUpload">
          上传
        </el-button>
      </template>
    </el-dialog>

    <!-- 批量操作工具栏 -->
    <div class="batch-toolbar" v-if="selectedCameras.length > 0">
      <span>已选择 {{ selectedCameras.length }} 个</span>
      <el-button size="small" @click="stopAllSelected">全部停止</el-button>
      <el-button size="small" type="primary" @click="retryAllSelected">重试全部</el-button>
      <el-button size="small" type="danger" @click="selectedCameras = []">取消选择</el-button>
    </div>

    <div class="video-grid">
      <div
        v-for="camera in cameras"
        :key="camera.id"
        :class="['video-card', { selected: selectedCameras.includes(camera.id) }]"
        @click="toggleCameraSelection(camera.id)"
      >
        <div class="video-header">
          <el-checkbox
            :model-value="selectedCameras.includes(camera.id)"
            @click.stop
            @change="toggleCameraSelection(camera.id)"
          />
          <span class="camera-name">{{ camera.name }}</span>
          <el-tag :type="getStreamStatus(camera.id) === 'playing' ? 'success' : getStreamStatus(camera.id) === 'error' ? 'danger' : 'info'" size="small">
            {{ getStatusLabel(camera.id) }}
          </el-tag>
        </div>

        <div class="video-content" :data-camera-id="camera.id">
          <div class="video-select-overlay" v-if="selectingCamera === camera.id">
            <div class="select-menu">
              <el-button size="small" @click.stop="handleSourceChange(camera, 'rtsp')" :disabled="!camera.rtsp_url">
                RTSP 实时流
              </el-button>
              <el-button size="small" @click.stop="handleSourceChange(camera, 'static')">
                -
              </el-button>
              <el-button size="small" @click.stop="handleSourceChange(camera, 'test')">
                测试流
              </el-button>
              <el-button size="small" type="danger" @click.stop="stopStream(camera)">
                停止
              </el-button>
            </div>
          </div>

          <!-- 直播视频播放器 -->
          <LiveStreamPlayer
            v-if="camera.livePlayback"
            :playback="camera.livePlayback"
            @status-change="payload => handleLivePlayerStatus(camera, payload)"
            @error="error => handleLivePlayerError(camera, error)"
          />

          <video
            v-else-if="camera.hlsUrl"
            :key="`hls-${camera.id}-${camera.hlsUrl}`"
            :ref="el => setVideoRef(camera.id, el)"
            :data-camera-id="camera.id"
            class="video-player"
            muted
            autoplay
            playsinline
          ></video>

          <!-- 静态演示媒体 -->
          <img
            v-else-if="camera.demoMedia?.mediaType === 'image' && camera.demoMedia?.url"
            :src="resolveMediaUrl(camera.demoMedia.url)"
            :alt="camera.name"
            class="video-player demo-image"
          />
          <canvas
            v-else-if="camera.demoMedia?.mediaType === 'video' && camera.demoMedia?.url"
            :ref="el => setStaticCanvasRef(camera.id, el)"
            :data-camera-id="camera.id"
            class="video-player static-clone-canvas"
          ></canvas>

          <!-- 无视频源 -->
          <div v-else class="video-placeholder offline">
            <i class="el-icon-video-camera"></i>
            <span>{{ camera.status === 'offline' ? '设备离线' : getStreamStatus(camera.id) === 'error' ? '播放失败' : '无视频源' }}</span>
            <span v-if="getStreamError(camera.id)" class="error-hint">{{ getStreamError(camera.id) }}</span>
          </div>

          <!-- 加载状态 -->
          <div v-if="camera.status !== 'offline' && (camera.loading || getStreamStatus(camera.id) === 'connecting')" class="loading-overlay">
            <el-icon class="is-loading"><Loading /></el-icon>
            <span>正在加载...</span>
            <span v-if="getStreamRetryCount(camera.id) > 0" class="retry-info">
              重试 {{ getStreamRetryCount(camera.id) }}/5
            </span>
          </div>

          <!-- 自定义直播控制栏 -->
          <div v-if="camera.hlsUrl || camera.demoMedia?.url" class="live-control-bar">
            <span class="live-dot"></span>
            <span>{{ getSourceLabel(camera.sourceType) }}</span>
            <span class="control-spacer"></span>
            <el-button
              size="small"
              type="text"
              style="color: #fff; padding: 0 4px;"
              @click.stop="handleSourceChange(camera, null)"
            >
              <el-icon><Setting /></el-icon>
            </el-button>
          </div>
        </div>

        <div class="video-footer">
          <div class="footer-left">
            <span class="location-info">
              {{ getLocationInfo(camera) }}
            </span>
            <span v-if="camera.codecInfo" class="codec-info">
              {{ camera.codecInfo.codec_name || '未知' }} |
              {{ camera.codecInfo.width }}x{{ camera.codecInfo.height }}
            </span>
          </div>

          <div class="footer-stats" v-if="getStreamStats(camera.id).speed">
            <span class="speed-indicator">
              {{ getStreamStats(camera.id).speed.toFixed(0) }} kb/s
            </span>
          </div>
        </div>

        <!-- 静态视频选择面板 -->
        <div v-if="camera.showStaticPanel" class="static-video-panel">
          <div class="panel-header">
            <span>选择静态视频</span>
            <el-button type="text" size="small" @click="camera.showStaticPanel = false">
              <el-icon><Close /></el-icon>
            </el-button>
          </div>

          <el-select
            v-model="camera.selectedVideoId"
            placeholder="选择视频"
            size="small"
            class="video-select"
            @change="(val) => handleStaticVideoSelect(camera, val)"
          >
            <el-option
              v-for="video in staticVideos"
              :key="video.id"
              :label="video.name"
              :value="video.id"
            >
              <span>{{ video.name }}</span>
              <span class="video-info">{{ video.width }}x{{ video.height }}</span>
            </el-option>
          </el-select>

          <div class="quality-select" v-if="camera.selectedVideoId">
            <el-radio-group v-model="camera.selectedQuality" size="small">
              <el-radio-button label="480p">480p (省流量)</el-radio-button>
              <el-radio-button label="720p">720p (高清)</el-radio-button>
            </el-radio-group>
          </div>

          <el-button
            type="primary"
            size="small"
            class="play-btn"
            :disabled="!camera.selectedVideoId"
            @click="playStaticVideo(camera)"
          >
            播放
          </el-button>
        </div>
      </div>

      <div v-if="cameras.length === 0" class="empty-state">
        <el-empty description="暂无摄像头" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Loading, Setting, VideoCamera, VideoPlay, Close, Upload } from '@element-plus/icons-vue'
import Hls from 'hls.js'
import api from '@/utils/api'
import LiveStreamPlayer from '@/components/video/LiveStreamPlayer.vue'
import { useVideoStore, StreamStatus, ErrorType } from '@/stores/videoStore'
import playerPool from '@/utils/playerPool'

const videoStore = useVideoStore()

const cameras = ref([])
const staticVideos = ref([])

const loading = ref(true)
const refreshing = ref(false)
const showUploadDialog = ref(false)
const showVideoManager = ref(false)
const uploading = ref(false)
const uploadRef = ref(null)
const showGlobalStatus = ref(true)
const autoReconnect = ref(true)
const selectingCamera = ref(null)
const selectedCameras = ref([])

const uploadForm = ref({
  name: '',
  tags: '',
  description: ''
})
const uploadFile = ref(null)

const hlsInstances = ref({})
const videoRefs = ref({})
const staticCanvasRefs = ref({})

const staticCanvasRenderers = new Map()
const sharedStaticSources = new Map()
const MAX_STATIC_RENDER_FPS = 15

const resolveCameraStreamId = (camera, sourceType = null) => {
  if (!camera) return ''

  const normalizedSourceType = sourceType || camera.sourceType || camera.video_source_type
  if (normalizedSourceType !== 'static' && camera.id) {
    return String(camera.id)
  }

  const candidates = [
    camera.streamId,
    camera.stream_id,
    camera.video_source_stream_id,
    camera.custom_stream_id,
    camera.rtsp_stream_id
  ]

  const resolved = candidates.find(value => typeof value === 'string' && value.trim())
  if (resolved?.trim()) return resolved.trim()

  if (camera.id) {
    return String(camera.id)
  }

  // 从 camera.rtsp_url 中提取 MediaMTX path 名作为最后兜底
  if (camera.rtsp_url) {
    try {
      const url = new URL(camera.rtsp_url)
      const pathSegments = url.pathname.split('/').filter(Boolean)
      if (pathSegments.length > 0) {
        return pathSegments[pathSegments.length - 1]
      }
    } catch (_) {}
  }

  return `cam_${camera.id}`
}

const streamSummary = computed(() => videoStore.getStreamSummary())

const totalBandwidth = computed(() => {
  return Object.values(videoStore.streams)
    .reduce((sum, s) => sum + (s.stats?.speed || 0), 0)
})

const bandwidthInfo = computed(() => {
  const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection
  if (!connection) return null

  const effectiveType = connection.effectiveType
  const labels = {
    'slow-2g': '极慢',
    '2g': '慢速',
    '3g': '一般',
    '4g': '良好'
  }

  return {
    label: labels[effectiveType] || '未知',
    effectiveType
  }
})

const getAdaptiveHlsConfig = () => {
  const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection

  const isMobile = /iPhone|iPad|iPod|Android/i.test(navigator.userAgent)
  const isSlowNetwork = connection?.effectiveType === '2g' || connection?.effectiveType === 'slow-2g'
  const isLowBandwidth = connection?.effectiveType === '3g' || isSlowNetwork
  const saveData = connection?.saveData || false

  let maxBufferLength = 30
  let maxBufferSize = 200 * 1024 * 1024
  let startLevel = -1

  if (isMobile || isLowBandwidth) {
    maxBufferLength = 10
    maxBufferSize = 50 * 1024 * 1024
    startLevel = 0
  }

  if (saveData || isSlowNetwork) {
    maxBufferLength = 5
    maxBufferSize = 20 * 1024 * 1024
    startLevel = 0
  }

  return {
    enableWorker: true,
    liveDurationInfinity: true,
    maxBufferLength,
    maxMaxBufferLength: maxBufferLength * 2,
    maxBufferSize,
    fragLoadingMaxRetry: 6,
    manifestLoadingMaxRetry: 6,
    startLevel,
    autoCleanupSourceBuffer: true,
    autoCleanupMaxBackwardDuration: 3,
    autoCleanupMinBackwardDuration: 2,
  }
}

const setVideoRef = (cameraId, el) => {
  if (el) {
    videoRefs.value[cameraId] = el
  } else {
    delete videoRefs.value[cameraId]
  }
}

const setStaticCanvasRef = (cameraId, el) => {
  if (el) {
    staticCanvasRefs.value[cameraId] = el
  } else {
    delete staticCanvasRefs.value[cameraId]
  }
}

const getOrCreateSharedStaticSource = (sourceKey, sourceUrl) => {
  let source = sharedStaticSources.get(sourceKey)
  if (source) return source

  const video = document.createElement('video')
  video.muted = true
  video.defaultMuted = true
  video.loop = true
  video.autoplay = true
  video.playsInline = true
  video.crossOrigin = 'anonymous'
  video.preload = 'auto'
  video.style.display = 'none'
  video.setAttribute('muted', '')
  video.setAttribute('autoplay', '')
  video.setAttribute('playsinline', '')
  video.setAttribute('webkit-playsinline', 'true')
  document.body.appendChild(video)

  source = {
    key: sourceKey,
    url: sourceUrl,
    video,
    readyPromise: null,
    frameId: null,
    lastRenderAt: 0,
    subscribers: new Map(),
    cleanup: () => {
      if (source.frameId) cancelAnimationFrame(source.frameId)
      source.subscribers.clear()
      video.pause()
      video.removeAttribute('src')
      video.load()
      video.remove()
    }
  }

  sharedStaticSources.set(sourceKey, source)
  return source
}

const ensureSharedStaticSourceReady = async (sourceKey, sourceUrl) => {
  const source = getOrCreateSharedStaticSource(sourceKey, sourceUrl)
  const resolvedSrc = resolveMediaUrl(sourceUrl)

  if (!source.readyPromise || source.url !== sourceUrl) {
    source.url = sourceUrl
    source.video.src = resolvedSrc
    source.readyPromise = (async () => {
      source.video.load()
      const readyEvent = await waitForStaticVideoReady(source.video, 15000)
      await source.video.play()
      console.log(`[共享静态源] 已就绪 ${sourceKey} (${readyEvent})`, {
        currentSrc: source.video.currentSrc,
        readyState: source.video.readyState,
        width: source.video.videoWidth,
        height: source.video.videoHeight
      })
      return source.video
    })().catch(error => {
      source.readyPromise = null
      throw error
    })
  }

  return source.readyPromise
}

const releaseSharedStaticSource = (sourceKey) => {
  const source = sharedStaticSources.get(sourceKey)
  if (!source) return
  source.cleanup()
  sharedStaticSources.delete(sourceKey)
}

const renderSharedStaticSource = (source) => {
  if (!source || source.subscribers.size === 0) {
    if (source?.frameId) cancelAnimationFrame(source.frameId)
    if (source) source.frameId = null
    return
  }

  const now = performance.now()
  const frameInterval = 1000 / MAX_STATIC_RENDER_FPS
  if (now - source.lastRenderAt >= frameInterval) {
    source.lastRenderAt = now

    source.subscribers.forEach(({ camera, canvas, context }) => {
      if (!document.body.contains(canvas)) {
        stopStaticCanvasRenderer(camera.id)
        return
      }

      if (source.video.readyState >= 2 && source.video.videoWidth > 0 && source.video.videoHeight > 0) {
        syncStaticCanvasSize(canvas, source.video)
        context.drawImage(source.video, 0, 0, canvas.width, canvas.height)
        camera.loading = false
        videoStore.clearError(camera.id)
        videoStore.updateStatus(camera.id, StreamStatus.PLAYING)
      }
    })
  }

  source.frameId = requestAnimationFrame(() => renderSharedStaticSource(source))
}

const ensureSharedStaticRenderLoop = (source) => {
  if (source.frameId) return
  source.lastRenderAt = 0
  source.frameId = requestAnimationFrame(() => renderSharedStaticSource(source))
}

const getStreamStatus = (cameraId) => {
  const stream = videoStore.streams[cameraId]
  return stream?.status || StreamStatus.IDLE
}

const getStatusLabel = (cameraId) => {
  const status = getStreamStatus(cameraId)
  const labels = {
    [StreamStatus.IDLE]: '空闲',
    [StreamStatus.CONNECTING]: '连接中',
    [StreamStatus.PLAYING]: '在线',
    [StreamStatus.PAUSED]: '暂停',
    [StreamStatus.ERROR]: '错误',
    [StreamStatus.OFFLINE]: '离线'
  }
  return labels[status] || '未知'
}

const getStreamError = (cameraId) => {
  const stream = videoStore.streams[cameraId]
  return stream?.lastError || null
}

const getStreamRetryCount = (cameraId) => {
  const stream = videoStore.streams[cameraId]
  return stream?.retryCount || 0
}

const getStreamStats = (cameraId) => {
  const stream = videoStore.streams[cameraId]
  return stream?.stats || { speed: 0, bitrate: 0, droppedFrames: 0 }
}

const toggleCameraSelection = (cameraId) => {
  const index = selectedCameras.value.indexOf(cameraId)
  if (index > -1) {
    selectedCameras.value.splice(index, 1)
  } else {
    selectedCameras.value.push(cameraId)
  }
}

const stopAllSelected = () => {
  selectedCameras.value.forEach(cameraId => {
    const camera = cameras.value.find(item => item.id === cameraId)
    if (camera) stopStream(camera)
  })
  selectedCameras.value = []
}

const retryAllSelected = () => {
  selectedCameras.value.forEach(cameraId => {
    const camera = cameras.value.find(c => c.id === cameraId)
    if (camera && camera.status === 'online') {
      handleSourceChange(camera, camera.sourceType || 'rtsp')
    }
  })
}

const fetchStaticVideos = async () => {
  try {
    const res = await api.get('/static-videos/')
    staticVideos.value = res || []
  } catch (error) {
    console.warn('获取静态视频列表失败:', error.message)
    staticVideos.value = []
  }
}

const fetchCameras = async () => {
  try {
    loading.value = true
    const res = await api.get('/cameras/')
    cameras.value = (res || []).map(cam => ({
      ...cam,
      loading: false,
      hlsUrl: null,
      demoMedia: null,
      codecInfo: null,
      streamId: resolveCameraStreamId(cam, cam.video_source_type),
      sourceType: null,
      isTestStream: false,
      showStaticPanel: false,
      selectedVideoId: '',
      selectedQuality: '480p'
    })).sort((a, b) => (a.name || '').localeCompare(b.name || '', undefined, { sensitivity: 'accent' }))

    await fetchStreamStatuses()
  } catch (error) {
    console.error('获取摄像头列表失败', error)
    ElMessage.error('获取数据失败: ' + error.message)
  } finally {
    loading.value = false
  }
}

const fetchStreamStatuses = async () => {
  try {
    const res = await api.get('/video/streams')
    const streams = res?.streams || []

    cameras.value.forEach(camera => {
      const stream = streams.find(s => s.stream_id === camera.streamId)
      if (stream) {
        camera.codecInfo = stream.codec_info || stream.codecInfo
        camera.codecName = stream.codec_name || stream.codecName
      }
    })
  } catch (error) {
    console.warn('获取流状态失败:', error.message)
  }
}

const getSourceLabel = (sourceType) => {
  const labels = {
    rtsp: 'RTSP 实时',
    static: '静态视频',
    test: '测试流'
  }
  return labels[sourceType] || '未知'
}

const resolveMediaUrl = (url) => {
  if (!url) return ''
  if (/^https?:\/\//.test(url)) return url

  const normalizedPath = url.startsWith('/') ? url : `/${url}`
  const apiBase = (api.defaults?.baseURL || '').replace(/\/+$/, '')
  const origin = window.location.origin.replace(/\/+$/, '')

  if (!apiBase) return `${origin}${normalizedPath}`
  if (/^https?:\/\//.test(apiBase)) return `${apiBase}${normalizedPath}`

  const basePath = apiBase.startsWith('/') ? apiBase : `/${apiBase}`
  const apiPrefix = basePath.endsWith('/api/v1')
    ? basePath.slice(0, -'/api/v1'.length)
    : basePath

  return `${origin}${apiPrefix}${normalizedPath}`
}

const getLocationInfo = (camera) => {
  if (camera.position) {
    if (camera.position.type === 'intersection') return '路口监控'
    if (camera.position.type === 'road_middle') return '道路监控'
  }
  return '未知位置'
}

const handleSourceChange = async (camera, command) => {
  camera.showStaticPanel = false

  if (!command) {
    selectingCamera.value = camera.id
    return
  }

  if (command === 'static') {
    camera.showStaticPanel = true
    camera.selectedVideoId = ''
    camera.selectedQuality = '480p'
    selectingCamera.value = null
    return
  }

  selectingCamera.value = null
  await switchToSource(camera, command)
}

const handleStaticVideoSelect = (camera, videoId) => {
  camera.selectedQuality = '480p'
}

const playStaticVideo = async (camera) => {
  if (!camera.selectedVideoId) {
    ElMessage.warning('请选择静态视频')
    return
  }

  camera.showStaticPanel = false
  await switchToSource(camera, 'static', camera.selectedVideoId, camera.selectedQuality)
}

const stopStream = (camera) => {
  // 统一使用 camera.id
  const cameraId = camera.id
  destroyHls(cameraId)
  stopStaticCanvasRenderer(cameraId)
  videoStore.updateStatus(cameraId, StreamStatus.IDLE)
  camera.hlsUrl = null
  camera.livePlayback = null
  camera.demoMedia = null
  camera.loading = false
}

const handleLivePlayerStatus = (camera, payload) => {
  if (!camera) return

  const nextStatus = payload?.status
  if (nextStatus === 'connecting-webrtc' || nextStatus === 'fallback-hls') {
    camera.loading = true
    videoStore.updateStatus(camera.id, StreamStatus.CONNECTING)
    return
  }

  if (nextStatus === 'playing-webrtc' || nextStatus === 'playing-hls') {
    camera.loading = false
    videoStore.clearError(camera.id)
    videoStore.updateStatus(camera.id, StreamStatus.PLAYING)
    return
  }

  if (nextStatus === 'error') {
    camera.loading = false
    videoStore.updateStatus(camera.id, StreamStatus.ERROR, {
      type: ErrorType.UNKNOWN_ERROR,
      message: payload?.error || '直播播放失败'
    })
  }
}

const handleLivePlayerError = (camera, error) => {
  if (!camera) return
  camera.loading = false
  videoStore.updateStatus(camera.id, StreamStatus.ERROR, {
    type: ErrorType.UNKNOWN_ERROR,
    message: error?.message || '直播播放失败'
  })
}

const waitForStaticVideoReady = (video, timeoutMs = 30000) => {
  if (video.readyState >= 1) return Promise.resolve('readyState')

  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      cleanup()
      reject(new Error(`静态视频等待元数据超时 readyState=${video.readyState} networkState=${video.networkState}`))
    }, timeoutMs)

    const cleanup = () => {
      clearTimeout(timer)
      video.removeEventListener('loadedmetadata', onReady)
      video.removeEventListener('loadeddata', onReady)
      video.removeEventListener('canplay', onReady)
      video.removeEventListener('error', onError)
    }

    const onReady = (event) => {
      cleanup()
      resolve(event?.type || 'event')
    }

    const onError = () => {
      cleanup()
      const mediaError = video.error
      reject(new Error(
        `静态视频触发 error 事件 src=${video.currentSrc || video.src || 'unknown'} code=${mediaError?.code || 'unknown'} readyState=${video.readyState} networkState=${video.networkState}`
      ))
    }

    video.addEventListener('loadedmetadata', onReady, { once: true })
    video.addEventListener('loadeddata', onReady, { once: true })
    video.addEventListener('canplay', onReady, { once: true })
    video.addEventListener('error', onError, { once: true })
  })
}

const syncStaticCanvasSize = (canvas, video) => {
  if (!canvas || !video) return

  const container = canvas.parentElement
  const width = Math.max(1, Math.round(container?.clientWidth || canvas.clientWidth || video.videoWidth || 854))
  const height = Math.max(1, Math.round(container?.clientHeight || canvas.clientHeight || video.videoHeight || 480))

  if (canvas.width !== width) canvas.width = width
  if (canvas.height !== height) canvas.height = height
}

const stopStaticCanvasRenderer = (cameraId) => {
  const renderer = staticCanvasRenderers.get(cameraId)
  if (!renderer) return

  if (renderer.sourceKey) {
    const source = sharedStaticSources.get(renderer.sourceKey)
    if (source) {
      source.subscribers.delete(cameraId)
      if (source.subscribers.size === 0) {
        releaseSharedStaticSource(renderer.sourceKey)
      }
    }
  }

  if (renderer.frameId) cancelAnimationFrame(renderer.frameId)
  staticCanvasRenderers.delete(cameraId)
}

const getStaticMediaElement = async (cameraId, expectedTagName = 'CANVAS', retries = 6, delayMs = 120) => {
  const normalizedTag = expectedTagName.toUpperCase()

  for (let i = 0; i < retries; i++) {
    await nextTick()
    const refEl = normalizedTag === 'CANVAS'
      ? staticCanvasRefs.value[cameraId]
      : videoRefs.value[cameraId]
    const queriedEl = document.querySelector(`${normalizedTag.toLowerCase()}[data-camera-id="${cameraId}"]`)
    const element = refEl || queriedEl

    if (element) {
      if (normalizedTag === 'CANVAS') {
        staticCanvasRefs.value[cameraId] = element
      } else {
        videoRefs.value[cameraId] = element
      }
      return element
    }

    if (i < retries - 1) {
      await new Promise(resolve => setTimeout(resolve, delayMs))
    }
  }

  return null
}

const startStaticCanvasRenderer = async (camera, sourceVideo) => {
  const canvas = await getStaticMediaElement(camera.id, 'CANVAS')
  if (!canvas || !sourceVideo) {
    console.warn(`[静态复用 ${camera.id}] canvas 或主播放器未找到`)
    return
  }

  stopStaticCanvasRenderer(camera.id)

  const context = canvas.getContext('2d', { alpha: false })
  if (!context) {
    console.warn(`[静态复用 ${camera.id}] 无法获取 2D context`)
    return
  }

  const sourceKey = camera.demoMedia?.sourceKey
  const source = sourceKey ? sharedStaticSources.get(sourceKey) : null
  if (!source) {
    console.warn(`[静态复用 ${camera.id}] 共享静态源未找到`)
    return
  }

  source.subscribers.set(camera.id, { camera, canvas, context })
  staticCanvasRenderers.set(camera.id, { sourceKey, sourceVideo, canvas })
  videoStore.setStreamElement(camera.id, canvas)
  ensureSharedStaticRenderLoop(source)
}

const playStaticMedia = async (camera) => {
  if (!camera.demoMedia?.sourceKey || !camera.demoMedia?.url) {
    throw new Error('静态媒体源信息缺失')
  }

  const sourceVideo = await ensureSharedStaticSourceReady(camera.demoMedia.sourceKey, camera.demoMedia.url)
  await startStaticCanvasRenderer(camera, sourceVideo)

  camera.loading = false
  videoStore.clearError(camera.id)
  videoStore.updateStatus(camera.id, StreamStatus.PLAYING)
  return sourceVideo
}

const switchToSource = async (camera, sourceType, staticVideoId = null, quality = '480p', silent = false) => {
  // 统一使用 camera.id 作为主键
  const cameraId = camera.id
  const streamId = resolveCameraStreamId(camera, sourceType)

  destroyHls(cameraId)
  stopStaticCanvasRenderer(cameraId)
  videoStore.updateStatus(cameraId, StreamStatus.CONNECTING)

  try {
    camera.loading = true
    camera.livePlayback = null

    const params = { source_type: sourceType }

    if (sourceType === 'static') {
      params.static_video_id = staticVideoId
      params.quality = quality
    }

    if (sourceType === 'rtsp' || sourceType === 'test') {
      const playback = await api.get(`/video/streams/${streamId}/playback`, {
        params,
        timeout: 10000
      })
      camera.sourceType = sourceType
      camera.isTestStream = sourceType === 'test'
      camera.useCopyMode = playback?.use_copy_mode
      camera.codecName = playback?.codec?.video || null
      camera.mode = playback?.mode
      camera.hlsUrl = null
      camera.demoMedia = null
      camera.livePlayback = playback
      videoStore.registerStream(cameraId, { name: camera.name, sourceType })
      videoStore.setStreamUrl(cameraId, playback?.protocols?.webrtc?.url || playback?.protocols?.hls?.url || '')
      if (!silent) ElMessage.success(`已切换到: ${getSourceLabel(sourceType)}`)
      return
    }

    const res = await api.get(`/video/streams/${streamId}/hls-url`, { params })

    camera.sourceType = sourceType
    camera.isTestStream = sourceType === 'test'
    camera.useCopyMode = res?.use_copy_mode
    camera.codecName = res?.codec_name
    camera.mode = res?.mode

    if (sourceType === 'static' && res?.media_url) {
      camera.hlsUrl = null
      camera.livePlayback = null
      camera.demoMedia = {
        url: res.media_url,
        mediaType: res.media_type || 'video',
        mimeType: res.mime_type || ''
      }
      videoStore.registerStream(cameraId, { name: camera.name, sourceType })
      videoStore.setStreamUrl(cameraId, res.media_url)
      videoStore.updateStatus(cameraId, StreamStatus.PLAYING)
      await playStaticMedia(camera)
      if (!silent) ElMessage.success(`已切换到: ${getSourceLabel(sourceType)}`)
      return
    }
  } catch (error) {
    console.error(`切换视频源失败 [${cameraId}]:`, error)
    camera.livePlayback = null
    videoStore.updateStatus(cameraId, StreamStatus.ERROR, { type: ErrorType.UNKNOWN_ERROR, message: error.message })
    if (!silent) ElMessage.error(`切换失败: ${error.message || '未知错误'}`)
  } finally {
    camera.loading = false
    selectingCamera.value = null
  }
}

const initHls = async (video, hlsUrl, camera) => {
  const cameraId = camera.id || camera.streamId
  console.log(`[initHls] 开始: ${cameraId}, URL: ${hlsUrl}`)

  // ========== 共享流复用逻辑 ==========
  const existingShared = videoStore.getSharedStream(hlsUrl)

  if (existingShared?.hls) {
    // 复用现有 HLS
    console.log(`[共享流] 复用后端流: ${hlsUrl}`)

    const hlsConfig = getAdaptiveHlsConfig()
    const hls = new Hls(hlsConfig)

    hls.on(Hls.Events.ERROR, (event, data) => {
      if (data.fatal) {
        console.error(`[HLS ${cameraId}] 错误:`, data.type)
        videoStore.updateStatus(cameraId, StreamStatus.ERROR)
      }
    })

    hls.loadSource(hlsUrl)
    hls.attachMedia(video)

    if (!videoStore.streams[cameraId]) {
      videoStore.registerStream(cameraId, { name: camera.name, sourceType: camera.sourceType })
    }
    videoStore.setHlsInstance(cameraId, hls)
    videoStore.setStreamElement(cameraId, video)
    videoStore.setStreamUrl(cameraId, hlsUrl)
    videoStore.updateStatus(cameraId, StreamStatus.PLAYING)
    hlsInstances.value[cameraId] = hls

    videoStore.attachToSharedStream(hlsUrl, cameraId, video)
    video.play().catch(e => console.warn(`[HLS ${cameraId}] 自动播放失败:`, e))
    return
  }

  // ========== 创建新共享流 ==========
  const shared = videoStore.getOrCreateSharedStream(hlsUrl)
  if (!shared) {
    console.error(`[共享流] 无法创建共享流对象`)
    videoStore.updateStatus(cameraId, StreamStatus.ERROR)
    return
  }

  if (Hls.isSupported()) {
    const hlsConfig = getAdaptiveHlsConfig()
    const hls = new Hls(hlsConfig)
    shared.hls = hls

    // 注册流信息（提前注册，避免状态不一致）
    videoStore.registerStream(cameraId, { name: camera.name, sourceType: camera.sourceType })
    videoStore.setHlsInstance(cameraId, hls)
    videoStore.setStreamElement(cameraId, video)
    videoStore.setStreamUrl(cameraId, hlsUrl)
    videoStore.updateStatus(cameraId, StreamStatus.CONNECTING)

    // 超时保护：10 秒后强制设置为 PLAYING
    const initTimeout = setTimeout(() => {
      console.warn(`[HLS ${cameraId}] 初始化超时，强制设置 PLAYING`)
      videoStore.updateStatus(cameraId, StreamStatus.PLAYING)
      shared.status = StreamStatus.PLAYING
    }, 10000)

    hls.loadSource(hlsUrl)
    hls.attachMedia(video)

    hls.on(Hls.Events.ERROR, (event, data) => {
      if (data.fatal) {
        console.error(`HLS 错误 [共享流 ${hlsUrl}]:`, data.type, data.details)

        // 记录错误详情
        const errorMsg = `${data.type}: ${data.details}`
        shared.error = errorMsg

        // NETWORK_ERROR (包括 404) 时自动重试
        if (data.type === Hls.ErrorTypes.NETWORK_ERROR) {
          console.log(`[共享流] 网络错误，自动重试: ${hlsUrl}`)
          shared.status = StreamStatus.CONNECTING
          setTimeout(() => {
            if (shared.hls === hls) { // 确保实例未被替换
              hls.startLoad()
            }
          }, 2000)
        } else if (data.type === Hls.ErrorTypes.MEDIA_ERROR) {
          hls.recoverMediaError()
        } else {
          shared.status = StreamStatus.ERROR
        }
      }
    })

    hls.on(Hls.Events.MANIFEST_PARSED, () => {
      console.log(`[共享流] HLS 解析完成: ${hlsUrl}`)
      clearTimeout(initTimeout)
      shared.status = StreamStatus.PLAYING
      videoStore.updateStatus(cameraId, StreamStatus.PLAYING)
      video.play().catch(e => console.warn('自动播放失败:', e))
    })

    hls.on(Hls.Events.LEVEL_SWITCHED, (event, data) => {
      shared.viewers.forEach((el, id) => {
        videoStore.updateStats(id, { qualityLevel: data.level })
      })
    })

    videoStore.attachToSharedStream(hlsUrl, cameraId, video)
    hlsInstances.value[cameraId] = hls
    console.log(`[共享流] 新建 HLS: ${cameraId}, URL: ${hlsUrl}`)

  } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
    video.src = hlsUrl
    videoStore.attachToSharedStream(hlsUrl, cameraId, video)
    videoStore.registerStream(cameraId, { name: camera.name, sourceType: camera.sourceType })
    videoStore.setStreamElement(cameraId, video)
    videoStore.setStreamUrl(cameraId, hlsUrl)
    videoStore.updateStatus(cameraId, StreamStatus.PLAYING)
    video.play().catch(e => console.warn('自动播放失败:', e))
    console.log(`[共享流] Safari HLS: ${cameraId}`)
  } else {
    ElMessage.error(`${cameraId}: 浏览器不支持 HLS`)
    videoStore.updateStatus(cameraId, StreamStatus.ERROR, {
      type: ErrorType.UNKNOWN_ERROR,
      message: '浏览器不支持 HLS'
    })
  }
}

// 为复用共享流的摄像头创建独立的 HLS 实例
const initNewHlsInstance = async (video, hlsUrl, camera, shared) => {
  const cameraId = camera.id || camera.streamId

  if (Hls.isSupported()) {
    const hlsConfig = getAdaptiveHlsConfig()
    const hls = new Hls(hlsConfig)

    hls.on(Hls.Events.ERROR, (event, data) => {
      if (data.fatal) {
        console.error(`[HLS ${cameraId}] 致命错误:`, data)
        if (data.type === Hls.ErrorTypes.NETWORK_ERROR && shared.hls === hls) {
          setTimeout(() => {
            if (shared.hls === hls) { // 确保实例未被替换
              hls.startLoad()
            }
          }, 2000)
        } else if (data.type === Hls.ErrorTypes.MEDIA_ERROR) {
          hls.recoverMediaError()
        } else {
          videoStore.updateStatus(cameraId, StreamStatus.ERROR, { type: ErrorType.HLS_ERROR, message: data.details })
        }
      }
    })

    hls.on(Hls.Events.MANIFEST_PARSED, () => {
      console.log(`[HLS ${cameraId}] 解析完成`)
    })

    hls.loadSource(hlsUrl)
    hls.attachMedia(video)

    await new Promise(resolve => setTimeout(resolve, 100))

    videoStore.registerStream(cameraId, { name: camera.name, sourceType: camera.sourceType })
    videoStore.setHlsInstance(cameraId, hls)
    videoStore.setStreamElement(cameraId, video)
    videoStore.setStreamUrl(cameraId, hlsUrl)
    videoStore.updateStatus(cameraId, StreamStatus.PLAYING)
    hlsInstances.value[cameraId] = hls

    video.play().catch(e => console.warn(`[HLS ${cameraId}] 自动播放失败:`, e))
    console.log(`[共享流] 独立 HLS: ${cameraId}`)

  } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
    video.src = hlsUrl
    videoStore.registerStream(cameraId, { name: camera.name, sourceType: camera.sourceType })
    videoStore.setStreamElement(cameraId, video)
    videoStore.setStreamUrl(cameraId, hlsUrl)
    videoStore.updateStatus(cameraId, StreamStatus.PLAYING)
    video.play().catch(e => console.warn(`[HLS ${cameraId}] 自动播放失败:`, e))
  }
}

const waitForSharedStreamReady = (hlsUrl, timeoutMs = 15000) => {
  return new Promise((resolve, reject) => {
    const startTime = Date.now()
    const check = () => {
      const shared = videoStore.getSharedStream(hlsUrl)
      if (!shared) {
        reject(new Error('共享流已消失'))
        return
      }
      if (shared.status === StreamStatus.PLAYING) {
        resolve()
        return
      }
      if (shared.status === StreamStatus.ERROR) {
        // 如果是加载失败，等待重试
        const errorType = shared.error?.toLowerCase() || ''
        if (errorType.includes('manifestload') || errorType.includes('network')) {
          console.log(`[共享流] 加载失败，等待重试: ${hlsUrl}`)
          if (Date.now() - startTime > timeoutMs) {
            reject(new Error('共享流等待超时'))
            return
          }
          setTimeout(check, 500)
          return
        }
        reject(new Error('共享流加载失败: ' + shared.error))
        return
      }
      if (Date.now() - startTime > timeoutMs) {
        reject(new Error('共享流等待超时'))
        return
      }
      setTimeout(check, 200)
    }
    check()
  })
}

// 等待 HLS 切片文件就绪（简化版）
const waitForHlsReady = async (hlsUrl, timeoutMs = 5000) => {
  console.log(`[共享流] 检查 HLS 就绪: ${hlsUrl}`)
  
  try {
    const res = await fetch(hlsUrl, { method: 'HEAD' })
    if (res.ok) {
      console.log(`[共享流] HLS 已就绪: ${hlsUrl}`)
      return true
    }
  } catch (e) {
    // fetch 失败，继续让 HLS 自己处理
  }
  
  return false // 让 HLS 自己处理，不阻塞
}

const destroyHls = (cameraId) => {
  // 获取该摄像头使用的流 URL
  const stream = videoStore.getStream(cameraId)
  const hlsUrl = stream?.url

  if (hlsInstances.value[cameraId]) {
    hlsInstances.value[cameraId] = null
  }
  videoStore.setHlsInstance(cameraId, null)

  // 如果有关联的共享流，从共享流中分离该观看者
  if (hlsUrl) {
    videoStore.detachFromSharedStream(hlsUrl, cameraId)
  }
}

const initAllHls = async () => {
  // ========== 第一步：收集和去重视频源 ==========
  // 按视频源分组，避免同一个视频被多次申请
  const videoSourceGroups = new Map() // key: `${type}_${id}`, value: cameras[]

  for (const camera of cameras.value) {
    let sourceKey = ''

    // 统一使用静态视频逻辑，无论是否有 RTSP 地址
    if (camera.video_source_type === 'static' && camera.video_source_id) {
      sourceKey = `static_${camera.video_source_id}_${camera.video_quality || '480p'}`
      camera.selectedVideoId = camera.video_source_id
      camera.selectedQuality = camera.video_quality || '480p'
    } else {
      // 无指定静态视频，随机分配一个
      if (staticVideos.value.length === 0) {
        videoStore.registerStream(camera.id, { name: camera.name })
        videoStore.updateStatus(camera.id, StreamStatus.IDLE)
        continue
      }
      const randomIndex = Math.floor(Math.random() * staticVideos.value.length)
      const randomVideo = staticVideos.value[randomIndex]
      sourceKey = `static_${randomVideo.id}_480p`
      camera.selectedVideoId = randomVideo.id
      camera.selectedQuality = '480p'
      console.log(`摄像头 ${camera.name} 使用静态视频: ${randomVideo.name}`)
    }

    if (!videoSourceGroups.has(sourceKey)) {
      videoSourceGroups.set(sourceKey, {
        type: 'static',
        cameras: [],
        videoId: camera.selectedVideoId || null,
        quality: camera.selectedQuality || '480p',
        rtspUrl: null
      })
    }
    videoSourceGroups.get(sourceKey).cameras.push(camera)
  }

  console.log(`[共享流] 去重后视频源数量: ${videoSourceGroups.size}`)
  for (const [key, group] of videoSourceGroups) {
    console.log(`[共享流] ${key}: ${group.cameras.length} 个摄像头`)
  }

  // 第二步不再需要处理在线 RTSP 摄像头，统一使用静态视频
  const sourceResponseMap = new Map() // sourceKey -> { kind, url, mediaType, mimeType }

  for (const [sourceKey, group] of videoSourceGroups) {
    try {
      const params = {}
      if (group.type === 'static') {
        params.source_type = 'static'
        params.static_video_id = group.videoId
        params.quality = group.quality
      } else {
        params.use_test_stream = true
      }

      // 使用第一个摄像头的 streamId
      const firstCamera = group.cameras[0]
      const streamId = resolveCameraStreamId(firstCamera, group.type)
      const res = await api.get(`/video/streams/${streamId}/hls-url`, { params })

      if (group.type === 'static' && res?.media_url) {
        sourceResponseMap.set(sourceKey, {
          kind: 'media',
          url: res.media_url,
          mediaType: res.media_type || 'video',
          mimeType: res.mime_type || ''
        })
        console.log(`[共享流] 获取静态媒体: ${sourceKey} -> ${res.media_url}`)
      } else if (res?.hls_url) {
        sourceResponseMap.set(sourceKey, {
          kind: 'hls',
          url: res.hls_url,
          mediaType: 'application/vnd.apple.mpegurl',
          mimeType: 'application/vnd.apple.mpegurl'
        })
        console.log(`[共享流] 获取 HLS: ${sourceKey} -> ${res.hls_url}`)
      } else {
        console.warn(`[共享流] 未返回可用视频源: ${sourceKey}`, res)
      }
    } catch (err) {
      console.error(`[共享流] 获取视频源失败: ${sourceKey}`, err)
    }
  }

  // ========== 第三步：设置前端视频源，让元素渲染 ==========
  for (const camera of cameras.value) {
    let sourceKey = ''
    if (camera.video_source_type === 'static' && camera.video_source_id) {
      sourceKey = `static_${camera.video_source_id}_${camera.video_quality || '480p'}`
    } else {
      sourceKey = `static_${camera.selectedVideoId}_480p`
    }

    const sourceInfo = sourceResponseMap.get(sourceKey)
    const sourceGroup = videoSourceGroups.get(sourceKey)
    if (!sourceInfo) continue

    if (sourceInfo.kind === 'media') {
      const targetQuality = sourceGroup?.quality || camera.selectedQuality || '480p'
      camera.hlsUrl = null
      camera.demoMedia = {
        url: sourceInfo.url,
        mediaType: sourceInfo.mediaType || 'video',
        mimeType: sourceInfo.mimeType || '',
        sourceKey,
        quality: targetQuality,
        isLeader: false,
        leaderCameraId: null
      }
      camera.codecInfo = sourceInfo.mediaType === 'video'
        ? {
            codec_name: 'static-demo',
            width: targetQuality === '720p' ? 1280 : 854,
            height: targetQuality === '720p' ? 720 : 480
          }
        : camera.codecInfo
      videoStore.registerStream(camera.id, { name: camera.name, sourceType: 'static' })
      videoStore.setStreamUrl(camera.id, sourceInfo.url)
      videoStore.updateStatus(camera.id, StreamStatus.CONNECTING)
    } else {
      camera.demoMedia = null
      camera.hlsUrl = sourceInfo.url
    }
  }

  // 单次等待 DOM 渲染
  await nextTick()

  // ========== 第四步：按源分组初始化，避免重复静态视频并发拉取 ==========
  const initPromises = []
  for (const [sourceKey, group] of videoSourceGroups) {
    const sourceInfo = sourceResponseMap.get(sourceKey)
    if (!sourceInfo) continue

    if (sourceInfo.kind === 'media') {
      const videoCameras = group.cameras.filter(camera => camera.demoMedia?.mediaType === 'video')
      const imageCameras = group.cameras.filter(camera => camera.demoMedia?.mediaType !== 'video')

      imageCameras.forEach(camera => {
        camera.loading = false
        videoStore.clearError(camera.id)
        videoStore.updateStatus(camera.id, StreamStatus.PLAYING)
      })

      if (videoCameras.length === 0) continue

      const [leader, ...followers] = videoCameras
      leader.demoMedia = {
        ...leader.demoMedia,
        isLeader: true,
        leaderCameraId: leader.id
      }
      followers.forEach(camera => {
        camera.demoMedia = {
          ...camera.demoMedia,
          isLeader: false,
          leaderCameraId: leader.id
        }
      })

      await nextTick()

      const leaderInit = playStaticMedia(leader)
        .then((leaderVideo) => {
          leader.loading = false
          followers.forEach(camera => {
            startStaticCanvasRenderer(camera, leaderVideo)
          })
        })
        .catch(err => {
          leader.loading = false
          console.error(`[共享流] 静态主播放初始化失败: ${leader.id}`, err)
          throw err
        })

      initPromises.push(leaderInit)
      continue
    }

    group.cameras.forEach(camera => {
      const video = videoRefs.value[camera.id] || document.querySelector(`video[data-camera-id="${camera.id}"]`)
      if (!video) {
        console.warn(`[共享流] 视频元素未找到: ${camera.id}`)
        return
      }

      initPromises.push(
        initHls(video, sourceInfo.url, { ...camera, streamId: camera.id }).catch(err => {
          console.error(`[共享流] 初始化失败: ${camera.id}`, err)
        })
      )
    })
  }

  // 等待所有播放器初始化
  await Promise.all(initPromises)
  console.log('[共享流] 所有视频初始化完成')
}

const initHlsForCamera = async (camera) => {
  if (!camera.rtsp_url && camera.video_source_type !== 'static') return

  if (camera.rtsp_url && camera.video_source_type !== 'static') {
    if (camera.status !== 'online') {
      videoStore.registerStream(camera.id, { name: camera.name, sourceType: 'rtsp' })
      videoStore.updateStatus(camera.id, StreamStatus.OFFLINE)
      camera.loading = false
      return
    }
    await switchToSource(camera, 'rtsp')
    return
  }

  // 统一使用 camera.id
  const cameraId = camera.id
  const streamId = resolveCameraStreamId(camera, camera.video_source_type)

  try {
    camera.loading = true
    videoStore.registerStream(cameraId, { name: camera.name })

    const params = {}
    if (camera.video_source_type === 'static' && camera.video_source_id) {
      params.source_type = 'static'
      params.static_video_id = camera.video_source_id
      params.quality = camera.video_quality || '480p'
    } else if (camera.video_source_type === 'test') {
      params.source_type = 'test'
    } else {
      params.use_test_stream = true
    }

    const res = await api.get(`/video/streams/${streamId}/hls-url`, { params })

    if (res?.hls_url) {
      camera.hlsUrl = res.hls_url
      camera.sourceType = res.source_type || 'rtsp'
      camera.useCopyMode = res.use_copy_mode
      camera.codecName = res.codec_name
      camera.mode = res.mode || 'HLS'
      camera.isTestStream = res.source_type === 'test'

      // 等待后端 FFmpeg 进程启动并生成第一个切片（约 2-4 秒）
      await new Promise(resolve => setTimeout(resolve, 3000))

      // 等待 DOM 更新让 video 元素渲染出来
      await nextTick()
      await nextTick()
      await nextTick() // 额外等待确保渲染完成

      // 使用 cameraId 查找视频元素
      let video = videoRefs.value[cameraId]

      // 如果仍然找不到，尝试通过 DOM 查询
      if (!video) {
        const videoEl = document.querySelector(`video[data-camera-id="${cameraId}"]`)
        if (videoEl) {
          videoRefs.value[cameraId] = videoEl
          video = videoEl
        }
      }

      // 如果仍然找不到，尝试多次重试
      if (!video) {
        for (let i = 0; i < 3; i++) {
          await new Promise(resolve => setTimeout(resolve, 500))
          video = videoRefs.value[cameraId] || document.querySelector(`video[data-camera-id="${cameraId}"]`)
          if (video) {
            videoRefs.value[cameraId] = video
            break
          }
        }
      }

      if (!video) {
        console.warn(`视频元素未找到: ${cameraId}`)
        return
      }

      // 统一使用 cameraId
      await initHls(video, res.hls_url, { ...camera, streamId: cameraId })
    }
  } catch (error) {
    console.error(`初始化 HLS 失败 [${cameraId}]:`, error)
    videoStore.updateStatus(cameraId, StreamStatus.ERROR, {
      type: ErrorType.UNKNOWN_ERROR,
      message: error.message
    })
  } finally {
    camera.loading = false
  }
}

const refreshStreams = async () => {
  refreshing.value = true
  try {
    Object.keys(hlsInstances.value).forEach(streamId => {
      destroyHls(streamId)
    })
    hlsInstances.value = {}

    await fetchStaticVideos()
    await fetchCameras()
    await initAllHls()
    ElMessage.success('视频流已刷新')
  } catch (error) {
    console.error('刷新视频流失败:', error)
    ElMessage.error('刷新视频流失败，请稍后重试')
  } finally {
    refreshing.value = false
  }
}

const handleFileChange = (file) => {
  uploadFile.value = file.raw
  if (!uploadForm.value.name) {
    uploadForm.value.name = file.name.replace(/\.[^/.]+$/, '')
  }
}

const handleFileRemove = () => {
  uploadFile.value = null
}

const handleUpload = async () => {
  if (!uploadForm.value.name) {
    ElMessage.warning('请输入视频名称')
    return
  }
  if (!uploadFile.value) {
    ElMessage.warning('请选择视频文件')
    return
  }

  uploading.value = true

  const formData = new FormData()
  formData.append('name', uploadForm.value.name)
  formData.append('tags', uploadForm.value.tags)
  formData.append('description', uploadForm.value.description)
  formData.append('file', uploadFile.value)

  try {
    const res = await api.post('/static-videos/', formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    })

    ElMessage.success('上传成功!')
    showUploadDialog.value = false

    uploadForm.value = { name: '', tags: '', description: '' }
    uploadFile.value = null
    if (uploadRef.value) {
      uploadRef.value.clearFiles()
    }

    await fetchStaticVideos()

  } catch (error) {
    console.error('上传失败:', error)
    ElMessage.error('上传失败: ' + (error.message || '未知错误'))
  } finally {
    uploading.value = false
  }
}

const playVideo = async (video) => {
  showVideoManager.value = false
  const targetCamera = cameras.value.find(c => c.rtsp_url) || cameras.value[0]
  if (targetCamera) {
    targetCamera.selectedVideoId = video.id
    targetCamera.selectedQuality = '480p'
    await playStaticVideo(targetCamera)
  }
}

const deleteVideo = async (video) => {
  try {
    await api.delete(`/static-videos/${video.id}`)
    ElMessage.success('删除成功')
    await fetchStaticVideos()
  } catch (error) {
    console.error('删除失败:', error)
    ElMessage.error('删除失败')
  }
}

const cleanup = () => {
  Object.keys(hlsInstances.value).forEach(streamId => {
    destroyHls(streamId)
  })
  staticCanvasRenderers.forEach((_, cameraId) => stopStaticCanvasRenderer(cameraId))
  sharedStaticSources.forEach(source => {
    source.video.pause()
    source.video.src = ''
    source.video.load()
  })
  sharedStaticSources.clear()
  hlsInstances.value = {}
  videoRefs.value = {}
  staticCanvasRefs.value = {}
}

videoStore.on('stream:maxRetryExceeded', ({ cameraId }) => {
  console.warn(`[MonitorVideo] 流 ${cameraId} 超过最大重试次数`)
})

videoStore.on('stream:error', ({ cameraId, error }) => {
  console.error(`[MonitorVideo] 流 ${cameraId} 错误:`, error)
})

onMounted(async () => {
  // 并行加载数据，不要串行等待
  const [videosResult, camerasResult] = await Promise.all([
    fetchStaticVideos(),
    fetchCameras()
  ])

  // 单次等待 DOM 渲染
  await nextTick()

  // 初始化视频流（已使用共享流优化）
  await initAllHls()

  // 启动清理定时器
  videoStore.startCleanupTimer()
})

onUnmounted(() => {
  cleanup()
})
</script>

<style scoped>
.monitor-video-container {
  padding: 20px;
  background: #f0f2f5;
  min-height: calc(100vh - 60px);
}

.global-status-bar {
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 12px 16px;
  background: #fff;
  border-radius: 8px;
  margin-bottom: 16px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
}

.status-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #606266;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.status-dot.playing {
  background: #67c23a;
}

.status-dot.idle {
  background: #909399;
}

.status-dot.error {
  background: #f56c6c;
}

.bw-label {
  color: #409eff;
}

.bw-speed {
  font-weight: 500;
  color: #303133;
}

.header {
  margin-bottom: 20px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-actions {
  display: flex;
  gap: 10px;
}

.batch-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: #ecf5ff;
  border-radius: 8px;
  margin-bottom: 16px;
  font-size: 13px;
  color: #409eff;
}

.video-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 20px;
}

.video-card {
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
  transition: box-shadow 0.2s, transform 0.2s;
  cursor: pointer;
}

.video-card:hover {
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.video-card.selected {
  box-shadow: 0 0 0 2px #409eff;
}

.video-select-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.8);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10;
}

.select-menu {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.video-header {
  padding: 12px;
  border-bottom: 1px solid #eee;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.camera-name {
  font-weight: bold;
  font-size: 14px;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.video-content {
  height: 200px;
  background: #000;
  display: flex;
  justify-content: center;
  align-items: center;
  position: relative;
}

.video-player {
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #000;
}

.video-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #fff;
  width: 100%;
  height: 100%;
}

.video-placeholder i {
  font-size: 48px;
  margin-bottom: 10px;
  color: #888;
}

.error-hint {
  font-size: 11px;
  color: #f56c6c;
  margin-top: 4px;
}

.live-control-bar {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 28px;
  background: linear-gradient(transparent, rgba(0, 0, 0, 0.7));
  display: flex;
  align-items: center;
  padding: 0 8px;
  font-size: 11px;
  color: #fff;
}

.live-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #ff4444;
  margin-right: 6px;
  animation: pulse 1.5s ease-in-out infinite;
}

.control-spacer {
  flex: 1;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.video-placeholder.offline {
  background: #2c3e50;
}

.video-footer {
  padding: 10px;
  font-size: 12px;
  color: #999;
  background: #fafafa;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.footer-left {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.codec-info {
  font-size: 11px;
  color: #999;
  font-family: monospace;
}

.footer-stats {
  text-align: right;
}

.speed-indicator {
  color: #67c23a;
  font-weight: 500;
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
  color: #fff;
  font-size: 14px;
}

.loading-overlay .el-icon {
  font-size: 32px;
  margin-bottom: 8px;
  color: #409eff;
}

.retry-info {
  font-size: 11px;
  color: #e6a23c;
  margin-top: 4px;
}

.empty-state {
  grid-column: 1 / -1;
  padding: 40px;
}

.static-video-panel {
  padding: 12px;
  background: #f5f7fa;
  border-top: 1px solid #eee;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  font-size: 13px;
  font-weight: bold;
  color: #333;
}

.video-select {
  width: 100%;
  margin-bottom: 10px;
}

.video-select .video-info {
  float: right;
  color: #999;
  font-size: 12px;
  margin-left: 10px;
}

.quality-select {
  margin-bottom: 10px;
  text-align: center;
}

.play-btn {
  width: 100%;
}

.video-manager {
  min-height: 300px;
}

.manager-header {
  margin-bottom: 15px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.video-upload {
  width: 100%;
}

.video-upload .el-upload__tip {
  margin-top: 5px;
  color: #999;
  font-size: 12px;
}

.video-badge {
  margin-left: 4px;
}
</style>
