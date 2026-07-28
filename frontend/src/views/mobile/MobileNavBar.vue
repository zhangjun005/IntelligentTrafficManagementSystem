<template>
  <nav class="mobile-nav-bar">
    <div
      v-for="item in navItems"
      :key="item.path"
      class="nav-item"
      :class="{ active: isActive(item.path) }"
      @click="navigateTo(item.path)"
    >
      <span class="nav-icon">
        <el-icon><component :is="item.icon" /></el-icon>
      </span>
      <span class="nav-label">{{ item.label }}</span>
    </div>
  </nav>
</template>

<script>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { HomeFilled, MagicStick, Operation, Bell, Setting } from '@element-plus/icons-vue'

export default {
  name: 'MobileNavBar',
  components: { HomeFilled, MagicStick, Operation, Bell, Setting },
  setup() {
    const route = useRoute()
    const router = useRouter()

    const navItems = ref([
      { path: '/m/dashboard', label: '首页', icon: 'HomeFilled' },
      { path: '/m/monitor', label: 'Agent', icon: 'MagicStick' },
      { path: '/m/control', label: '控制', icon: 'Operation' },
      { path: '/m/alerts', label: '告警', icon: 'Bell' },
      { path: '/m/settings', label: '设置', icon: 'Setting' }
    ])

    const isActive = (path) => route.path === path

    const navigateTo = (path) => {
      if (!isActive(path)) router.push(path)
    }

    return { navItems, isActive, navigateTo }
  }
}
</script>

<style scoped>
.mobile-nav-bar {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  height: 56px;
  background: #ffffff;
  border-top: 1px solid #f0f0f0;
  display: flex;
  align-items: center;
  z-index: 100;
  padding-bottom: env(safe-area-inset-bottom);
  padding-left: env(safe-area-inset-left);
  padding-right: env(safe-area-inset-right);
}

.nav-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  padding: 6px 4px;
  cursor: pointer;
  color: #909399;
  transition: color 0.2s;
  user-select: none;
  -webkit-tap-highlight-color: transparent;
}

.nav-item:active {
  opacity: 0.7;
}

.nav-item.active {
  color: #409eff;
}

.nav-icon {
  font-size: 22px;
  line-height: 1;
}

.nav-label {
  font-size: 10px;
  font-weight: 500;
  line-height: 1;
}
</style>
