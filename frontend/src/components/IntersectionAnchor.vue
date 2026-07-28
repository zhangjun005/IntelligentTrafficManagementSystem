<template>
  <el-select
    v-model="selected"
    filterable
    clearable
    :loading="loading"
    placeholder="聚焦路口（可选）"
    style="width: 280px"
    @change="onChange"
  >
    <template #prefix>
      <el-icon><MapLocation /></el-icon>
    </template>
    <el-option
      v-for="i in intersections"
      :key="i.id"
      :label="`${i.name} (${i.id})`"
      :value="i.id"
    >
      <span style="float: left">{{ i.name }}</span>
      <span style="float: right; display: flex; align-items: center; gap: 4px">
        <el-tag v-if="i.device_id" size="small" :type="deviceStatusType(i.device_status)" style="height: 18px; line-height: 16px; padding: 0 4px">
          {{ i.device_id }}
        </el-tag>
        <span v-else style="color: var(--el-text-color-secondary); font-size: 11px">--</span>
        <span style="color: var(--el-text-color-secondary); font-size: 11px">{{ i.id }}</span>
      </span>
    </el-option>
  </el-select>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { MapLocation } from '@element-plus/icons-vue'
import request from '@/utils/api'

const props = defineProps({
  modelValue: { type: String, default: null }
})
const emit = defineEmits(['update:modelValue', 'change'])

const selected = ref(props.modelValue)
const intersections = ref([])
const loading = ref(false)

watch(() => props.modelValue, (v) => { selected.value = v })

const deviceStatusType = (status) => {
  if (status === 'online') return 'success'
  if (status === 'error') return 'danger'
  return 'info'
}

const loadIntersections = async () => {
  loading.value = true
  try {
    const res = await request({ url: '/intersections/', method: 'get', params: { limit: 500 } })
    // 后端真实返回: { total, intersections: [...] }
    if (Array.isArray(res?.intersections)) {
      intersections.value = res.intersections
    } else if (Array.isArray(res?.items)) {
      intersections.value = res.items
    } else if (Array.isArray(res?.data?.items)) {
      intersections.value = res.data.items
    } else if (Array.isArray(res)) {
      intersections.value = res
    } else {
      console.warn('Unknown intersections response shape:', res)
      intersections.value = []
    }
  } catch (e) {
    console.error('load intersections failed', e)
  } finally {
    loading.value = false
  }
}

const onChange = (v) => {
  selected.value = v
  emit('update:modelValue', v)
  emit('change', v)
}

onMounted(loadIntersections)
</script>
