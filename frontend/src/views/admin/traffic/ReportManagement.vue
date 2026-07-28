<template>
  <div class="reports-page">
    <div class="page-header">
      <h2><el-icon><Document /></el-icon> 日报管理</h2>
      <el-button type="primary" plain @click="triggerGenerate" :loading="generating">
        <el-icon><Plus /></el-icon>
        立即生成
      </el-button>
    </div>

    <!-- 筛选 -->
    <div class="filter-bar">
      <el-form :inline="true" size="small">
        <el-form-item label="日期">
          <el-date-picker
            v-model="filter.date"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="全部日期"
            style="width: 150px"
          />
        </el-form-item>
        <el-form-item label="范围">
          <el-select v-model="filter.scope" placeholder="全部" clearable style="width: 110px">
            <el-option label="单路口" value="single" />
            <el-option label="全路口" value="all" />
          </el-select>
        </el-form-item>
        <el-form-item label="路口">
          <el-input v-model="filter.intersection_id" placeholder="路口ID" style="width: 130px" />
        </el-form-item>
        <el-form-item label="来源">
          <el-select v-model="filter.generated_by" placeholder="全部" clearable style="width: 110px">
            <el-option label="大级" value="big" />
            <el-option label="中级" value="medium" />
            <el-option label="手动" value="manual" />
            <el-option label="用户" value="user" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button @click="loadReports">查询</el-button>
          <el-button @click="resetFilter">重置</el-button>
        </el-form-item>
      </el-form>
    </div>

    <!-- 报表列表 -->
    <div class="reports-list" v-loading="loading">
      <div v-for="r in reports" :key="r.id" class="report-card">
        <div class="card-top">
          <div class="left">
            <el-icon class="report-icon"><Document /></el-icon>
            <div>
              <div class="report-title">
                {{ r.report_date }} - {{ r.scope === 'all' ? '全路口日报' : `${r.intersection_id || '路口'}日报` }}
              </div>
              <div class="report-meta">
                <el-tag size="small" :type="scopeType(r.scope)">
                  {{ r.scope === 'all' ? '全' : '单' }}
                </el-tag>
                <span v-if="r.generated_by" class="meta-source">
                  来源: <b>{{ sourceLabel(r.generated_by) }}</b>
                </span>
                <span class="meta-points">数据点: {{ r.data_points || 0 }}</span>
                <span class="meta-time">{{ formatTime(r.generated_at) }}</span>
              </div>
            </div>
          </div>
          <div class="right">
            <el-button size="small" type="primary" plain @click="onPreview(r)">
              <el-icon><View /></el-icon>
              预览
            </el-button>
            <el-button size="small" type="success" plain @click="onDownload(r)">
              <el-icon><Download /></el-icon>
              下载
            </el-button>
            <el-button size="small" type="danger" plain @click="onDelete(r)">
              <el-icon><Delete /></el-icon>
              删除
            </el-button>
          </div>
        </div>
        <div v-if="r.summary" class="report-summary">{{ r.summary }}</div>
      </div>

      <div v-if="!reports.length && !loading" class="empty">
        暂无日报 - 点击右上角"立即生成"开始
      </div>
    </div>

    <!-- 预览 dialog -->
    <el-dialog
      v-model="previewVisible"
      :title="previewTitle"
      width="75%"
      :close-on-click-modal="false"
      class="preview-dialog"
    >
      <div v-loading="previewLoading" class="preview-body">
        <MarkdownView v-if="previewContent" :content="previewContent" theme="light" />
        <div v-else class="preview-empty">暂无内容</div>
      </div>
      <template #footer>
        <el-button @click="previewVisible = false">关闭</el-button>
        <el-button type="primary" @click="onDownload(previewReport)">下载此文件</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Document, Plus, View, Download, Delete } from '@element-plus/icons-vue'
import MarkdownView from '@/components/AgentChat/MarkdownView.vue'
import {
  agentV3ListReports,
  agentV3PreviewReport,
  agentV3DeleteReport,
  agentV3DownloadReport,
  agentV3Trigger,
} from '@/api/agent'

const loading = ref(false)
const generating = ref(false)
const reports = ref([])

const filter = reactive({
  date: '',
  scope: '',
  intersection_id: '',
  generated_by: '',
})

const previewVisible = ref(false)
const previewReport = ref(null)
const previewContent = ref('')
const previewLoading = ref(false)

const previewTitle = ref('')

onMounted(() => loadReports())

async function loadReports() {
  loading.value = true
  try {
    const params = { limit: 100 }
    if (filter.date) params.report_date = filter.date
    if (filter.scope) params.scope = filter.scope
    if (filter.intersection_id) params.intersection_id = filter.intersection_id
    if (filter.generated_by) params.generated_by = filter.generated_by
    const res = await agentV3ListReports(params)
    if (res.success) reports.value = res.reports || []
  } catch (e) {
    ElMessage.error('加载失败: ' + e.message)
  } finally {
    loading.value = false
  }
}

async function triggerGenerate() {
  generating.value = true
  try {
    const res = await agentV3Trigger('medium', '请生成当前全路口日报')
    if (res.success) {
      ElMessage.success('已触发大级巡检生成日报')
      setTimeout(loadReports, 5000)
    }
  } catch (e) {
    ElMessage.error('生成失败: ' + e.message)
  } finally {
    generating.value = false
  }
}

