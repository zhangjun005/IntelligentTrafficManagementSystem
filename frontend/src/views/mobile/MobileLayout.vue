<template>
  <div class="mobile-layout">
    <!-- 顶部头部 -->
    <MobileHeader />

    <!-- 主内容区域 -->
    <main class="mobile-main" ref="mainContent">
      <router-view v-slot="{ Component, route }">
        <transition :name="transitionName" mode="out-in">
          <component :is="Component" :key="route.path" />
        </transition>
      </router-view>
    </main>

    <!-- 底部导航栏 -->
    <MobileNavBar />
  </div>
</template>

<script>
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import MobileHeader from './MobileHeader.vue'
import MobileNavBar from './MobileNavBar.vue'

export default {
  name: 'MobileLayout',
  components: {
    MobileHeader,
    MobileNavBar
  },
  setup() {
    const route = useRoute()
    const mainContent = ref(null)
    const transitionName = ref('slide-left')

    // 监听路由变化，更新过渡动画方向
    watch(() => route.path, (newPath, oldPath) => {
      const newIndex = newPath.split('/').length
      const oldIndex = oldPath.split('/').length
      transitionName.value = newIndex >= oldIndex ? 'slide-left' : 'slide-right'
    })

    return {
      mainContent,
      transitionName
    }
  }
}
</script>

<style scoped>
.mobile-layout {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  height: 100%;
  background-color: #f5f7fa;
}

.mobile-main {
  flex: 1;
  padding: 16px;
  padding-bottom: 70px;
  overflow-y: auto;
  overflow-x: hidden;
  -webkit-overflow-scrolling: touch;
  scroll-behavior: smooth;
  position: relative;
}

/* 页面切换动画 - 向左滑入 */
.slide-left-enter-active,
.slide-left-leave-active {
  transition: all 0.3s cubic-bezier(0.55, 0, 0.1, 1);
}

.slide-left-enter-from {
  opacity: 0;
  transform: translateX(30px);
}

.slide-left-leave-to {
  opacity: 0;
  transform: translateX(-30px);
}

/* 页面切换动画 - 向右滑入 */
.slide-right-enter-active,
.slide-right-leave-active {
  transition: all 0.3s cubic-bezier(0.55, 0, 0.1, 1);
}

.slide-right-enter-from {
  opacity: 0;
  transform: translateX(-30px);
}

.slide-right-leave-to {
  opacity: 0;
  transform: translateX(30px);
}
</style>
