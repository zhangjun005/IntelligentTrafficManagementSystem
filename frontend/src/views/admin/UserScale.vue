<template>
  <div class="user-scale-container">
    <!-- 用户统计卡片区域 -->
    <el-row :gutter="20" class="stat-cards-row">
      <el-col :xs="24" :sm="12" :lg="6" v-for="(stat, index) in statisticsData" :key="index">
        <div class="stat-card" :class="'stat-card-' + stat.type">
          <div class="stat-card-icon-wrapper">
            <el-icon class="stat-card-icon">
              <component :is="stat.icon" />
            </el-icon>
          </div>
          <div class="stat-card-content">
            <div class="stat-card-label">{{ stat.title }}</div>
            <div class="stat-card-value">
              <span class="stat-value">{{ stat.value }}</span>
              <span class="stat-suffix">{{ stat.suffix }}</span>
            </div>
            <div class="stat-card-trend" :class="stat.trend >= 0 ? 'trend-up' : 'trend-down'">
              <el-icon v-if="stat.trend >= 0"><component :is="'Top'" /></el-icon>
              <el-icon v-else><component :is="'Bottom'" /></el-icon>
              <span>{{ Math.abs(stat.trend) }}%</span>
              <span class="trend-text">较上周</span>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 图表区域 -->
    <el-row :gutter="20" class="charts-row">
      <!-- 用户增长趋势图 -->
      <el-col :xs="24" :lg="16">
        <div class="chart-card">
          <div class="chart-header">
            <h3>用户增长趋势</h3>
            <div class="chart-actions">
              <el-radio-group v-model="trendTimeRange" size="small">
                <el-radio-button label="week">本周</el-radio-button>
                <el-radio-button label="month">本月</el-radio-button>
                <el-radio-button label="year">本年</el-radio-button>
              </el-radio-group>
            </div>
          </div>
          <div class="chart-body">
            <div ref="trendChartRef" class="trend-chart"></div>
          </div>
        </div>
      </el-col>

      <!-- 用户分布饼图 -->
      <el-col :xs="24" :lg="8">
        <div class="chart-card">
          <div class="chart-header">
            <h3>用户角色分布</h3>
          </div>
          <div class="chart-body">
            <div ref="pieChartRef" class="pie-chart"></div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 第二行图表 -->
    <el-row :gutter="20" class="charts-row">
      <!-- 用户活跃时段 -->
      <el-col :xs="24" :lg="12">
        <div class="chart-card">
          <div class="chart-header">
            <h3>用户活跃时段分布</h3>
          </div>
          <div class="chart-body">
            <div ref="barChartRef" class="bar-chart"></div>
          </div>
        </div>
      </el-col>

      <!-- 用户留存率 -->
      <el-col :xs="24" :lg="12">
        <div class="chart-card">
          <div class="chart-header">
            <h3>用户留存率</h3>
          </div>
          <div class="chart-body">
            <div ref="lineChartRef" class="line-chart"></div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 用户列表 -->
    <el-row :gutter="20" class="user-list-row">
      <el-col :span="24">
        <div class="chart-card">
          <div class="chart-header">
            <h3>最新注册用户</h3>
            <el-button type="primary" size="small" @click="viewAllUsers">查看全部</el-button>
          </div>
          <div class="chart-body">
            <el-table :data="latestUsers" stripe style="width: 100%">
              <el-table-column prop="username" label="用户名" width="150" />
              <el-table-column prop="role" label="角色" width="120">
                <template #default="scope">
                  <el-tag :type="getRoleTagType(scope.row.role)">
                    {{ getRoleLabel(scope.row.role) }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="email" label="邮箱" />
              <el-table-column prop="registerTime" label="注册时间" width="180" />
              <el-table-column prop="lastLogin" label="最后登录" width="180" />
              <el-table-column prop="status" label="状态" width="100">
                <template #default="scope">
                  <el-tag :type="scope.row.status === 'active' ? 'success' : 'danger'">
                    {{ scope.row.status === 'active' ? '活跃' : '离线' }}
                  </el-tag>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch, reactive } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'

