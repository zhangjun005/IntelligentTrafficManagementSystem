<template>
  <div class="coordinator-dashboard">
    <!-- 角色头部信息 -->
    <div class="role-header">
      <div class="role-badge">
        <span class="role-icon">👷</span>
        <span class="role-label">实地协调员</span>
      </div>
      <div class="header-stats">
        <div class="stat-item">
          <span class="stat-value">12</span>
          <span class="stat-label">待处理任务</span>
        </div>
        <div class="stat-item">
          <span class="stat-value">5</span>
          <span class="stat-label">进行中</span>
        </div>
      </div>
    </div>

    <!-- 快捷操作区域 -->
    <div class="quick-actions">
      <div class="action-card primary">
        <span class="action-icon">📝</span>
        <span class="action-text">上报问题</span>
      </div>
      <div class="action-card">
        <span class="action-icon">📍</span>
        <span class="action-text">巡查签到</span>
      </div>
      <div class="action-card">
        <span class="action-icon">📋</span>
        <span class="action-text">任务清单</span>
      </div>
      <div class="action-card">
        <span class="action-icon">📞</span>
        <span class="action-text">紧急联系</span>
      </div>
    </div>

    <!-- 任务列表区域 -->
    <div class="section">
      <div class="section-header">
        <h3>我的任务</h3>
        <span class="more-btn">查看全部 →</span>
      </div>
      <div class="task-list">
        <div class="task-item" v-for="task in tasks" :key="task.id">
          <div class="task-priority" :class="task.priority"></div>
          <div class="task-content">
            <div class="task-title">{{ task.title }}</div>
            <div class="task-meta">
              <span class="task-location">📍 {{ task.location }}</span>
              <span class="task-deadline">⏰ {{ task.deadline }}</span>
            </div>
          </div>
          <div class="task-status" :class="task.status">{{ getStatusText(task.status) }}</div>
        </div>
      </div>
    </div>

    <!-- 问题上报区域 -->
    <div class="section">
      <div class="section-header">
        <h3>最近上报</h3>
        <span class="more-btn">查看全部 →</span>
      </div>
      <div class="issue-list">
        <div class="issue-item" v-for="issue in issues" :key="issue.id">
          <div class="issue-header">
            <span class="issue-type">{{ issue.type }}</span>
            <span class="issue-time">{{ issue.time }}</span>
          </div>
          <div class="issue-content">{{ issue.content }}</div>
          <div class="issue-footer">
            <span class="issue-location">📍 {{ issue.location }}</span>
            <span class="issue-status" :class="issue.status">{{ issue.statusText }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 巡查记录区域 -->
    <div class="section">
      <div class="section-header">
        <h3>巡查记录</h3>
        <span class="more-btn">查看全部 →</span>
      </div>
      <div class="inspection-list">
        <div class="inspection-item" v-for="record in inspections" :key="record.id">
          <div class="inspection-icon">✓</div>
          <div class="inspection-info">
            <div class="inspection-title">{{ record.title }}</div>
            <div class="inspection-detail">{{ record.detail }}</div>
          </div>
          <div class="inspection-time">{{ record.time }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref } from 'vue'

export default {
  name: 'CoordinatorDashboard',
  setup() {
    // 任务列表
    const tasks = ref([
      {
        id: 1,
        title: '人民路与解放路路口信号灯检查',
        location: '人民路-解放路',
        deadline: '今日 18:00',
        priority: 'high',
        status: 'pending',
        statusText: '待处理'
      },
      {
        id: 2,
        title: '长江路段交通标线核查',
        location: '长江路',
        deadline: '明日 12:00',
        priority: 'normal',
        status: 'ongoing',
        statusText: '进行中'
      },
      {
        id: 3,
        title: '高峰期路口疏导',
        location: '中心广场路口',
        deadline: '今日 17:30',
        priority: 'high',
        status: 'pending',
        statusText: '待处理'
      }
    ])

    // 上报问题列表
    const issues = ref([
      {
        id: 1,
        type: '设施损坏',
        time: '2小时前',
        content: '解放路与中山路路口信号灯左侧箭头灯不亮',
        location: '解放路-中山路',
        status: 'pending',
        statusText: '待处理'
      },
      {
        id: 2,
        type: '交通拥堵',
        time: '4小时前',
        content: '早高峰期间长江路南向北方向严重拥堵',
        location: '长江路南段',
        status: 'resolved',
        statusText: '已解决'
      }
    ])

    // 巡查记录
    const inspections = ref([
      {
        id: 1,
        title: '建设路巡查',
        detail: '未发现异常，交通设施运行正常',
        time: '今天 09:30'
      },
      {
        id: 2,
        title: '和平路巡查',
        detail: '发现一处标线模糊，已记录上报',
        time: '今天 08:15'
      }
    ])

    // 获取状态文本
    const getStatusText = (status) => {
      const statusMap = {
        pending: '待处理',
        ongoing: '进行中',
        completed: '已完成',
        resolved: '已解决'
      }
      return statusMap[status] || status
    }

    return {
      tasks,
      issues,
      inspections,
      getStatusText
    }
  }
}
</script>

<style scoped>
.coordinator-dashboard {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* 角色头部 */
.role-header {
  background: linear-gradient(135deg, #3498db 0%, #2980b9 100%);
  border-radius: 16px;
  padding: 20px;
  color: white;
}

.role-badge {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}

.role-icon {
  font-size: 24px;
}

.role-label {
  font-size: 18px;
  font-weight: 600;
}

.header-stats {
  display: flex;
  gap: 20px;
}

.stat-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
}

.stat-label {
  font-size: 12px;
  opacity: 0.9;
}

/* 快捷操作 */
.quick-actions {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.action-card {
  background: white;
  border-radius: 12px;
  padding: 14px 8px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  cursor: pointer;
  transition: all 0.2s;
}

.action-card:active {
  transform: scale(0.95);
}

.action-card.primary {
  background: linear-gradient(135deg, #3498db 0%, #2980b9 100%);
  color: white;
}

.action-icon {
  font-size: 24px;
}

.action-text {
  font-size: 11px;
  font-weight: 500;
}

/* 通用区域样式 */
.section {
  background: white;
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.section-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #333;
}

.more-btn {
  font-size: 12px;
  color: #3498db;
  cursor: pointer;
}

/* 任务列表 */
.task-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.task-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  background: #f9f9f9;
  border-radius: 10px;
}

.task-priority {
  width: 4px;
  height: 40px;
  border-radius: 2px;
}

.task-priority.high {
  background: #e74c3c;
}

.task-priority.normal {
  background: #3498db;
}

.task-content {
  flex: 1;
}

.task-title {
  font-size: 14px;
  font-weight: 500;
  color: #333;
  margin-bottom: 6px;
}

.task-meta {
  display: flex;
  gap: 12px;
  font-size: 11px;
  color: #999;
}

.task-status {
  font-size: 11px;
  padding: 4px 10px;
  border-radius: 10px;
}

.task-status.pending {
  background: #fff4e5;
  color: #f39c12;
}

.task-status.ongoing {
  background: #e6f7ed;
  color: #27ae60;
}

/* 问题列表 */
.issue-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.issue-item {
  padding: 12px;
  background: #f9f9f9;
  border-radius: 10px;
}

.issue-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.issue-type {
  font-size: 12px;
  font-weight: 600;
  color: #3498db;
}

.issue-time {
  font-size: 11px;
  color: #999;
}

.issue-content {
  font-size: 13px;
  color: #333;
  margin-bottom: 8px;
  line-height: 1.4;
}

.issue-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.issue-location {
  font-size: 11px;
  color: #999;
}

.issue-status {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
}

.issue-status.pending {
  background: #fff4e5;
  color: #f39c12;
}

.issue-status.resolved {
  background: #e6f7ed;
  color: #27ae60;
}

/* 巡查记录 */
.inspection-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.inspection-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  background: #f9f9f9;
  border-radius: 10px;
}

.inspection-icon {
  width: 32px;
  height: 32px;
  background: #e6f7ed;
  color: #27ae60;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: 700;
}

.inspection-info {
  flex: 1;
}

.inspection-title {
  font-size: 14px;
  font-weight: 500;
  color: #333;
  margin-bottom: 4px;
}

.inspection-detail {
  font-size: 12px;
  color: #999;
}

.inspection-time {
  font-size: 11px;
  color: #999;
}
</style>
