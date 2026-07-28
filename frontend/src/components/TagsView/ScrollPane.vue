<template>
  <div ref="scrollContainer" class="scroll-container" @wheel.prevent="handleScroll">
    <slot />
  </div>
</template>

<script setup>
import { ref } from 'vue'

const scrollContainer = ref(null)

const handleScroll = (e) => {
  const eventDelta = e.wheelDelta || -e.deltaY * 40
  const $scrollWrapper = scrollContainer.value
  $scrollWrapper.scrollLeft = $scrollWrapper.scrollLeft + eventDelta
}
</script>

<style lang="scss" scoped>
.scroll-container {
  white-space: nowrap;
  position: relative;
  overflow: hidden;
  width: 100%;
  height: 100%;

  ::v-deep(.scroll-content) {
    display: inline-block;
  }
}
</style>
