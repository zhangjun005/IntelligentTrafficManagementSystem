<template>
  <div class="container">
    <div class="panel3-content">
      <!-- 视频监控区域 -->
      <div
        class="monitoring"
        :class="{
          'red-border': selectedVideo[0] === 'congestion',
          'green-border': selectedVideo[0] === 'normal',
          'white-border': selectedVideo[0] === 'weather',
          'yellow-border': selectedVideo[0] === 'special'
        }"
      >
        <el-cascader
          v-model="selectedVideo"
          :options="cascaderOptions"
          placeholder="选择摄像头"
          @change="handleVideoChange"
          style="position: absolute; right: 0px; top: 0px; z-index: 1; width: 200px;"
        />
        <!-- 视频播放器区域 -->
        <div class="video-wrapper" ref="videoContainerRef">
          <!-- 封面 -->
          <div v-if="!isVideoLoaded" class="video-poster" @click="loadVideo">
            <img :src="posterSrc" alt="监控画面" class="poster-img" />
            <div class="play-overlay">
              <div class="play-btn">
                <span class="play-icon">▶</span>
                <span class="play-text">点击加载视频</span>
              </div>
            </div>
          </div>
          <!-- 视频 -->
          <video
            v-show="isVideoLoaded"
            ref="videoRef"
            :poster="posterSrc"
            loop
            muted
            playsinline
            style="width: 100%; height: 100%; object-fit: cover;"
            @canplay="onVideoCanPlay"
          ></video>
          <!-- 加载中 -->
          <div v-if="isLoading" class="loading-overlay">
            <div class="loading-spinner"></div>
            <span class="loading-text">视频加载中...</span>
          </div>
        </div>
      </div>

      <!-- 监控状况列表 -->
      <div class="congestion-list">
        <el-card class="box-card">
          <template #header>
            <div class="clearfix">
              <span class="text item">监控状况</span>
              <el-button style="float: right; padding: 3px 0" type="text">更多详情</el-button>
            </div>
          </template>
          <div v-for="(item, index) in congestionData" :key="index" class="traffic-item">
            <span class="red-dot"></span>
            <span class="traffic-text">{{ item.location }} (拥堵级别: {{ item.level }})</span>
          </div>
        </el-card>
      </div>

      <!-- 车流量图表 -->
      <div class="chart5">
        <div ref="chartRef" style="width: 100%; height: 100%;"></div>
      </div>

      <!-- 统计信息 -->
      <div class="statistics">
        <div class="info-container">
          <div class="info-item">
            <span class="label">预计通畅时间：</span>
            <span class="value">0:33h</span>
          </div>
          <div class="info-item">
            <span class="label">🚗绕路建议：</span>
            <span class="value">由路口12 → 路口5 → 路口10</span>
          </div>
          <div class="info-item">
            <span class="label">🚦信号灯调控建议:</span>
            <span class="value">建议周期:45s<br>
              东向西方向绿灯延长5秒可提升12%通行效率
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { ElCascader, ElCard, ElButton } from 'element-plus'
import * as echarts from 'echarts'

const selectedVideo = ref(['congestion', 'camera1'])
const currentVideoSrc = ref('/videos/video1_low.mp4')
const posterSrc = ref('/map/monitor.png')

// 视频加载状态
const isVideoLoaded = ref(false)
const isLoading = ref(false)
const videoRef = ref(null)
const videoContainerRef = ref(null)

const cascaderOptions = [
  {
    value: 'congestion',
    label: '拥堵',
    children: [
      { value: 'camera1', label: 'CN-077 摄像头-4' },
      { value: 'camera2', label: 'CN-088 摄像头-2' }
    ]
  },
  {
    value: 'normal',
    label: '正常',
    children: [
      { value: 'camera3', label: 'CN-099 摄像头-3' },
      { value: 'camera4', label: 'CN-5 摄像头-1' }
    ]
  },
  {
    value: 'weather',
    label: '特殊天气',
    children: [
      { value: 'camera5', label: 'CN-66 摄像头-5' },
      { value: 'camera6', label: 'CN-072 摄像头-6' }
    ]
  },
  {
    value: 'special',
    label: '特殊车辆',
    children: [
      { value: 'camera7', label: 'CN-011 摄像头-7' },
      { value: 'camera8', label: 'CN-022 摄像头-8' }
    ]
  }
]

