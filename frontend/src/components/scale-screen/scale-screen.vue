<template>
  <div ref="scaleBox" class="scale-box" :style="scaleStyle">
    <slot></slot>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'

const props = defineProps({
  width: {
    type: String,
    default: '1920'
  },
  height: {
    type: String,
    default: '1080'
  }
})

const scaleBox = ref(null)
const currentWidth = ref(0)
const currentHeight = ref(0)

const updateScale = () => {
  if (scaleBox.value) {
    currentWidth.value = window.innerWidth
    currentHeight.value = window.innerHeight
  }
}

const scaleStyle = computed(() => {
  const originalWidth = Number(props.width)
  const originalHeight = Number(props.height)

  const widthScale = currentWidth.value / originalWidth
  const heightScale = currentHeight.value / originalHeight
  const scale = Math.min(widthScale, heightScale)

  return {
    transform: `scale(${scale})`,
    width: `${originalWidth}px`,
    height: `${originalHeight}px`,
    margin: 'auto'
  }
})

onMounted(() => {
  updateScale()
  window.addEventListener('resize', updateScale)
})

onUnmounted(() => {
  window.removeEventListener('resize', updateScale)
})
</script>

<style scoped>
.scale-box {
  transform-origin: center center;
  background: #fff;
  transition: transform 0.2s;
}
</style>
