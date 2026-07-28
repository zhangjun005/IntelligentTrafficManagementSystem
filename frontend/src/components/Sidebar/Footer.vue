<template>
  <div class="sidebar-footer" :class="{ collapse: isCollapse }">
    <!-- 操作按钮 -->
    <div class="footer-actions">
      <el-tooltip content="全屏" placement="top" :disabled="isCollapse">
        <button class="action-btn" @click="toggleFullscreen">
          <el-icon :size="16"><FullScreen /></el-icon>
        </button>
      </el-tooltip>
      <el-tooltip content="深色模式" placement="top" :disabled="isCollapse">
        <button class="action-btn" @click="toggleTheme">
          <el-icon :size="16"><component :is="isDark ? 'Sunny' : 'Moon'" /></el-icon>
        </button>
      </el-tooltip>
      <el-tooltip content="退出登录" placement="top" :disabled="isCollapse">
        <button class="action-btn logout-btn" @click="handleLogout">
          <el-icon :size="16"><SwitchButton /></el-icon>
        </button>
      </el-tooltip>
    </div>

    <!-- 版权信息 -->
    <transition name="fade-slide">
      <div v-if="!isCollapse" class="copyright-info">
        <div class="divider"></div>
        <div class="copyright-text">
          <span class="copyright-line">© 2026 智能交通系统</span>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { FullScreen, Moon, Sunny, SwitchButton } from '@element-plus/icons-vue'

const props = defineProps({
  isCollapse: {
    type: Boolean,
    default: false
  }
})

const userStore = useUserStore()
const isDark = ref(false)

const toggleFullscreen = () => {
  if (!document.fullscreenElement) {
    document.documentElement.requestFullscreen()
  } else {
    document.exitFullscreen()
  }
}

const toggleTheme = () => {
  isDark.value = !isDark.value
  document.documentElement.setAttribute('data-theme', isDark.value ? 'dark' : 'light')
}

const handleLogout = () => {
  ElMessageBox.confirm('确定要退出登录吗？', '提示', {
    confirmButtonText: '确定',
    cancelButtonText: '取消',
    type: 'warning'
  }).then(() => {
    userStore.logout().then(() => {
      location.reload()
    })
  }).catch(() => {})
}
</script>

<style scoped>
.sidebar-footer {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  background: linear-gradient(180deg, rgba(26, 31, 46, 0) 0%, rgba(26, 31, 46, 0.95) 20%);
  padding: 16px 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  z-index: 10;
}

.footer-actions {
  display: flex;
  justify-content: center;
  gap: 8px;
  padding: 4px 0;
}

.action-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  color: rgba(255, 255, 255, 0.6);
  cursor: pointer;
  transition: all 0.3s ease;
}

.action-btn :deep(.el-icon) {
  display: flex;
  align-items: center;
  justify-content: center;
}

.action-btn:hover {
  background: rgba(64, 158, 255, 0.2);
  border-color: rgba(64, 158, 255, 0.4);
  color: #409EFF;
  transform: translateY(-2px);
}

.logout-btn:hover {
  background: rgba(245, 108, 108, 0.2);
  border-color: rgba(245, 108, 108, 0.4);
  color: #F56C6C;
}

.copyright-info {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.divider {
  width: 100%;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(64, 158, 255, 0.2), transparent);
}

.copyright-text {
  display: flex;
  align-items: center;
  gap: 8px;
}

.copyright-line {
  color: rgba(255, 255, 255, 0.4);
  font-size: 11px;
}

/* 折叠状态 */
.collapse .footer-actions {
  flex-direction: column;
  gap: 4px;
}

/* 动画 */
.fade-slide-enter-active,
.fade-slide-leave-active {
  transition: all 0.3s ease;
}

.fade-slide-enter-from,
.fade-slide-leave-to {
  opacity: 0;
  transform: translateX(-10px);
}
</style>