// 摄像头视频映射（低清版：1280x576，500kbps，10fps；3M 总带宽下可流畅播放）
// camera1~8 全部使用低清版；保留原 4 个不同片源做"切换演示"效果
const videoMap = {
  camera1: '/videos/video1_low.mp4',
  camera2: '/videos/video2_low.mp4',
  camera3: '/videos/video3_low.mp4',
  camera4: '/videos/video4_low.mp4',
  camera5: '/videos/video1_low.mp4',
  camera6: '/videos/video2_low.mp4',
  camera7: '/videos/video3_low.mp4',
  camera8: '/videos/video4_low.mp4'
}

const posterMap = {
  camera1: '/map/monitor1.png',
  camera2: '/map/monitor1.png',
  camera3: '/map/monitor1.png',
  camera4: '/map/monitor1.png',
  camera5: '/map/monitor1.png',
  camera6: '/map/monitor1.png',
  camera7: '/map/monitor1.png',
  camera8: '/map/monitor1.png'
}

const congestionData = [
  { location: 'CN-077 摄像头-4', level: '严重' },
  { location: 'CN-088 摄像头-2', level: '中度' }
]

const chartRef = ref(null)
let observer = null

// 加载视频
const loadVideo = () => {
  if (isVideoLoaded.value || isLoading.value) return
  if (!videoRef.value) return
  
  isLoading.value = true
  videoRef.value.src = currentVideoSrc.value
  videoRef.value.load()
  videoRef.value.play().catch(() => {
    isLoading.value = false
  })
}

// 视频可以播放时
const onVideoCanPlay = () => {
  isLoading.value = false
  isVideoLoaded.value = true
}

const handleVideoChange = (value) => {
  if (value && value.length > 0) {
    const cameraId = value[value.length - 1]
    currentVideoSrc.value = videoMap[cameraId] || '/videos/video1_low.mp4'
    posterSrc.value = posterMap[cameraId] || '/src/assets/map/monitor.png'
    
    // 重置视频状态
    isVideoLoaded.value = false
    isLoading.value = false
    
    // 如果视频已经在播放，重新加载
    if (videoRef.value) {
      videoRef.value.pause()
      videoRef.value.src = ''
    }
  }
}

// 初始化 IntersectionObserver
const initObserver = () => {
  if (!videoContainerRef.value) return
  
  observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          // 进入视口时延迟加载视频
          setTimeout(() => {
            loadVideo()
          }, 500)
        } else {
          // 离开视口时暂停视频
          if (videoRef.value && isVideoLoaded.value) {
            videoRef.value.pause()
          }
        }
      })
    },
    {
      threshold: 0.3,
      rootMargin: '50px'
    }
  )
  
  observer.observe(videoContainerRef.value)
}

const initChart = () => {
  if (!chartRef.value) return
  const chart = echarts.init(chartRef.value)
  const option = {
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'category',
      data: ['00:00', '04:00', '08:00', '12:00', '16:00', '20:00', '24:00'],
      axisLine: { lineStyle: { color: '#00d4ff' } },
      axisLabel: { color: '#fff' }
    },
    yAxis: {
      type: 'value',
      axisLine: { lineStyle: { color: '#00d4ff' } },
      axisLabel: { color: '#fff' },
      splitLine: { lineStyle: { color: 'rgba(0,212,255,0.2)' } }
    },
    series: [
      {
        name: '车流量',
        type: 'line',
        data: [120, 200, 150, 300, 250, 180, 100],
        smooth: true,
        lineStyle: { color: '#00d4ff' },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(0,212,255,0.5)' },
            { offset: 1, color: 'rgba(0,212,255,0.1)' }
          ])
        }
      }
    ]
  }
  chart.setOption(option)
  window.addEventListener('resize', () => chart.resize())
}