const router = useRouter()

// 统计数据
const statisticsData = reactive([
  {
    title: '用户总数',
    value: 10240,
    suffix: '人',
    icon: 'User',
    type: 'total',
    trend: 12.5
  },
  {
    title: '活跃用户',
    value: 8567,
    suffix: '人',
    icon: 'UserFilled',
    type: 'active',
    trend: 8.2
  },
  {
    title: '新增用户',
    value: 328,
    suffix: '人',
    icon: 'Plus',
    type: 'new',
    trend: 15.3
  },
  {
    title: '流失用户',
    value: 28,
    suffix: '人',
    icon: 'Delete',
    type: 'lost',
    trend: -3.5
  }
])

// 时间范围选择
const trendTimeRange = ref('week')

// 最新用户列表
const latestUsers = ref([
  {
    username: 'admin',
    role: 'super_admin',
    email: 'admin@example.com',
    registerTime: '2026-03-20 10:30:00',
    lastLogin: '2026-03-23 09:15:00',
    status: 'active'
  },
  {
    username: 'zhang_san',
    role: 'field_coordinator',
    email: 'zhang@example.com',
    registerTime: '2026-03-19 14:20:00',
    lastLogin: '2026-03-23 08:45:00',
    status: 'active'
  },
  {
    username: 'li_si',
    role: 'operator',
    email: 'li@example.com',
    registerTime: '2026-03-18 09:00:00',
    lastLogin: '2026-03-22 17:30:00',
    status: 'active'
  },
  {
    username: 'wang_wu',
    role: 'viewer',
    email: 'wang@example.com',
    registerTime: '2026-03-17 16:45:00',
    lastLogin: '2026-03-21 12:00:00',
    status: 'inactive'
  }
])

// 图表引用
const trendChartRef = ref(null)
const pieChartRef = ref(null)
const barChartRef = ref(null)
const lineChartRef = ref(null)

// 图表实例
let trendChart = null
let pieChart = null
let barChart = null
let lineChart = null

// 获取角色标签类型
const getRoleTagType = (role) => {
  const typeMap = {
    super_admin: 'danger',
    field_coordinator: 'warning',
    operator: 'success',
    viewer: 'info'
  }
  return typeMap[role] || 'info'
}

// 获取角色标签
const getRoleLabel = (role) => {
  const labelMap = {
    super_admin: '超级管理员',
    field_coordinator: '现场协调员',
    operator: '操作员',
    viewer: '查看者'
  }
  return labelMap[role] || role
}

// 查看全部用户
const viewAllUsers = () => {
  router.push('/admin/users')
}

// 初始化趋势图
const initTrendChart = () => {
  if (!trendChartRef.value) return

  trendChart = echarts.init(trendChartRef.value)

  const weekData = {
    xAxis: ['周一', '周二', '周三', '周四', '周五', '周六', '周日'],
    newUsers: [45, 52, 61, 48, 72, 85, 93],
    totalUsers: [9800, 9852, 9913, 9961, 10033, 10118, 10211]
  }

  const monthData = {
    xAxis: Array.from({ length: 30 }, (_, i) => `${i + 1}日`),
    newUsers: Array.from({ length: 30 }, () => Math.floor(Math.random() * 50) + 30),
    totalUsers: Array.from({ length: 30 }, (_, i) => 9500 + i * 25)
  }

  const yearData = {
    xAxis: ['1月', '2月', '3月', '4月', '5月', '6月', '7月', '8月', '9月', '10月', '11月', '12月'],
    newUsers: [280, 320, 290, 350, 380, 420, 450, 480, 520, 560, 600, 650],
    totalUsers: [7800, 8120, 8410, 8760, 9140, 9560, 10010, 10490, 11010, 11570, 12170, 12820]
  }

  const dataMap = {
    week: weekData,
    month: monthData,
    year: yearData
  }

  const currentData = dataMap[trendTimeRange.value]

  const option = {
    tooltip: {
      trigger: 'axis',
      axisPointer: {
        type: 'cross'
      }
    },
    legend: {
      data: ['新增用户', '总用户数'],
      bottom: 10
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      top: '10%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: currentData.xAxis,
      axisLabel: {
        interval: trendTimeRange.value === 'month' ? 4 : 0
      }
    },
    yAxis: [
      {
        type: 'value',
        name: '新增用户',
        min: 0,
        axisLabel: {
          formatter: '{value}'
        }
      },
      {
        type: 'value',
        name: '总用户数',
        min: 0,
        axisLabel: {
          formatter: '{value}'
        }
      }
    ],
    series: [
      {
        name: '新增用户',
        type: 'line',
        smooth: true,
        data: currentData.newUsers,
        itemStyle: {
          color: '#409EFF'
        },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(64, 158, 255, 0.3)' },
            { offset: 1, color: 'rgba(64, 158, 255, 0.05)' }
          ])
        }
      },
      {
        name: '总用户数',
        type: 'line',
        smooth: true,
        yAxisIndex: 1,
        data: currentData.totalUsers,
        itemStyle: {
          color: '#67C23A'
        },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(103, 194, 58, 0.3)' },
            { offset: 1, color: 'rgba(103, 194, 58, 0.05)' }
          ])
        }
      }
    ]
  }

  trendChart.setOption(option)
}

