<template>
  <div class="video-container" ref="containerRef">
    <!-- 封面图 -->
    <div v-if="!isVideoLoaded" class="video-poster" @click="loadVideo">
      <img src="@/assets/map/monitor.png" alt="监控画面" class="poster-img" />
      <div class="play-overlay">
        <div class="play-btn">
          <span class="play-icon">▶</span>
          <span class="play-text">点击加载视频</span>
        </div>
      </div>
    </div>
    <!-- 视频播放器 -->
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
    <!-- 加载指示器 -->
    <div v-if="isLoading" class="loading-overlay">
      <div class="loading-spinner"></div>
      <span class="loading-text">视频加载中...</span>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'

const containerRef = ref(null)
const videoRef = ref(null)
const isVideoLoaded = ref(false)
const isLoading = ref(false)
const posterSrc = ref('')

// 视频源（低清版：270x480，500kbps，10fps；3M 总带宽下可流畅播放）
const videoSrc = ref('/videos/output_low.mp4')

let observer = null
let videoSrcToLoad = null

// 加载视频
const loadVideo = () => {
  if (isVideoLoaded.value || isLoading.value) return
  
  isLoading.value = true
  
  // 动态设置 src
  if (videoRef.value) {
    videoRef.value.src = videoSrc.value
    videoRef.value.load()
    videoRef.value.play().catch(() => {
      // 自动播放失败时静默处理
      isLoading.value = false
    })
  } else {
    // 等待视频元素挂载
    videoSrcToLoad = videoSrc.value
  }
}

// 视频可以播放时
const onVideoCanPlay = () => {
  isLoading.value = false
  isVideoLoaded.value = true
}

// 初始化 IntersectionObserver
const initObserver = () => {
  if (!containerRef.value) return
  
  observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          // 进入视口时延迟加载视频（避免多个视频同时加载）
          setTimeout(() => {
            loadVideo()
          }, 300)
        } else {
          // 离开视口时暂停视频释放带宽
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
  
  observer.observe(containerRef.value)
}

onMounted(() => {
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
.video-container {
  width: 100%;
  height: 100%;
  padding: 10px;
  overflow: hidden;
  position: relative;
  background: rgba(0, 0, 0, 0.3);
  border-radius: 4px;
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
  padding: 15px 25px;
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
  font-size: 24px;
  color: #00d4ff;
  margin-bottom: 5px;
}

.play-text {
  font-size: 12px;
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
  width: 40px;
  height: 40px;
  border: 3px solid rgba(0, 212, 255, 0.3);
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
  margin-top: 10px;
  font-size: 12px;
  color: #00d4ff;
}
</style>
