<template>
  <div class="jpeg-player-container">
    <h2>JPEG 实时播放测试</h2>

    <!-- 控制面板 -->
    <div class="control-panel">
      <div class="control-row">
        <label>WebSocket 地址:</label>
        <input v-model="wsUrl" type="text" placeholder="ws://115.159.100.40:9999/stream1" />
      </div>
      <div class="control-row">
        <button class="btn-connect" @click="connect" :disabled="wsConnected">
          {{ wsConnected ? '已连接' : '连接' }}
        </button>
        <button class="btn-disconnect" @click="disconnect" :disabled="!wsConnected">
          断开
        </button>
      </div>
    </div>

    <!-- 视频显示 -->
    <div class="video-container">
      <img :src="currentFrame" alt="等待连接..." class="video-frame" />
    </div>

    <!-- 状态信息 -->
    <div :class="['status', wsConnected ? 'connected' : 'disconnected']">
      <span v-if="wsConnected">已连接 | FPS: {{ fps }} | 缓冲: {{ bufferSize }} 帧</span>
      <span v-else-if="reconnecting">连接断开，正在重连...</span>
      <span v-else>未连接</span>
    </div>
  </div>
</template>

<script setup>
import { ref, onUnmounted } from 'vue'

// WebSocket 配置
const wsUrl = ref('ws://115.159.100.40:9999/stream1')

// 状态
const wsConnected = ref(false)
const currentFrame = ref('')
const fps = ref(0)
const totalFrames = ref(0)
const reconnecting = ref(false)
const bufferedFrames = ref([])
const bufferSize = ref(0)

let ws = null
let frameCount = 0
let lastLogTime = Date.now()
let reconnectTimer = null
let displayTimer = null

// 连接 WebSocket
const connect = () => {
  if (ws) {
    ws.close()
  }

  reconnecting.value = true
  bufferedFrames.value = []

  try {
    ws = new WebSocket(wsUrl.value)
    ws.binaryType = 'arraybuffer'

    ws.onopen = () => {
      wsConnected.value = true
      console.log('WebSocket 已连接')
      startDisplayLoop()
    }

    ws.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        // 缓存帧（带时间戳）
        const blob = new Blob([event.data], { type: 'image/jpeg' })
        const url = URL.createObjectURL(blob)
        
        bufferedFrames.value.push({
          url,
          timestamp: Date.now()
        })
        
        // 限制缓冲区大小（约3秒）
        while (bufferedFrames.value.length > 45) {
          const old = bufferedFrames.value.shift()
          URL.revokeObjectURL(old.url)
        }
        bufferSize.value = bufferedFrames.value.length

        frameCount++
        totalFrames.value++

        const now = Date.now()
        if (now - lastLogTime >= 5000) {
          fps.value = (frameCount / ((now - lastLogTime) / 1000)).toFixed(1)
          frameCount = 0
          lastLogTime = now
        }
      }
    }

    ws.onclose = () => {
      wsConnected.value = false
      ws = null
      stopDisplayLoop()
      if (reconnecting.value) {
        scheduleReconnect()
      }
    }

    ws.onerror = (error) => {
      console.error('WebSocket 错误:', error)
      wsConnected.value = false
    }
  } catch (e) {
    console.error('连接失败:', e)
  }
}

// 显示循环（延迟1秒播放）
const startDisplayLoop = () => {
  stopDisplayLoop()
  const delay = 1000  // 1秒延迟
  
  displayTimer = setInterval(() => {
    const now = Date.now()
    
    // 显示延迟足够的帧
    while (bufferedFrames.value.length > 0) {
      const frame = bufferedFrames.value[0]
      if (now - frame.timestamp >= delay) {
        currentFrame.value = frame.url
        bufferedFrames.value.shift()
        bufferSize.value = bufferedFrames.value.length
      } else {
        break
      }
    }
  }, 50)
}

const stopDisplayLoop = () => {
  if (displayTimer) {
    clearInterval(displayTimer)
    displayTimer = null
  }
}

const scheduleReconnect = () => {
  if (reconnectTimer) clearTimeout(reconnectTimer)
  reconnectTimer = setTimeout(() => {
    if (!wsConnected.value && reconnecting.value) {
      console.log('自动重连...')
      connect()
    }
  }, 3000)
}

const disconnect = () => {
  reconnecting.value = false
  stopDisplayLoop()
  if (reconnectTimer) clearTimeout(reconnectTimer)
  if (ws) ws.close()
  ws = null
  wsConnected.value = false
  bufferedFrames.value.forEach(f => URL.revokeObjectURL(f.url))
  bufferedFrames.value = []
  currentFrame.value = ''
  bufferSize.value = 0
}

onUnmounted(() => {
  disconnect()
})
</script>

<style scoped>
.jpeg-player-container {
  padding: 20px;
  max-width: 900px;
  margin: 0 auto;
}

h2 {
  margin-bottom: 20px;
  color: #303133;
}

.control-panel {
  background: #f5f7fa;
  padding: 20px;
  border-radius: 8px;
  margin-bottom: 20px;
}

.control-row {
  display: flex;
  align-items: center;
  margin-bottom: 15px;
}

.control-row:last-child {
  margin-bottom: 0;
}

.control-row label {
  width: 120px;
  flex-shrink: 0;
  color: #606266;
}

.control-row input {
  flex: 1;
  padding: 10px 12px;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  font-size: 14px;
}

.control-row input:focus {
  outline: none;
  border-color: #409eff;
}

button {
  padding: 10px 24px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  margin-right: 10px;
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-connect {
  background: #409eff;
  color: white;
}

.btn-connect:hover:not(:disabled) {
  background: #66b1ff;
}

.btn-disconnect {
  background: #f56c6c;
  color: white;
}

.btn-disconnect:hover:not(:disabled) {
  background: #f78989;
}

.video-container {
  background: #000;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
}

.video-frame {
  display: block;
  width: 100%;
  max-height: 600px;
  object-fit: contain;
}

.status {
  margin-top: 15px;
  padding: 12px;
  border-radius: 4px;
  font-family: monospace;
  text-align: center;
}

.status.connected {
  background: #f0f9eb;
  color: #67c23a;
}

.status.disconnected {
  background: #f4f4f5;
  color: #909399;
}
</style>