onMounted(() => {
  initChart()
  initObserver()
})

onUnmounted(() => {
  if (observer) {
    observer.disconnect()
  }
  if (videoRef.value) {
    videoRef.value.pause()
    videoRef.value.src = ''
  }
})
</script>

<style scoped>
.container {
  height: 90%;
  padding: 10px;
  box-sizing: border-box;
}

.panel3-content {
  display: grid;
  grid-template-columns: 2fr 1fr;
  grid-template-rows: 1fr 1fr;
  gap: 10px;
  height: 100%;
}

.monitoring {
  grid-area: 1 / 1 / 2 / 2;
  position: relative;
  background: rgba(255,255,255,0.1);
  border-radius: 4px;
  overflow: hidden;
}

.video-wrapper {
  width: 100%;
  height: 100%;
  position: relative;
  background: rgba(0, 0, 0, 0.3);
}

.video-poster {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  position: relative;
}

.poster-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  filter: brightness(0.7);
  transition: filter 0.3s;
}

.video-poster:hover .poster-img {
  filter: brightness(0.5);
}

.play-overlay {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.3);
  transition: background 0.3s;
}

.video-poster:hover .play-overlay {
  background: rgba(0, 0, 0, 0.5);
}

.play-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12px 20px;
  background: rgba(0, 212, 255, 0.2);
  border: 2px solid #00d4ff;
  border-radius: 8px;
  transition: all 0.3s;
}

.video-poster:hover .play-btn {
  background: rgba(0, 212, 255, 0.4);
  transform: scale(1.05);
}

.play-icon {
  font-size: 20px;
  color: #00d4ff;
  margin-bottom: 5px;
}

.play-text {
  font-size: 11px;
  color: #00d4ff;
}

.loading-overlay {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.6);
  z-index: 10;
}

.loading-spinner {
  width: 30px;
  height: 30px;
  border: 2px solid rgba(0, 212, 255, 0.3);
  border-top-color: #00d4ff;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.loading-text {
  margin-top: 8px;
  font-size: 11px;
  color: #00d4ff;
}

.congestion-list {
  grid-area: 1 / 2 / 2 / 3;
}

.chart5 {
  grid-area: 2 / 1 / 3 / 2;
  background: rgba(255,255,255,0.1);
  border-radius: 4px;
  padding: 10px;
}

.statistics {
  grid-area: 2 / 2 / 3 / 3;
  background: rgba(255,255,255,0.1);
  border-radius: 4px;
  padding: 10px;
}

.traffic-item {
  display: flex;
  align-items: center;
  padding: 4px 0;
}

.red-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  background-color: #ff0000;
  border-radius: 50%;
  margin-right: 12px;
  box-shadow: 0 0 5px rgba(255, 0, 0, 0.7);
}

.traffic-text {
  font-size: 14px;
  color: #fff;
  flex: 1;
}

.text {
  font-size: 14px;
  color: #fff;
}

.item {
  margin-bottom: 18px;
  font-weight: bold;
}

.box-card {
  width: 100%;
  height: 100%;
  background-color: rgba(255,255,255,0.1);
  border-radius: 4px;
}

.red-border {
  border: 2px solid #ff0000 !important;
  box-shadow: 0 0 10px #ff0000;
}

.green-border {
  border: 2px solid #00ff00 !important;
  box-shadow: 0 0 10px #00ff00;
}

.white-border {
  border: 2px solid #ffffff !important;
  box-shadow: 0 0 10px #ffffff;
}

.yellow-border {
  border: 2px solid #ffff00 !important;
  box-shadow: 0 0 10px #ffff00;
}

.info-container {
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: space-around;
}

.info-item {
  background: rgba(2, 166, 181, 0.3);
  border-radius: 4px;
  margin: 2px;
  padding: 0 8px;
}

.label {
  color: #00f0ff;
  font-size: 14px;
  font-weight: bold;
}

.value {
  color: #fff;
  font-size: 16px;
  margin-left: 8px;
}
</style>