// 初始化饼图
const initPieChart = () => {
  if (!pieChartRef.value) return

  pieChart = echarts.init(pieChartRef.value)

  const option = {
    tooltip: {
      trigger: 'item',
      formatter: '{a} <br/>{b}: {c} ({d}%)'
    },
    legend: {
      orient: 'vertical',
      right: 10,
      top: 'center',
      data: ['超级管理员', '现场协调员', '操作员', '查看者']
    },
    series: [
      {
        name: '用户角色',
        type: 'pie',
        radius: ['40%', '70%'],
        center: ['35%', '50%'],
        avoidLabelOverlap: false,
        itemStyle: {
          borderRadius: 10,
          borderColor: '#fff',
          borderWidth: 2
        },
        label: {
          show: false,
          position: 'center'
        },
        emphasis: {
          label: {
            show: true,
            fontSize: 16,
            fontWeight: 'bold'
          }
        },
        labelLine: {
          show: false
        },
        data: [
          { value: 5, name: '超级管理员', itemStyle: { color: '#F56C6C' } },
          { value: 128, name: '现场协调员', itemStyle: { color: '#E6A23C' } },
          { value: 892, name: '操作员', itemStyle: { color: '#67C23A' } },
          { value: 9215, name: '查看者', itemStyle: { color: '#409EFF' } }
        ]
      }
    ]
  }

  pieChart.setOption(option)
}

// 初始化柱状图
const initBarChart = () => {
  if (!barChartRef.value) return

  barChart = echarts.init(barChartRef.value)

  const option = {
    tooltip: {
      trigger: 'axis',
      axisPointer: {
        type: 'shadow'
      }
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '3%',
      top: '10%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      data: ['0-6', '6-9', '9-12', '12-14', '14-18', '18-21', '21-24'],
      axisLabel: {
        formatter: '{value}时'
      }
    },
    yAxis: {
      type: 'value',
      axisLabel: {
        formatter: '{value}人'
      }
    },
    series: [
      {
        name: '活跃用户数',
        type: 'bar',
        barWidth: '50%',
        data: [234, 1256, 2345, 1890, 2134, 2567, 876],
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#83bff6' },
            { offset: 1, color: '#188df0' }
          ])
        }
      }
    ]
  }

  barChart.setOption(option)
}

