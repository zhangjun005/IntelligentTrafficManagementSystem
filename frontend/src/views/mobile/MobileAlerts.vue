<template>
  <div class="alerts-page">
    <!-- 告警统计 -->
    <div class="alert-summary">
      <div class="summary-item danger">
        <span class="count">{{ alertStats.danger }}</span>
        <span class="label">危险</span>
      </div>
      <div class="summary-item warning">
        <span class="count">{{ alertStats.congestion }}</span>
        <span class="label">拥堵</span>
      </div>
      <div class="summary-item device">
        <span class="count">{{ alertStats.device }}</span>
        <span class="label">设备</span>
      </div>
      <div class="summary-item info">
        <span class="count">{{ alertStats.violation }}</span>
        <span class="label">违章</span>
      </div>
    </div>

    <!-- 告警列表 -->
    <div class="alert-list">
      <div
        v-for="alert in alertList"
        :key="alert.id"
        class="alert-item"
        :class="getLevelClass(alert.type)"
      >
        <!-- 左侧图标 -->
        <div class="alert-icon-wrap" :class="getLevelClass(alert.type)">
          <el-icon><component :is="getAlertIcon(alert.type)" /></el-icon>
        </div>

        <!-- 右侧内容 -->
        <div class="alert-content">
          <!-- 头部：类型标签 + 时间 -->
          <div class="alert-header">
            <el-tag size="small" :type="getTagType(alert.type)" effect="dark">
              {{ getAlertTitle(alert.type) }}
            </el-tag>
            <span class="alert-time">{{ formatIncidentTime(alert.start_time || alert.timestamp) }}</span>
            <el-tag
              size="small"
              :type="alert.status === 'resolved' ? 'success' : 'danger'"
              style="margin-left: auto;"
            >
              {{ alert.status === 'resolved' ? '已处理' : '活跃' }}
            </el-tag>
          </div>

          <!-- 事故图片（带预览） -->
          <div
            class="alert-images"
            v-if="incidentImages[alert.id] && incidentImages[alert.id].length > 0"
          >
            <div
              v-for="(img, idx) in incidentImages[alert.id].slice(0, 3)"
              :key="img.id || idx"
              class="alert-image-thumb"
            >
              <el-image
                :src="img.file_url"
                :preview-src-list="incidentImages[alert.id].map(i => i.file_url)"
                fit="cover"
                :hide-on-click-modal="true"
                :preview-teleported="true"
                class="thumb-img"
                loading="lazy"
              >
                <template #error>
                  <div class="thumb-error">
                    <el-icon><Picture /></el-icon>
                  </div>
                </template>
              </el-image>
              <div
                v-if="idx === 2 && incidentImages[alert.id].length > 3"
                class="thumb-more"
              >
                +{{ incidentImages[alert.id].length - 3 }}
              </div>
            </div>
          </div>

          <!-- 图片占位（无图时） -->
          <div class="alert-no-image" v-else>
            <el-icon :size="16" color="#c0c4cc"><Picture /></el-icon>
            <span>暂无抓拍图片</span>
          </div>

          <!-- 描述 -->
          <p class="alert-desc" v-if="alert.description">{{ alert.description }}</p>

          <!-- 元信息 -->
          <div class="alert-meta">
            <div class="meta-row" v-if="alert.intersection_id">
              <span class="meta-label">路口</span>
              <span class="meta-value">{{ alert.intersection_name || alert.intersection_id }}</span>
            </div>
            <div class="meta-row" v-if="alert.road_id">
              <span class="meta-label">道路</span>
              <span class="meta-value">{{ alert.road_id }}</span>
            </div>
            <div class="meta-row" v-if="alert.severity">
              <span class="meta-label">严重程度</span>
              <span class="meta-value">{{ getSeverityLabel(alert.severity) }}</span>
            </div>
            <div class="meta-row" v-if="alert.source">
              <span class="meta-label">来源</span>
              <span class="meta-value">{{ alert.source }}</span>
            </div>
          </div>

          <!-- 操作按钮 -->
          <div class="alert-actions" v-if="alert.status !== 'resolved'">
            <el-button
              size="small"
              type="primary"
              plain
              :loading="alert._resolving"
              @click="resolveAlert(alert)"
            >
              标记已处理
            </el-button>
          </div>
        </div>
      </div>

      <div v-if="alertList.length === 0 && !loading" class="empty-tips">
        <el-icon :size="40" color="#67C23A"><CircleCheck /></el-icon>
        <p>暂无活跃告警</p>
        <span>摄像头检测到事故后将在此自动显示现场证据</span>
      </div>
    </div>

    <!-- 加载状态 -->
    <div v-if="loading" class="loading-tips">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>加载中...</span>
    </div>
  </div>
