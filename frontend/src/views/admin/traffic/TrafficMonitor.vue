<template>
  <div class="traffic-monitor-container">
    <!-- 页面标题和标签切换 -->
    <div class="page-header">
      <h2>车流监控</h2>
      <el-radio-group v-model="activeTab" size="large">
        <el-radio-button label="prediction">
          <el-icon><component :is="'DataLine'" /></el-icon>
          车流量预测
        </el-radio-button>
        <el-radio-button label="statistics">
          <el-icon><component :is="'DataAnalysis'" /></el-icon>
          车流量统计
        </el-radio-button>
        <el-radio-button label="source">
          <el-icon><component :is="'Connection'" /></el-icon>
          数据来源管理
        </el-radio-button>
      </el-radio-group>
    </div>

    <!-- 子页面内容 -->
    <div class="page-content">
      <TrafficPrediction v-if="activeTab === 'prediction'" />
      <TrafficStatistics v-else-if="activeTab === 'statistics'" />
      <IntersectionSourceManage v-else-if="activeTab === 'source'" />
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import TrafficPrediction from './TrafficPrediction.vue'
import TrafficStatistics from './TrafficStatistics.vue'
import IntersectionSourceManage from './IntersectionSourceManage.vue'

const activeTab = ref('prediction')
</script>

<style scoped>
.traffic-monitor-container {
  padding: 20px;
  background-color: #f0f2f5;
  min-height: calc(100vh - 130px);
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.page-header h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: #303133;
}

.page-header .el-radio-group {
  display: flex;
  gap: 10px;
}

.page-header .el-radio-button__content {
  display: flex;
  align-items: center;
  gap: 6px;
}

.page-content {
  min-height: 500px;
}

:deep(.el-radio-button__inner) {
  padding: 12px 24px;
  font-size: 14px;
}

:deep(.el-radio-button__original-radio:checked + .el-radio-button__inner) {
  background-color: #409EFF;
  border-color: #409EFF;
}
</style>
