<template>
  <div class="report-container">
    <el-card class="filter-card">
      <div class="filter-row">
        <el-form :inline="true" :model="filterForm">
          <el-form-item label="报告类型">
            <el-select v-model="filterForm.reportType" @change="onTypeChange">
              <el-option label="日报" value="daily" />
              <el-option label="周报" value="weekly" />
              <el-option label="月报" value="monthly" />
            </el-select>
          </el-form-item>

          <el-form-item v-if="filterForm.reportType === 'daily'" label="选择日期">
            <el-date-picker
              v-model="filterForm.date"
              type="date"
              placeholder="选择日期"
              format="YYYY-MM-DD"
              value-format="YYYY-MM-DD"
            />
          </el-form-item>

          <el-form-item v-else label="日期范围">
            <el-date-picker
              v-model="filterForm.dateRange"
              type="daterange"
              range-separator="至"
              start-placeholder="开始日期"
              end-placeholder="结束日期"
              format="YYYY-MM-DD"
              value-format="YYYY-MM-DD"
            />
          </el-form-item>

          <el-form-item label="路口筛选">
            <el-select v-model="filterForm.intersectionId" clearable placeholder="全部路口">
              <el-option
                v-for="item in intersections"
                :key="item.id"
                :label="item.name"
                :value="item.id"
              />
            </el-select>
          </el-form-item>
        </el-form>

        <el-button type="primary" :loading="loading" @click="generateReportData">
          <el-icon><Document /></el-icon>
          生成报告
        </el-button>
      </div>
    </el-card>

    <el-card v-if="reportContent" class="report-card">
      <template #header>
        <div class="card-header">
          <span>
            <el-icon><Document /></el-icon>
            {{ reportTitle }}
          </span>
          <el-button type="primary" text @click="copyReport">
            <el-icon><CopyDocument /></el-icon>
            复制报告
          </el-button>
        </div>
      </template>

      <div class="report-content markdown-body" v-html="renderedReport"></div>
    </el-card>

    <el-empty v-else-if="!loading" description="点击上方按钮生成报告"></el-empty>

    <div v-if="loading" class="loading-overlay">
      <el-icon class="is-loading" :size="40"><Loading /></el-icon>
      <p>正在生成报告，请稍候...</p>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { Document, CopyDocument, Loading } from '@element-plus/icons-vue'
import { generateReport } from '@/api/ai'
import { getIntersections } from '@/api/traffic'
import { ElMessage } from 'element-plus'
import { marked } from 'marked'

const filterForm = ref({
  reportType: 'daily',
  date: '',
  dateRange: [],
  intersectionId: null
})

const loading = ref(false)
const reportContent = ref('')
const intersections = ref([])

const reportTitle = computed(() => {
  const types = { daily: '日报', weekly: '周报', monthly: '月报' }
  return `${types[filterForm.value.reportType]}生成`
})

const renderedReport = computed(() => {
  if (!reportContent.value) return ''
  return marked(reportContent.value)
})

const onTypeChange = () => {
  filterForm.value.date = ''
  filterForm.value.dateRange = []
}

const fetchIntersections = async () => {
  try {
    const response = await getIntersections()
    // API 返回 {total: X, intersections: [...]} 结构
    intersections.value = response?.intersections || response || []
  } catch (error) {
    console.error('获取路口列表失败:', error)
  }
}

const generateReportData = async () => {
  loading.value = true
  reportContent.value = ''

  try {
    const params = {
      intersectionId: filterForm.value.intersectionId,
      includeForecast: true
    }

    if (filterForm.value.reportType === 'daily') {
      params.startDate = filterForm.value.date
      params.endDate = filterForm.value.date
    } else if (filterForm.value.dateRange?.length === 2) {
      params.startDate = filterForm.value.dateRange[0]
      params.endDate = filterForm.value.dateRange[1]
    }

    const response = await generateReport(filterForm.value.reportType, params)
    reportContent.value = response.report

    ElMessage.success('报告生成成功')
  } catch (error) {
    ElMessage.error('报告生成失败: ' + (error.message || '未知错误'))
  } finally {
    loading.value = false
  }
}

const copyReport = async () => {
  try {
    await navigator.clipboard.writeText(reportContent.value)
    ElMessage.success('报告已复制到剪贴板')
  } catch {
    ElMessage.error('复制失败')
  }
}

onMounted(() => {
  fetchIntersections()
})
</script>

<style scoped>
.report-container {
  padding: 20px;
  position: relative;
  min-height: 400px;
}

.filter-card {
  margin-bottom: 20px;
}

.filter-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 15px;
}

.filter-row .el-form {
  flex: 1;
}

.report-card {
  min-height: 400px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-header span {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  font-size: 16px;
}

.report-content {
  padding: 10px;
  line-height: 1.8;
  min-height: 300px;
}

.report-content :deep(h1) {
  font-size: 24px;
  margin: 20px 0 15px;
  border-bottom: 2px solid #409eff;
  padding-bottom: 10px;
}

.report-content :deep(h2) {
  font-size: 20px;
  margin: 18px 0 12px;
  color: #303133;
}

.report-content :deep(h3) {
  font-size: 16px;
  margin: 15px 0 10px;
  color: #606266;
}

.report-content :deep(ul),
.report-content :deep(ol) {
  padding-left: 25px;
}

.report-content :deep(li) {
  margin: 8px 0;
}

.report-content :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 15px 0;
}

.report-content :deep(th),
.report-content :deep(td) {
  border: 1px solid #dcdfe6;
  padding: 10px;
  text-align: left;
}

.report-content :deep(th) {
  background: #f5f7fa;
  font-weight: 600;
}

.loading-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(255, 255, 255, 0.9);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  z-index: 10;
}

.loading-overlay p {
  margin-top: 15px;
  color: #606266;
}
</style>