</template>

<script>
import { ref, onMounted, onUnmounted, computed } from 'vue'
import {
  WarningFilled, Warning, Odometer, DocumentDelete,
  Loading, Picture, CircleCheck
} from '@element-plus/icons-vue'
import { getActiveIncidents, getIncidentImages } from '@/api/signal'

export default {
  name: 'MobileAlerts',
  components: {
    WarningFilled, Warning, Odometer, DocumentDelete,
    Loading, Picture, CircleCheck
  },
  setup() {
    const loading = ref(false)
    const alertList = ref([])
    const incidentImages = ref({})

    // 按类型统计
    const alertStats = computed(() => ({
      danger: alertList.value.filter(i => i.type === 'dangerous').length,
      congestion: alertList.value.filter(i => i.type === 'congestion').length,
      device: alertList.value.filter(i => i.type === 'device').length,
      violation: alertList.value.filter(i => i.type === 'violation').length
    }))

    const getLevelClass = (type) => {
      const map = {
        dangerous: 'danger',
        congestion: 'warning',
        device: 'device',
        violation: 'info'
      }
      return map[type] || 'info'
    }

    const getTagType = (type) => {
      const map = {
        dangerous: 'danger',
        congestion: 'warning',
        device: 'info',
        violation: ''
      }
      return map[type] || 'info'
    }

    const getAlertIcon = (type) => {
      const map = {
        dangerous: 'WarningFilled',
        congestion: 'Warning',
        device: 'Odometer',
        violation: 'DocumentDelete'
      }
      return map[type] || 'Warning'
    }

    const getAlertTitle = (type) => {
      const map = {
        dangerous: '危险事件',
        congestion: '拥堵告警',
        device: '设备异常',
        violation: '违章事件'
      }
      return map[type] || '未知告警'
    }

    const getSeverityLabel = (severity) => {
      const map = { low: '轻微', medium: '中等', high: '严重', critical: '极严重' }
      return map[severity] || severity || '-'
    }

    const formatIncidentTime = (timestamp) => {
      if (!timestamp) return ''
      const date = new Date(timestamp)
      const now = new Date()
      const diff = Math.floor((now - date) / 1000)
      if (diff < 60) return '刚刚'
      if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`
      if (diff < 86400) return `${Math.floor(diff / 3600)}小时前`
      return `${date.getMonth() + 1}月${date.getDate()}日 ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
    }

    const resolveAlert = async (alert) => {
      alert._resolving = true
      try {
        const res = await fetch(`/api/incidents/${alert.id}/resolve`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + (localStorage.getItem('access_token') || '')
          }
        })
        if (res.ok) {
          alert.status = 'resolved'
        }
      } catch (err) {
        console.error('标记失败:', err)
      } finally {
        alert._resolving = false
      }
    }

    const loadImagesForAlert = async (alert) => {
      try {
        const res = await getIncidentImages(alert.id)
        const images = Array.isArray(res) ? res : (res?.images || res?.data || [])
        if (images.length > 0) {
          incidentImages.value = {
            ...incidentImages.value,
            [alert.id]: images
          }
        }
      } catch (err) {
        console.error('加载事故图片失败:', err)
      }
    }

    const loadData = async () => {
      loading.value = true
      try {
        const res = await getActiveIncidents()
        alertList.value = (Array.isArray(res) ? res : (res?.incidents || [])).map(a => ({
          ...a,
          status: a.status || (a.resolved_at ? 'resolved' : 'active'),
          intersection_name: a.intersection_name || a.intersection_id
        }))
        // 异步加载每条告警的事故图片
        alertList.value.forEach(alert => {
          loadImagesForAlert(alert)
        })
      } catch (err) {
        console.error('加载告警失败:', err)
      } finally {
        loading.value = false
      }
    }

    let timer = null
    onMounted(() => {
      loadData()
      timer = setInterval(loadData, 30000)
    })
    onUnmounted(() => {
      if (timer) clearInterval(timer)
    })

    return {
      loading,
      alertList,
      alertStats,
      incidentImages,
      getLevelClass,
      getTagType,
      getAlertIcon,
      getAlertTitle,
      getSeverityLabel,
      formatIncidentTime,
      resolveAlert
    }
  }
}
</script>