async function onPreview(r) {
  previewReport.value = r
  previewTitle.value = `${r.report_date} ${r.scope === 'all' ? '全路口' : (r.intersection_id || '路口')}日报预览`
  previewVisible.value = true
  previewLoading.value = true
  previewContent.value = ''
  try {
    const res = await agentV3PreviewReport(r.id)
    previewContent.value = res.content || ''
  } catch (e) {
    previewContent.value = `读取失败: ${e.message}`
  } finally {
    previewLoading.value = false
  }
}

async function onDownload(r) {
  try {
    const fileName = `${r.report_date}_${r.scope}_${r.intersection_id || 'all'}.md`
    await agentV3DownloadReport(r.id, fileName)
    ElMessage.success('下载已开始')
  } catch (e) {
    ElMessage.error('下载失败: ' + e.message)
  }
}

async function onDelete(r) {
  try {
    await ElMessageBox.confirm(
      `确认删除 ${r.report_date} 的日报？本地文件也会一并删除。`,
      '确认',
      { type: 'warning' }
    )
    const res = await agentV3DeleteReport(r.id)
    if (res.success) {
      ElMessage.success('已删除')
      loadReports()
    }
  } catch (e) {
    if (e === 'cancel') return
    ElMessage.error('删除失败: ' + e.message)
  }
}

function resetFilter() {
  filter.date = ''
  filter.scope = ''
  filter.intersection_id = ''
  filter.generated_by = ''
  loadReports()
}

function scopeType(s) {
  return s === 'all' ? 'success' : 'info'
}

function sourceLabel(t) {
  return { big: '大级巡检', medium: '中级巡检', small: '小型巡检', manual: '手动', user: '用户' }[t] || t
}

function formatTime(t) {
  if (!t) return ''
  // 2026-07-25：直接给显示时间 +8 小时（Asia/Shanghai 偏移）
  // 不用 toLocaleString 的 timeZone，避免 HMR 缓存/容器时区差异导致渲染失败
  const d = new Date(t)
  if (isNaN(d.getTime())) return ''
  const shifted = new Date(d.getTime() + 8 * 60 * 60 * 1000)
  const MM = String(shifted.getUTCMonth() + 1).padStart(2, '0')
  const DD = String(shifted.getUTCDate()).padStart(2, '0')
  const hh = String(shifted.getUTCHours()).padStart(2, '0')
  const mm = String(shifted.getUTCMinutes()).padStart(2, '0')
  return `${MM}-${DD} ${hh}:${mm}`
}
</script>

<style scoped>
/* ===== 页面整体（浅色主题） ===== */
.reports-page {
  padding: 16px;
  max-width: 1280px;
  margin: 0 auto;
  color: #1f2937;
  font-size: 16.5px; /* 放大 1.5 倍: 基准 11px → 16.5px */
}

/* ===== 头部 ===== */
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid #e5e7eb;
}
.page-header h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: #0369a1;
  font-size: 24px; /* 16px × 1.5 */
}

/* ===== 筛选栏（浅色） ===== */
.filter-bar {
  background: #f8fafc;
  border: 1px solid #e5e7eb;
  padding: 14px 18px;
  margin-bottom: 16px;
  font-size: 15px;
}

/* ===== 日报卡片列表（浅色） ===== */
.reports-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.report-card {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-left: 4px solid #0ea5e9;
  padding: 14px 18px;
  font-size: 15px;
}

.card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.card-top .left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1;
  min-width: 0;
}

.report-icon {
  color: #0ea5e9;
  font-size: 28px; /* 24px × 1.5 */
  flex-shrink: 0;
}

.report-title {
  font-size: 19.5px; /* 13px × 1.5 */
  font-weight: 700;
  color: #0f172a; /* 标题深色，完全可见 */
  line-height: 1.4;
}

.report-meta {
  margin-top: 6px;
  display: flex;
  gap: 14px;
  align-items: center;
  font-size: 15px; /* 10px × 1.5 */
  color: #475569;
}

.meta-source b { color: #1f2937; font-size: 15px; font-weight: 600; }

.report-summary {
  margin-top: 10px;
  font-size: 16.5px; /* 11px × 1.5 */
  color: #475569;
  border-top: 1px solid #f1f5f9;
  padding-top: 10px;
  line-height: 1.6;
}

/* ===== 空状态 ===== */
.empty {
  text-align: center;
  padding: 60px 20px;
  color: #94a3b8;
  font-size: 16.5px;
}

/* ===== 预览 dialog（浅色） ===== */
.preview-dialog {
  font-size: 16.5px;
}

.preview-body {
  min-height: 400px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  overflow: hidden;
  padding: 24px 28px;
}

.preview-empty {
  padding: 40px;
  text-align: center;
  color: #94a3b8;
  font-size: 16.5px;
}

/* 预览容器：白底、浅边框、内边距、字号放大 */
.preview-body {
  min-height: 400px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  padding: 24px 28px;
  font-size: 16.5px;
  line-height: 1.7;
}

/* Dialog 去圆角 */
:deep(.el-dialog) {
  border-radius: 0 !important;
}
:deep(.preview-dialog .el-dialog) {
  background: #ffffff;
}
</style>
