<template>
  <el-icon class="sub-el-icon">
    <component :is="icon" v-if="icon" />
  </el-icon>
  <span v-if="title">{{ title }}</span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  icon: {
    type: [String, Object],
    default: null
  },
  title: {
    type: String,
    default: ''
  }
})

import * as ElementPlusIconsVue from '@element-plus/icons-vue'

const iconComponent = computed(() => {
  if (!props.icon) return null
  if (typeof props.icon === 'string') {
    return ElementPlusIconsVue[props.icon] || null
  }
  return props.icon
})
</script>

<style scoped>
.sub-el-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 5px;
  width: 24px;
  height: 24px;
}
</style>