<style scoped>
.alerts-page {
  padding-bottom: 72px;
}

/* 统计卡片 */
.alert-summary {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
  margin-bottom: 16px;
}

.summary-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12px 8px;
  background: #ffffff;
  border-radius: 10px;
  border: 1px solid #f0f0f0;
}

.summary-item .count {
  font-size: 22px;
  font-weight: 700;
  line-height: 1;
}

.summary-item .label {
  font-size: 11px;
  margin-top: 4px;
  color: #909399;
}

.summary-item.danger .count { color: #f56c6c; }
.summary-item.warning .count { color: #e6a23c; }
.summary-item.device .count { color: #909399; }
.summary-item.info .count { color: #409eff; }

/* 告警列表 */
.alert-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.alert-item {
  display: flex;
  gap: 12px;
  background: #ffffff;
  border-radius: 12px;
  padding: 14px;
  border: 1px solid #f0f0f0;
  border-left: 4px solid #409eff;
}

.alert-item.danger { border-left-color: #f56c6c; }
.alert-item.warning { border-left-color: #e6a23c; }
.alert-item.device { border-left-color: #909399; }
.alert-item.info { border-left-color: #409eff; }

/* 图标 */
.alert-icon-wrap {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.alert-icon-wrap .el-icon {
  font-size: 20px;
  color: #fff;
}

.alert-icon-wrap.danger { background: #f56c6c; }
.alert-icon-wrap.warning { background: #e6a23c; }
.alert-icon-wrap.device { background: #909399; }
.alert-icon-wrap.info { background: #409eff; }

/* 内容区 */
.alert-content {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* 头部：标签 + 时间 */
.alert-header {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.alert-time {
  font-size: 11px;
  color: #909399;
  flex-shrink: 0;
}

/* 事故图片 */
.alert-images {
  display: flex;
  gap: 8px;
}

.alert-image-thumb {
  position: relative;
  width: 80px;
  height: 60px;
  border-radius: 8px;
  overflow: hidden;
  flex-shrink: 0;
}

.thumb-img {
  width: 100%;
  height: 100%;
}

.thumb-error {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f7fa;
  color: #c0c4cc;
}

.thumb-more {
  position: absolute;
  inset: 0;
  background: rgba(0,0,0,0.5);
  color: white;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 600;
}

.alert-no-image {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #c0c4cc;
  padding: 8px 0;
}

/* 描述 */
.alert-desc {
  font-size: 13px;
  color: #606266;
  margin: 0;
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* 元信息 */
.alert-meta {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.meta-row {
  display: flex;
  gap: 8px;
  font-size: 12px;
}

.meta-label {
  color: #909399;
  flex-shrink: 0;
  min-width: 42px;
}

.meta-value {
  color: #606266;
}

/* 操作按钮 */
.alert-actions {
  margin-top: 4px;
}

/* 空状态 */
.empty-tips {
  padding: 60px 40px;
  text-align: center;
  color: #c0c4cc;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.empty-tips p {
  font-size: 15px;
  font-weight: 600;
  color: #67C23A;
  margin: 0;
}

.empty-tips span {
  font-size: 12px;
  color: #909399;
}

/* 加载状态 */
.loading-tips {
  padding: 40px;
  text-align: center;
  color: #c0c4cc;
  font-size: 14px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.loading-tips .el-icon {
  font-size: 24px;
}
</style>
