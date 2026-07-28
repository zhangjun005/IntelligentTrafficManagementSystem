<template>
  <div class="app-wrapper" :class="{ mobile: device === 'mobile' }">
    <sidebar class="sidebar-container" />

    <div class="main-container" :class="{ 'hideSidebar': !sidebar.opened }">
      <!-- 顶部导航 -->
      <div class="fixed-header">
        <hamburger :is-active="sidebar.opened" class="hamburger-container" @toggleClick="toggleSideBar" />
        <breadcrumb class="breadcrumb-container" />
        
        <!-- 右上角用户信息 -->
        <div class="header-user">
          <div class="user-card" @click="handleUserClick">
            <el-avatar :size="32" :src="userStore.avatar || defaultAvatar">
              <el-icon :size="18"><User /></el-icon>
            </el-avatar>
            <div class="user-info">
              <span class="username">{{ userStore.name || '管理员' }}</span>
              <span class="role-tag">{{ roleLabel }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Tags View -->
      <tags-view class="tags-view-container" />

      <!-- 主内容区 - 滚动容器 -->
      <main class="main-content">
        <app-main />
        <footer class="page-footer">
          <span>TECH OTAKUS SAVE THE WORLD</span>
        </footer>
      </main>
    </div>

    <!-- AI 助手悬浮组件 -->
    <AIAssistant />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted } from 'vue'
import { useAppStore } from '@/stores/app'
import { useUserStore } from '@/stores/user'
import Sidebar from '@/components/Sidebar/index.vue'
import Breadcrumb from '@/components/Breadcrumb/index.vue'
import TagsView from '@/components/TagsView/index.vue'
import AppMain from '@/components/AppMain.vue'
import Hamburger from '@/components/Hamburger/index.vue'
import AIAssistant from '@/components/AIAssistant/index.vue'
import { User } from '@element-plus/icons-vue'

const appStore = useAppStore()
const userStore = useUserStore()
const sidebar = computed(() => appStore.sidebar)
const device = computed(() => appStore.device)

const defaultAvatar = 'https://cube.elemecdn.com/3/7c/3ea6beec64369c2642b92c6726f1epng.png'

const roleLabel = computed(() => {
  const role = userStore.roles?.[0]
  const roleMap = {
    admin: '系统管理员',
    editor: '运维人员',
    viewer: '访客'
  }
  return roleMap[role] || '普���用户'
})

const toggleSideBar = () => {
  appStore.toggleSideBar()
}

const handleUserClick = () => {
  // 可以跳转到用户设置页面
}

const handleResize = () => {
  const width = window.innerWidth
  if (width < 992) {
    appStore.closeSideBar({ withoutAnimation: true })
    appStore.toggleDevice('mobile')
  } else {
    appStore.toggleDevice('desktop')
  }
}

onMounted(() => {
  handleResize()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
})
</script>

<style scoped>
.app-wrapper {
  position: relative;
  width: 100%;
  height: 100vh;
  overflow: hidden;
}

.sidebar-container {
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  width: 200px;
  background: linear-gradient(180deg, #1a1f2e 0%, #252b3b 50%, #1e2433 100%);
  transition: width 0.28s;
  z-index: 1001;
  overflow: hidden;
}

/* 侧边栏顶部装饰线 */
.sidebar-container::before {
  content: '';
  position: absolute;
  top: 0;
  right: 0;
  width: 1px;
  height: 100%;
  background: linear-gradient(180deg, rgba(64, 158, 255, 0.3) 0%, transparent 30%, transparent 70%, rgba(64, 158, 255, 0.1) 100%);
  pointer-events: none;
}

/* 侧边栏底部光效 */
.sidebar-container::after {
  content: '';
  position: absolute;
  bottom: 80px;
  left: 0;
  right: 0;
  height: 60px;
  background: linear-gradient(180deg, transparent 0%, rgba(64, 158, 255, 0.05) 100%);
  pointer-events: none;
}

.main-container {
  height: 100%;
  margin-left: 200px;
  transition: margin-left 0.28s;
  display: flex;
  flex-direction: column;
}

.fixed-header {
  position: fixed;
  top: 0;
  right: 0;
  left: 200px;
  height: 60px;
  background-color: #fff;
  box-shadow: 0 1px 4px rgba(0, 21, 41, 0.08);
  display: flex;
  align-items: center;
  padding: 0 20px;
  z-index: 1000;
  transition: left 0.28s;
}

.tags-view-container {
  position: fixed;
  top: 60px;
  left: 200px;
  right: 0;
  z-index: 999;
  transition: left 0.28s;
}

.main-content {
  flex: 1;
  margin-top: 94px;
  overflow-y: auto;
  background-color: #f0f2f5;
}

.hamburger-container {
  line-height: 60px;
  height: 100%;
  float: left;
  cursor: pointer;
  transition: background 0.3s;
  -webkit-tap-highlight-color: transparent;
}

.breadcrumb-container {
  margin-left: 20px;
  flex: 1;
}

.header-user {
  margin-left: auto;
  margin-right: 30px;
}

.user-card {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 12px;
  background: #E6F2FF;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.3s ease;
}

.user-card:hover {
  background: #D0E8FF;
  transform: translateY(-1px);
}

.user-card .el-avatar {
  border: 1px solid rgba(64, 158, 255, 0.2);
}

.user-info {
  display: flex;
  flex-direction: column;
}

.user-info .username {
  color: #409EFF;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.2;
}

.user-info .role-tag {
  color: #66B1FF;
  font-size: 10px;
  line-height: 1.2;
}

.main-content {
  flex: 1;
  margin-top: 94px;
  overflow-y: auto;
  background-color: #f0f2f5;
  display: flex;
  flex-direction: column;
}

.page-footer {
  width: 100%;
  text-align: center;
  padding: 16px 0;
  color: #909399;
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 1px;
  background: #f0f2f5;
  margin-top: auto;
}

.hideSidebar .sidebar-container {
  width: 54px !important;
}

.hideSidebar .main-container {
  margin-left: 54px;
}

.hideSidebar .fixed-header {
  left: 54px;
}

.hideSidebar .tags-view-container {
  left: 54px;
}

.mobile .sidebar-container {
  transition: transform 0.28s;
  width: 200px !important;
}

.mobile.hideSidebar .sidebar-container {
  pointer-events: none;
  transition-duration: 0.3s;
  transform: translate3d(-200px, 0, 0);
}

.mobile .main-container {
  margin-left: 0px;
}

.mobile .fixed-header {
  left: 0px;
}

.mobile .tags-view-container {
  left: 0px;
}
</style>
