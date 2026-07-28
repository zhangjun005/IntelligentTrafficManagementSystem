<template>
  <header class="mobile-header">
    <div class="header-inner">
      <div class="header-left">
        <span class="header-logo">🚦</span>
      </div>
      <div class="header-center">
        <span class="header-title">智能交通</span>
      </div>
      <div class="header-right">
        <span class="header-time">{{ currentTime }}</span>
      </div>
    </div>
  </header>
</template>

<script>
import { ref, onMounted, onUnmounted } from 'vue'

export default {
  name: 'MobileHeader',
  setup() {
    const currentTime = ref('')

    const updateTime = () => {
      const now = new Date()
      currentTime.value = `${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}`
    }

    let timer = null
    onMounted(() => {
      updateTime()
      timer = setInterval(updateTime, 30000)
    })
    onUnmounted(() => {
      if (timer) clearInterval(timer)
    })

    return { currentTime }
  }
}
</script>

<style scoped>
.mobile-header {
  background: #ffffff;
  border-bottom: 1px solid #f0f0f0;
  position: sticky;
  top: 0;
  z-index: 100;
}

.header-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  max-width: 100%;
}

.header-left {
  width: 44px;
}

.header-logo {
  font-size: 22px;
  line-height: 1;
}

.header-center {
  flex: 1;
  text-align: center;
}

.header-title {
  font-size: 17px;
  font-weight: 600;
  color: #1a1a1a;
  letter-spacing: 0.5px;
}

.header-right {
  width: 44px;
  text-align: right;
}

.header-time {
  font-size: 13px;
  color: #909399;
  font-weight: 500;
}
</style>
