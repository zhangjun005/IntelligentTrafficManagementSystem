<template>
  <div v-if="!item.hidden">
    <!-- 独立菜单项（如指挥中心入口） -->
    <template v-if="item.meta && item.meta.sidebar && !item.children">
      <app-link :to="item.path">
        <el-menu-item :index="item.path">
          <item :icon="item.meta.icon" :title="item.meta.title" />
        </el-menu-item>
      </app-link>
    </template>

    <!-- 分组标题（带子菜单的可折叠项） -->
    <template v-else-if="isSection && item.children && item.children.length > 0">
      <el-sub-menu :index="menuIndex" :teleported="false">
        <template #title>
          <item v-if="item.meta" :icon="item.meta.icon" :title="item.meta.title" />
        </template>
        <sidebar-item
          v-for="child in visibleChildren"
          :key="child.path"
          :is-nest="true"
          :item="child"
          :base-path="menuIndex"
          class="nest-menu"
        />
      </el-sub-menu>
    </template>

    <!-- 多个可见子菜单时渲染为可折叠菜单 -->
    <template v-else-if="item.children && item.children.length > 0">
      <el-sub-menu ref="subMenu" :index="menuIndex" :teleported="false">
        <template #title>
          <item v-if="item.meta" :icon="item.meta && item.meta.icon" :title="item.meta.title" />
        </template>
        <sidebar-item
          v-for="child in item.children"
          :key="child.path"
          :is-nest="true"
          :item="child"
          :base-path="resolvePath(child.path)"
          class="nest-menu"
        />
      </el-sub-menu>
    </template>

    <!-- 叶子节点：渲染为菜单项 -->
    <template v-else>
      <app-link v-if="item.meta" :to="menuIndex">
        <el-menu-item :index="menuIndex" :class="{ 'submenu-title-noDropdown': !isNest }">
          <item :icon="item.meta.icon || (item.meta && item.meta.icon)" :title="item.meta.title" />
        </el-menu-item>
      </app-link>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { isExternal } from '@/utils/validate'
import Item from '@/components/Sidebar/Item.vue'
import AppLink from '@/components/Sidebar/Link.vue'

const props = defineProps({
  item: {
    type: Object,
    required: true
  },
  isNest: {
    type: Boolean,
    default: false
  },
  basePath: {
    type: String,
    default: ''
  }
})

// 判断是否为分组标题路由
const isSection = computed(() => {
  return props.item.meta && props.item.meta.section && !props.item.component
})

// 生成分组菜单的唯一索引
const sectionIndex = computed(() => {
  return `section-${props.item.name || Math.random().toString(36).substr(2, 9)}`
})

// 过滤可见的子菜单（排除隐藏项和分组项）
const visibleChildren = computed(() => {
  if (!props.item.children) return []
  return props.item.children.filter(child => !child.hidden && !(child.meta && child.meta.section))
})

// 计算菜单的唯一索引（用于 el-menu-item 和 el-sub-menu 的 index）
const menuIndex = computed(() => {
  // 如果是分组路由，子菜单直接使用 basePath
  if (isSection.value) {
    return props.basePath
  }
  // 否则拼接路径
  return resolvePath(props.item.path)
})

const pathResolve = (basePath, routePath) => {
  // 空路径直接返回 basePath
  if (!routePath || routePath === '') return basePath || '/'
  if (!basePath) return '/' + routePath.replace(/^\//, '')

  const base = basePath.replace(/\/$/, '')
  const route = routePath.replace(/^\//, '')

  return `${base}/${route}`
}

const resolvePath = (routePath) => {
  if (isExternal(routePath)) {
    return routePath
  }
  if (isExternal(props.basePath)) {
    return props.basePath
  }
  // 如果 routePath 是绝对路径（以 / 开头），直接返回
  if (routePath.startsWith('/')) {
    return routePath
  }
  return pathResolve(props.basePath, routePath)
}
</script>

<style scoped>
.section-title {
  padding: 8px 20px;
  font-size: 12px;
  font-weight: 600;
  color: #909399;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-top: 8px;
}
</style>