// 初始化折线图
const initLineChart = () => {
  if (!lineChartRef.value) return

  lineChart = echarts.init(lineChartRef.value)

  const option = {
    tooltip: {
      trigger: 'axis'
    },
    legend: {
      data: ['次日留存', '7日留存', '30日留存'],
      bottom: 10
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      top: '10%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: ['第1天', '第2天', '第3天', '第4天', '第5天', '第6天', '第7天']
    },
    yAxis: {
      type: 'value',
      axisLabel: {
        formatter: '{value}%'
      }
    },
    series: [
      {
        name: '次日留存',
        type: 'line',
        smooth: true,
        data: [100, 68, 55, 48, 42, 38, 35],
        itemStyle: { color: '#409EFF' }
      },
      {
        name: '7日留存',
        type: 'line',
        smooth: true,
        data: [100, 52, 42, 36, 32, 28, 25],
        itemStyle: { color: '#67C23A' }
      },
      {
        name: '30日留存',
        type: 'line',
        smooth: true,
        data: [100, 45, 38, 32, 28, 24, 22],
        itemStyle: { color: '#E6A23C' }
      }
    ]
  }

  lineChart.setOption(option)
}

// 窗口调整
const handleResize = () => {
  trendChart?.resize()
  pieChart?.resize()
  barChart?.resize()
  lineChart?.resize()
}

// 监听时间范围变化
watch(trendTimeRange, () => {
  initTrendChart()
})

// 生命周期
onMounted(() => {
  initTrendChart()
  initPieChart()
  initBarChart()
  initLineChart()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose()
  pieChart?.dispose()
  barChart?.dispose()
  lineChart?.dispose()
})
</script>

<style scoped>
.user-scale-container {
  padding: 20px;
  background-color: #f0f2f5;
  min-height: calc(100vh - 130px);
  overflow-y: visible;
  box-sizing: border-box;
}

/* 统计卡片样式 */
.stat-cards-row {
  margin-bottom: 20px;
}

.stat-card {
  display: flex;
  align-items: center;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  transition: all 0.3s ease;
  cursor: pointer;
  margin-bottom: 20px;
}

.stat-card:hover {
  transform: translateY(-5px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.stat-card-icon-wrapper {
  width: 70px;
  height: 70px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 20px;
  transition: all 0.3s ease;
}

.stat-card-icon {
  font-size: 32px;
}

.stat-card-total .stat-card-icon-wrapper {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: #fff;
}

.stat-card-active .stat-card-icon-wrapper {
  background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
  color: #fff;
}

.stat-card-new .stat-card-icon-wrapper {
  background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
  color: #fff;
}

.stat-card-lost .stat-card-icon-wrapper {
  background: linear-gradient(135deg, #fa709a 0%, #fee140 100%);
  color: #fff;
}

.stat-card-content {
  flex: 1;
}

.stat-card-label {
  font-size: 14px;
  color: #909399;
  margin-bottom: 8px;
}

.stat-card-value {
  display: flex;
  align-items: baseline;
  margin-bottom: 8px;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
  margin-right: 4px;
}

.stat-suffix {
  font-size: 14px;
  color: #909399;
}

.stat-card-trend {
  display: flex;
  align-items: center;
  font-size: 12px;
}

.trend-up {
  color: #67C23A;
}

.trend-down {
  color: #F56C6C;
}

.trend-text {
  margin-left: 8px;
  color: #909399;
}

/* 图表卡片样式 */
.charts-row {
  margin-bottom: 20px;
}

.chart-card {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  margin-bottom: 20px;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  padding-bottom: 15px;
  border-bottom: 1px solid #f0f0f0;
}

.chart-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.chart-actions {
  display: flex;
  gap: 10px;
}

.chart-body {
  min-height: 300px;
}

.trend-chart,
.pie-chart,
.bar-chart,
.line-chart {
  width: 100%;
  height: 300px;
}

/* 用户列表样式 */
.user-list-row {
  margin-bottom: 20px;
}

.chart-card :deep(.el-table) {
  border-radius: 4px;
  overflow: hidden;
}

.chart-card :deep(.el-table th) {
  background-color: #fafafa;
  color: #606266;
  font-weight: 600;
}

/* 响应式调整 */
@media (max-width: 768px) {
  .stat-card {
    padding: 15px;
  }

  .stat-card-icon-wrapper {
    width: 50px;
    height: 50px;
    margin-right: 15px;
  }

  .stat-card-icon {
    font-size: 24px;
  }

  .stat-value {
    font-size: 22px;
  }

  .chart-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }
}
</style>
