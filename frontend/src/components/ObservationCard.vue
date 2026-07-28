<template>
  <div class="obs-card">
    <template v-if="parsed.type === 'json_table'">
      <el-table :data="parsed.rows" size="small" border stripe max-height="240">
        <el-table-column
          v-for="col in parsed.columns"
          :key="col"
          :prop="col"
          :label="col"
          min-width="100"
        />
      </el-table>
    </template>

    <template v-else-if="parsed.type === 'list_kv'">
      <ul class="kv-list">
        <li v-for="[k, v] in parsed.items" :key="k">
          <strong>{{ k }}</strong>: <span>{{ v }}</span>
        </li>
      </ul>
    </template>

    <template v-else>
      <pre class="obs-raw">{{ text }}</pre>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  text: { type: String, default: '' },
  toolName: { type: String, default: '' }
})

const parsed = computed(() => {
  const t = (props.text || '').trim()
  // 尝试解析 JSON
  let data = null
  try {
    data = JSON.parse(t)
  } catch {
    // 尝试从文本中提取 JSON 块
    const m = t.match(/\{[\s\S]*\}/)
    if (m) {
      try { data = JSON.parse(m[0]) } catch { /* ignore */ }
    }
  }

  if (!data) return { type: 'raw' }

  // 表格化：数组里每个对象有相同 keys
  if (Array.isArray(data) && data.length && typeof data[0] === 'object') {
    const cols = Array.from(new Set(data.flatMap(o => Object.keys(o))))
    const rows = data.map(o => {
      const r = {}
      cols.forEach(c => { r[c] = o[c] })
      return r
    })
    return { type: 'json_table', rows, columns: cols }
  }

  // KV 列表：单对象
  if (typeof data === 'object' && !Array.isArray(data)) {
    return {
      type: 'list_kv',
      items: Object.entries(data).slice(0, 20)
    }
  }

  return { type: 'raw' }
})
</script>

<style scoped>
.obs-card { font-size: 12px; }
.obs-raw {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-all;
  font-family: ui-monospace, monospace;
  background: #f5f7fa;
  padding: 10px;
  border-radius: 6px;
}
.kv-list {
  list-style: none;
  padding: 0;
  margin: 0;
}
.kv-list li {
  padding: 4px 0;
  border-bottom: 1px dashed #e8ecf4;
}
.kv-list li:last-child { border-bottom: none; }
</style>
