<template>
  <!--
    通用 JSON 卡片（兜底，未映射的 tool 用这个）
    data = 任意 JSON
  -->
  <div class="json-card">
    <div class="card-title">
      <el-icon><Document /></el-icon>
      <span>{{ data?.tool_name || 'Tool Result' }}</span>
    </div>
    <pre class="json-body">{{ formattedJson }}</pre>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Document } from '@element-plus/icons-vue'

const props = defineProps({
  data: { type: Object, default: () => ({}) }
})

const formattedJson = computed(() => {
  try {
    return JSON.stringify(props.data, null, 2)
  } catch {
    return String(props.data)
  }
})
</script>

<style scoped>
.json-card {
  background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
  color: #cbd5e1;
  border-radius: 8px;
  padding: 12px;
  font-size: 12px;
  border: 1px solid rgba(255,255,255,0.1);
}
.card-title {
  display: flex; align-items: center; gap: 6px;
  font-weight: 600; color: #94a3b8;
  margin-bottom: 8px;
  font-size: 12px;
}
.json-body {
  font-family: 'Fira Code', monospace;
  font-size: 11px;
  max-height: 300px;
  overflow-y: auto;
  background: rgba(0,0,0,0.3);
  border-radius: 4px;
  padding: 8px;
  margin: 0;
}
</style>
