<template>
  <div @click="toggle">
    <el-icon :size="20"><FullScreen /></el-icon>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import screenfull from 'screenfull'

const isFullscreen = ref(false)

const toggle = () => {
  if (!screenfull.isEnabled) {
    return false
  }
  screenfull.toggle()
}

const change = () => {
  isFullscreen.value = screenfull.isFullscreen
}

onMounted(() => {
  if (screenfull.isEnabled) {
    screenfull.on('change', change)
  }
})

onUnmounted(() => {
  if (screenfull.isEnabled) {
    screenfull.off('change', change)
  }
})
</script>

<style scoped>
div {
  cursor: pointer;
  display: flex;
  align-items: center;
  margin-right: 10px;
}
</style>
