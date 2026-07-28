<template>
  <div class="sidebar-logo-container" :class="{ collapse: collapse }">
    <transition name="sidebar-logo-fade">
      <router-link v-if="collapse" key="collapse" class="sidebar-logo-link" to="/">
        <div class="logo-wrapper">
          <div class="logo-glow"></div>
          <div class="logo-icon-wrapper">
            <svg class="logo-icon" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
              <circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="2"/>
              <rect x="10" y="6" width="4" height="4" rx="1" fill="#409EFF"/>
              <rect x="10" y="14" width="4" height="4" rx="1" fill="#67C23A"/>
              <rect x="6" y="10" width="4" height="4" rx="1" fill="#E6A23C"/>
              <rect x="14" y="10" width="4" height="4" rx="1" fill="#F56C6C"/>
            </svg>
          </div>
        </div>
        <h1 v-if="!collapse" class="sidebar-title">{{ title }}</h1>
      </router-link>
      <router-link v-else key="expand" class="sidebar-logo-link" to="/">
        <div class="logo-wrapper">
          <div class="logo-glow"></div>
          <div class="logo-icon-wrapper">
            <svg class="logo-icon" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
              <circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="2"/>
              <rect x="10" y="6" width="4" height="4" rx="1" fill="#409EFF"/>
              <rect x="10" y="14" width="4" height="4" rx="1" fill="#67C23A"/>
              <rect x="6" y="10" width="4" height="4" rx="1" fill="#E6A23C"/>
              <rect x="14" y="10" width="4" height="4" rx="1" fill="#F56C6C"/>
            </svg>
          </div>
        </div>
        <div class="logo-text-wrapper">
          <h1 class="sidebar-title">{{ title }}</h1>
          <span class="sidebar-subtitle">Intelligent Traffic</span>
        </div>
      </router-link>
    </transition>
  </div>
</template>

<script setup>
defineProps({
  collapse: {
    type: Boolean,
    default: false
  }
})

const title = '智能交通'
const abbr = '交'
</script>

<style scoped>
.sidebar-logo-container {
  position: relative;
  width: 100%;
  height: 70px;
  background: linear-gradient(135deg, rgba(64, 158, 255, 0.15) 0%, rgba(64, 158, 255, 0.05) 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.sidebar-logo-container::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 12px;
  right: 12px;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(64, 158, 255, 0.3), transparent);
}

.sidebar-logo-link {
  height: 100%;
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  text-decoration: none;
  padding: 0 12px;
}

.logo-wrapper {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}

.logo-glow {
  position: absolute;
  width: 48px;
  height: 48px;
  background: radial-gradient(circle, rgba(64, 158, 255, 0.4) 0%, transparent 70%);
  border-radius: 50%;
  animation: pulse 3s ease-in-out infinite;
}

.logo-icon-wrapper {
  position: relative;
  width: 40px;
  height: 40px;
  background: rgba(64, 158, 255, 0.2);
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(64, 158, 255, 0.3);
  animation: float 4s ease-in-out infinite;
}

.logo-icon {
  width: 28px;
  height: 28px;
  color: #409EFF;
}

.logo-text-wrapper {
  margin-left: 12px;
  display: flex;
  flex-direction: column;
}

.sidebar-title {
  display: inline-block;
  margin: 0;
  color: #fff;
  font-weight: 700;
  font-size: 18px;
  font-family: 'PingFang SC', 'Microsoft YaHei', sans-serif;
  letter-spacing: 2px;
  text-shadow: 0 2px 8px rgba(64, 158, 255, 0.3);
}

.sidebar-subtitle {
  font-size: 10px;
  color: rgba(255, 255, 255, 0.5);
  letter-spacing: 1px;
  margin-top: 2px;
  font-family: 'Avenir', Helvetica, Arial, sans-serif;
}

.collapse .sidebar-title {
  font-size: 14px;
}

.sidebar-logo-fade-enter-active,
.sidebar-logo-fade-leave-active {
  transition: all 0.3s ease;
}

.sidebar-logo-fade-enter-from,
.sidebar-logo-fade-leave-to {
  opacity: 0;
  transform: translateY(-10px);
}

@keyframes pulse {
  0%, 100% {
    opacity: 0.6;
    transform: scale(1);
  }
  50% {
    opacity: 1;
    transform: scale(1.2);
  }
}

@keyframes float {
  0%, 100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-3px);
  }
}
</style>
