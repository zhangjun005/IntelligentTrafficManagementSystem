<template>
  <div :class="{ 'has-logo': showLogo }">
    <logo v-if="showLogo" :collapse="isCollapse" />
    <el-scrollbar wrap-class="scrollbar-wrapper">
      <el-menu
        :default-active="activeMenu"
        :collapse="isCollapse"
        :background-color="variables.menuBg"
        :text-color="variables.menuText"
        :unique-opened="false"
        :active-text-color="variables.menuActiveText"
        :collapse-transition="false"
        mode="vertical"
      >
        <sidebar-item
          v-for="route in permissionRoutes"
          :key="route.path"
          :item="route"
          :base-path="route.path"
        />
      </el-menu>
    </el-scrollbar>
    <sidebar-footer :is-collapse="isCollapse" />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { usePermissionStore } from '@/stores/permission'
import { useAppStore } from '@/stores/app'
import Logo from '@/components/Sidebar/Logo.vue'
import SidebarItem from '@/components/Sidebar/SidebarItem.vue'
import SidebarFooter from '@/components/Sidebar/Footer.vue'

const route = useRoute()
const permissionStore = usePermissionStore()
const appStore = useAppStore()

const permissionRoutes = computed(() => permissionStore.routes)
const showLogo = computed(() => appStore.sidebarLogo)
const isCollapse = computed(() => !appStore.sidebar.opened)

const activeMenu = computed(() => {
  const { meta, path } = route
  if (meta.activeMenu) {
    return meta.activeMenu
  }
  return path
})

const variables = {
  menuBg: 'transparent',
  menuText: 'rgba(255, 255, 255, 0.7)',
  menuActiveText: '#fff'
}
</script>

<style scoped>
.has-logo {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.scrollbar-wrapper {
  overflow-x: hidden !important;
  flex: 1;
}

.el-scrollbar {
  height: 100%;
}

.has-logo :deep(.el-scrollbar) {
  height: calc(100% - 70px);
}

.el-menu {
  border: none !important;
  height: 100%;
  width: 100% !important;
  background: transparent !important;
}

/* 菜单项样式 */
:deep(.el-menu-item),
:deep(.el-sub-menu__title) {
  margin: 4px 12px;
  padding-left: 16px !important;
  border-radius: 10px;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  background: transparent !important;
}

:deep(.el-menu-item:hover),
:deep(.el-sub-menu__title:hover) {
  background: rgba(255, 255, 255, 0.08) !important;
}

:deep(.el-menu-item.is-active) {
  background: linear-gradient(90deg, rgba(64, 158, 255, 0.25) 0%, rgba(64, 158, 255, 0.05) 100%) !important;
}

/* 子菜单样式 */
:deep(.el-sub-menu .el-menu) {
  background: transparent !important;
}

:deep(.el-sub-menu .el-menu-item) {
  margin: 2px 8px;
  padding-left: 48px !important;
  height: 40px;
  line-height: 40px;
}

:deep(.el-sub-menu .el-menu-item:hover) {
  background: rgba(255, 255, 255, 0.05) !important;
}

/* 图标样式 */
:deep(.el-icon) {
  margin-right: 8px;
}
</style>
