<template>
  <div class="signal-control-container">
    <!-- 顶部控制栏 -->
    <div class="control-bar">
      <el-select
        v-model="selectedIntersection"
        placeholder="选择路口"
        clearable
        style="width: 200px;"
        @change="handleIntersectionChange"
      >
        <el-option
          v-for="item in intersections"
          :key="item.id"
          :label="item.name || item.id"
          :value="item.id"
        />
      </el-select>
      <el-button type="primary" :icon="Refresh" @click="loadData">
        刷新
      </el-button>
      <el-tag type="success">
        通信模式: {{ communicationMode }}
      </el-tag>
      <div class="control-bar-spacer"></div>
      <el-button type="primary" @click="refreshAISuggestion" :loading="aiLoading" class="ai-btn">
        <el-icon><MagicStick /></el-icon>
        AI优化建议
      </el-button>
    </div>

    <!-- 设备状态卡片 -->
    <el-row :gutter="20" class="status-cards">
      <el-col :xs="24" :sm="8">
        <div class="status-card" :class="isDeviceOnline ? 'status-online' : 'status-offline'">
          <div class="status-icon">
            <el-icon :size="28"><component :is="isDeviceOnline ? 'CircleCheck' : 'CircleClose'" /></el-icon>
          </div>
          <div class="status-content">
            <div class="status-title">设备状态</div>
            <div class="status-value">{{ isDeviceOnline ? '在线' : '离线' }}</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="8">
        <div class="status-card">
          <div class="status-icon" style="background: linear-gradient(135deg, #e6a23c 0%, #ebb563 100%);">
            <el-icon :size="28"><Warning /></el-icon>
          </div>
          <div class="status-content">
            <div class="status-title">活跃事故</div>
            <div class="status-value">{{ activeIncidents.length }} 个</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="8">
        <div class="status-card" :class="signalDecisions.length > 0 ? 'status-active' : ''">
          <div class="status-icon" style="background: linear-gradient(135deg, #67c23a 0%, #85ce61 100%);">
            <el-icon :size="28"><Guide /></el-icon>
          </div>
          <div class="status-content">
            <div class="status-title">信号决策</div>
            <div class="status-value">{{ signalDecisions.length }} 条</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 信号控制和事故管理 -->
    <el-row :gutter="20" class="main-content">
      <!-- 信号控制面板 -->
      <el-col :xs="24" :lg="12">
        <el-card class="control-panel">
          <template #header>
            <span>信号控制</span>
            <el-tag type="info" size="small">基于预测自动优化</el-tag>
          </template>

          <!-- 当前信号决策 -->
          <div class="decisions-section">
            <div class="section-title">当前信号决策</div>
            <div v-if="signalDecisions.length === 0" class="empty-state">
              <el-icon :size="32" color="#909399"><component :is="'CircleCheck'" /></el-icon>
              <span>暂无信号调整建议</span>
            </div>
            <div v-else class="decisions-list">
              <div
                v-for="(decision, index) in signalDecisions"
                :key="index"
                class="decision-item"
                :class="'priority-' + decision.priority"
              >
                <div class="decision-header">
                  <span class="road-id">{{ decision.road_id }}</span>
                  <el-tag :type="decision.adjust_signal === 1 ? 'danger' : 'success'" size="small">
                    {{ decision.adjust_signal === 1 ? '延长绿灯' : '正常' }}
                  </el-tag>
                </div>
                <div class="decision-detail">
                  <span class="reason">{{ decision.reason }}</span>
                  <span class="source">来源: {{ getSourceLabel(decision.source) }}</span>
                </div>
                <div class="decision-footer">
                  <span>优先级: {{ decision.priority }}</span>
                  <span>有效期: {{ decision.valid_seconds }}s</span>
                  <span v-if="decision.generated_at">生成时间: {{ formatTime(decision.generated_at) }}</span>
                </div>
              </div>
            </div>
          </div>

          <!-- 手动控制 -->
          <el-divider>手动控制</el-divider>
          <div class="manual-control">
            <el-form :model="manualForm" label-width="100px">
              <el-form-item label="信号方向">
                <el-select v-model.number="manualForm.road_id" style="width: 100%;">
                  <el-option
                    v-for="(label, index) in SIGNAL_DIRECTION_LABELS"
                    :key="index"
                    :label="`${label} (${index})`"
                    :value="index"
                  />
                </el-select>
              </el-form-item>
              <el-form-item label="信号调整">
                <el-select v-model.number="manualForm.adjust_signal" style="width: 100%;">
                  <el-option
                    v-for="(label, index) in ADJUST_SIGNAL_LABELS"
                    :key="index"
                    :label="`${label} (${index})`"
                    :value="index"
                  />
                </el-select>
              </el-form-item>
              <el-form-item label="有效期(秒)">
                <el-input-number v-model="manualForm.valid_seconds" :min="30" :max="3600" />
              </el-form-item>
              <el-form-item>
                <el-button type="primary" @click="handleManualControl" :loading="sending">
                  发送信号
                </el-button>
              </el-form-item>
            </el-form>
          </div>
        </el-card>
      </el-col>

      <!-- 事故管理面板 -->
      <el-col :xs="24" :lg="12">
        <el-card class="incident-panel">
          <template #header>
            <span>事故管理</span>
            <el-button type="primary" size="small" @click="showIncidentDialog = true">
              录入事故
            </el-button>
          </template>

          <!-- 活跃事故列表 -->
          <div class="incidents-section">
            <div class="section-title">活跃事故</div>
            <div v-if="activeIncidents.length === 0" class="empty-state">
              <el-icon :size="32" color="#67c23a"><component :is="'CircleCheck'" /></el-icon>
              <span>暂无活跃事故</span>
            </div>
            <div v-else class="incidents-list">
              <div
                v-for="incident in activeIncidents"
                :key="incident.id"
                class="incident-item"
                :class="'severity-' + incident.severity"
              >
                <div class="incident-header">
                  <span class="incident-type">{{ getIncidentTypeLabel(incident.incident_type) }}</span>
                  <el-tag :type="getSeverityType(incident.severity)" size="small">
                    {{ getSeverityLabel(incident.severity) }}
                  </el-tag>
                </div>
                <div class="incident-detail">
                  <span><strong>路口:</strong> {{ incident.intersection_id }}</span>
                  <span><strong>道路:</strong> {{ incident.road_id || '未指定' }}</span>
                </div>
                <div class="incident-time">
                  发生时间: {{ formatTime(incident.start_time) }}
                </div>
                <div class="incident-description" v-if="incident.description">
                  {{ incident.description }}
                </div>
                <div class="incident-actions">
                  <el-button type="primary" size="small" @click="handleViewIncidentDetail(incident)">
                    查看详情
                  </el-button>
                  <el-button type="success" size="small" @click="handleResolveIncident(incident.id)">
                    标记解决
                  </el-button>
                  <el-button type="warning" size="small" @click="handleUpdateStatus(incident.id, 'acknowledged')">
                    确认
                  </el-button>
                </div>
              </div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 录入事故对话框 -->
    <el-dialog v-model="showIncidentDialog" title="录入事故" width="500px">
      <el-form :model="incidentForm" label-width="100px">
        <el-form-item label="路口ID" required>
          <el-select v-model="incidentForm.intersection_id" placeholder="选择路口" style="width: 100%;">
            <el-option
              v-for="item in intersections"
              :key="item.id"
              :label="item.name || item.id"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="道路ID">
          <el-input v-model="incidentForm.road_id" placeholder="输入道路ID" />
        </el-form-item>
        <el-form-item label="事故类型" required>
          <el-select v-model="incidentForm.incident_type" placeholder="选择类型" style="width: 100%;">
            <el-option label="交通事故" value="accident" />
            <el-option label="车辆故障" value="breakdown" />
            <el-option label="道路障碍" value="hazard" />
            <el-option label="恶劣天气" value="weather" />
            <el-option label="紧急车辆" value="emergency" />
            <el-option label="拥堵事件" value="congestion" />
          </el-select>
        </el-form-item>
        <el-form-item label="严重程度" required>
          <el-select v-model="incidentForm.severity" placeholder="选择程度" style="width: 100%;">
            <el-option label="严重" value="critical" />
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="incidentForm.description" type="textarea" rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showIncidentDialog = false">取消</el-button>
        <el-button type="primary" @click="handleCreateIncident" :loading="creatingIncident">
          确认
        </el-button>
      </template>
    </el-dialog>

    <!-- 语音播报面板 -->
    <el-card class="broadcast-panel">
      <template #header>
        <div class="broadcast-header">
          <span>语音播报</span>
          <el-button type="primary" size="small" @click="showBroadcastDialog = true">
            发送播报
          </el-button>
        </div>
      </template>

      <!-- 播报历史 -->
      <div class="broadcast-history">
        <div class="section-title">播报历史</div>
        <div v-if="loadingBroadcastHistory" class="loading-state">
          <el-icon class="is-loading"><component :is="'Loading'" /></el-icon>
          加载中...
        </div>
        <div v-else-if="broadcastHistory.length === 0" class="empty-state">
          <el-icon :size="32" color="#909399"><component :is="'Bell'" /></el-icon>
          <span>暂无播报记录</span>
        </div>
        <div v-else class="history-list">
          <div
            v-for="record in broadcastHistory.slice(0, 5)"
            :key="record.id"
            class="history-item"
          >
            <div class="history-content">
              <span class="history-text">{{ record.text }}</span>
              <el-tag :type="getBroadcastStatusType(record.status)" size="small">
                {{ getBroadcastStatusLabel(record.status) }}
              </el-tag>
            </div>
            <div class="history-meta">
              <span>{{ formatTime(record.created_at) }}</span>
              <span v-if="record.volume">音量: {{ record.volume }}%</span>
            </div>
          </div>
        </div>
      </div>
    </el-card>

    <!-- 发送播报对话框 -->
    <el-dialog v-model="showBroadcastDialog" title="发送语音播报" width="600px">
      <el-form :model="broadcastForm" label-width="80px">
        <el-form-item label="路口">
          <el-select v-model="selectedIntersection" placeholder="选择路口" style="width: 100%;" @change="handleIntersectionChange">
            <el-option
              v-for="item in intersections"
              :key="item.id"
              :label="item.name || item.id"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="播报内容" required>
          <el-input
            v-model="broadcastForm.text"
            type="textarea"
            :rows="3"
            placeholder="请输入要播报的内容"
            maxlength="200"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="快捷模板">
          <div class="template-tags">
            <el-tag
              v-for="tmpl in broadcastTemplates"
              :key="tmpl.name"
              class="template-tag"
              @click="selectTemplate(tmpl)"
            >
              {{ tmpl.name }}
            </el-tag>
          </div>
        </el-form-item>
        <el-form-item label="音量">
          <div class="volume-control">
            <el-slider v-model="broadcastForm.volume" :min="0" :max="100" :show-tooltip="true" />
            <span class="volume-value">{{ broadcastForm.volume }}%</span>
          </div>
        </el-form-item>
        <el-form-item label="重复次数">
          <el-input-number v-model="broadcastForm.repeat" :min="1" :max="5" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showBroadcastDialog = false">取消</el-button>
        <el-button type="primary" @click="handleSendBroadcast" :loading="sendingBroadcast">
          发送播报
        </el-button>
      </template>
    </el-dialog>

    <!-- 事故详情对话框 -->
    <el-dialog v-model="showIncidentDetailDialog" title="事故详情" width="700px">
      <div v-if="currentIncident" class="incident-detail-content">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="事故类型">
            {{ getIncidentTypeLabel(currentIncident.incident_type) }}
          </el-descriptions-item>
          <el-descriptions-item label="严重程度">
            <el-tag :type="getSeverityType(currentIncident.severity)">
              {{ getSeverityLabel(currentIncident.severity) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="路口ID">
            {{ currentIncident.intersection_id }}
          </el-descriptions-item>
          <el-descriptions-item label="道路ID">
            {{ currentIncident.road_id || '未指定' }}
          </el-descriptions-item>
          <el-descriptions-item label="发生时间">
            {{ formatTime(currentIncident.start_time) }}
          </el-descriptions-item>
          <el-descriptions-item label="事故状态">
            {{ currentIncident.status }}
          </el-descriptions-item>
          <el-descriptions-item label="描述" :span="2">
            {{ currentIncident.description || '无' }}
          </el-descriptions-item>
        </el-descriptions>

        <div class="incident-images-section">
          <div class="section-header">
            <span class="section-title">事故图片</span>
            <!-- 上传图片按钮已隐藏 -->
          </div>

          <div v-if="loadingImages" class="loading-state">
            <el-icon class="is-loading"><component :is="'Loading'" /></el-icon>
            加载中...
          </div>
          <div v-else-if="incidentImages.length === 0" class="images-grid">
            <div class="image-item default-image">
              <img src="/R.jpg" alt="默认事故图片" />
              <div class="image-overlay">
                <el-icon><component :is="'ZoomIn'" /></el-icon>
              </div>
            </div>
          </div>
          <div v-else class="images-grid">
            <div
              v-for="image in incidentImages"
              :key="image.id"
              class="image-item"
              @click="handlePreviewImage(getImageUrl(image))"
            >
              <img :src="getImageUrl(image)" alt="事故图片" />
              <div class="image-overlay">
                <el-icon><component :is="'ZoomIn'" /></el-icon>
              </div>
            </div>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="showIncidentDetailDialog = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 图片上传对话框 -->
    <el-dialog v-model="showImageUploadDialog" title="上传事故图片" width="400px">
      <div class="upload-area">
        <input
          ref="imageInputRef"
          type="file"
          accept="image/*"
          @change="handleUploadImage"
          :disabled="uploadingImage"
          class="file-input"
        />
        <p>点击选择图片文件</p>
        <p class="upload-tip">支持 JPG、PNG 格式</p>
      </div>
      <template #footer>
        <el-button @click="showImageUploadDialog = false">取消</el-button>
      </template>
    </el-dialog>

    <!-- 图片预览 -->
    <el-dialog v-model="showImagePreview" title="图片预览" width="80%" destroy-on-close>
      <div class="image-preview-container">
        <img :src="previewImageUrl" alt="事故图片预览" />
      </div>
    </el-dialog>

    <!-- AI 优化建议面板 -->
    <el-card class="ai-suggestion-card" v-if="aiSuggestion.show">
      <template #header>
        <div class="card-header">
          <div class="header-title">
            <el-icon><MagicStick /></el-icon>
            <span>AI 信号优化建议</span>
            <el-tag v-if="aiSuggestion.confidence" size="small" :type="getAIColorType(aiSuggestion.confidence)">
              置信度 {{ (aiSuggestion.confidence * 100).toFixed(0) }}%
            </el-tag>
          </div>
          <div class="header-actions">
            <el-button text size="small" @click="refreshAISuggestion" :loading="aiLoading">
              <el-icon><Refresh /></el-icon>
              重新分析
            </el-button>
            <el-button text size="small" @click="aiSuggestion.show = false">
              <el-icon><Close /></el-icon>
            </el-button>
          </div>
        </div>
      </template>

      <div class="suggestion-content" v-if="aiSuggestion.data">
        <div class="current-state">
          <div class="state-item">
            <span class="label">当前路口</span>
            <span class="value">{{ aiSuggestion.data.intersection_name || selectedIntersection }}</span>
          </div>
          <div class="state-item">
            <span class="label">当前周期</span>
            <span class="value">{{ aiSuggestion.data.current_cycle || 120 }}s</span>
          </div>
        </div>

        <div class="suggestion-arrow">
          <el-icon><Right /></el-icon>
          <el-icon><Right /></el-icon>
          <el-icon><Right /></el-icon>
        </div>

        <div class="suggested-state">
          <div class="state-item highlight">
            <span class="label">建议周期</span>
            <span class="value big">{{ aiSuggestion.data.suggested_cycle || 135 }}s</span>
          </div>
          <div class="state-item" v-if="aiSuggestion.data.change">
            <span class="change-badge">{{ aiSuggestion.data.change > 0 ? '+' : '' }}{{ aiSuggestion.data.change }}s</span>
          </div>
        </div>

        <div class="suggestion-reason" v-if="aiSuggestion.data.reason">
          <div class="reason-title">
            <el-icon><ChatDotRound /></el-icon>
            分析依据
          </div>
          <div class="reason-text">{{ aiSuggestion.data.reason }}</div>
        </div>

        <div class="suggestion-effect" v-if="aiSuggestion.data.expected_improvement">
          <div class="effect-label">预期效果</div>
          <div class="effect-value">
            <el-progress 
              :percentage="parseImprovement(aiSuggestion.data.expected_improvement)" 
              :color="effectColors"
              :stroke-width="10"
            />
            <span class="effect-text">{{ aiSuggestion.data.expected_improvement }}</span>
          </div>
        </div>

        <div class="suggestion-actions">
          <el-button type="primary" @click="applyAISuggestion">
            <el-icon><Check /></el-icon>
            应用建议
          </el-button>
          <el-button @click="aiSuggestion.show = false">
            暂不采纳
          </el-button>
        </div>
      </div>

      <div class="loading-state" v-else-if="aiLoading">
        <el-skeleton :rows="2" animated />
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onUnmounted, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Warning, Guide, CircleCheck, CircleClose, Loading, ZoomIn, Bell, MagicStick, Right, Close, Check, ChatDotRound } from '@element-plus/icons-vue'
import { getIntersections, getSimulatorConfigs } from '@/api/traffic'
import { agentQuery } from '@/api/agent'
import {
  getActiveIncidents,
  createIncident,
  resolveIncident,
  updateIncidentStatus,
  sendSignalCommand,
  getSignalDecisions,
  getDeviceStatus,
  getIncidentImages,
  uploadIncidentImage,
  sendBroadcast,
  getBroadcastHistory,
  SIGNAL_DIRECTION_LABELS,
  ADJUST_SIGNAL_LABELS
} from '@/api/signal'

// 图标组件映射
const iconComponents = {
  Refresh,
  Warning,
  Guide,
  CircleCheck,
  CircleClose,
  Loading,
  ZoomIn,
  Bell
}

// 数据
const intersections = ref([])
const selectedIntersection = ref('')
const activeIncidents = ref([])
const signalDecisions = ref([])
const deviceStatus = ref({ status: 'offline' })
const showIncidentDialog = ref(false)
const loading = ref(false)
const sending = ref(false)
const creatingIncident = ref(false)

// 手动控制表单
const manualForm = reactive({
  road_id: 0,
  adjust_signal: 1,
  valid_seconds: 300
})

// 事故录入表单
const incidentForm = reactive({
  intersection_id: '',
  road_id: '',
  incident_type: 'accident',
  severity: 'medium',
  description: ''
})

// 事故详情对话框
const showIncidentDetailDialog = ref(false)
const currentIncident = ref(null)
const incidentImages = ref([])
const loadingImages = ref(false)

// 图片预览
const showImagePreview = ref(false)
const previewImageUrl = ref('')

// 图片上传
const showImageUploadDialog = ref(false)
const uploadingImage = ref(false)
const imageInputRef = ref(null)

// 播报相关
const showBroadcastDialog = ref(false)
const sendingBroadcast = ref(false)
const broadcastHistory = ref([])
const loadingBroadcastHistory = ref(false)

// AI优化建议状态
const aiLoading = ref(false)
const aiSuggestion = ref({
  show: false,
  data: null,
  confidence: 0
})
const effectColors = [
  { color: '#67c23a', percentage: 30 },
  { color: '#409eff', percentage: 70 },
  { color: '#e6a23c', percentage: 90 }
]

// 播报表单
const broadcastForm = reactive({
  text: '',
  volume: 80,
  repeat: 1
})

// 快捷播报模板
const broadcastTemplates = [
  { name: '拥堵提醒', text: '前方道路拥堵，建议您减速慢行或绕行' },
  { name: '事故提醒', text: '前方发生交通事故，请注意安全驾驶' },
  { name: '绕行建议', text: '前方道路拥堵，建议您提前绕行' },
  { name: '天气提醒', text: '当前天气状况不佳，请谨慎驾驶' }
]

// 计算属性
const isDeviceOnline = computed(() => Boolean(deviceStatus.value.edge_device?.online))
const communicationMode = computed(() => deviceStatus.value.mode || 'http')
const DEMO_INTERSECTION_ID = import.meta.env.VITE_DEMO_INTERSECTION_ID || 'I1776491680801'

// 加载路口列表
const loadIntersections = async () => {
  try {
    const [intersectionRes, configRes] = await Promise.all([
      getIntersections({ limit: 100 }),
      getSimulatorConfigs({ is_active: true })
    ])

    const intersectionsList = Array.isArray(intersectionRes)
      ? intersectionRes
      : (intersectionRes?.intersections || intersectionRes?.items || [])
    const configsList = Array.isArray(configRes) ? configRes : []

    const intersectionMap = new Map()
    intersectionsList.forEach(item => intersectionMap.set(item.id, item))
    configsList.forEach(item => {
      if (!intersectionMap.has(item.intersection_id)) {
        intersectionMap.set(item.intersection_id, { id: item.intersection_id, name: item.intersection_id })
      }
    })

    intersections.value = Array.from(intersectionMap.values())

    // 默认选择 BM1684 演示路口（DEMO_INTERSECTION_ID），不在列表里则回退到第一个路口
    if (!selectedIntersection.value && intersections.value.length > 0) {
      selectedIntersection.value = intersections.value.some(item => item.id === DEMO_INTERSECTION_ID)
        ? DEMO_INTERSECTION_ID
        : intersections.value[0].id
    }
  } catch (error) {
    console.error('加载路口列表失败:', error)
  }
}

// 加载数据
const loadData = async () => {
  if (!selectedIntersection.value || loading.value) return

  const intersectionId = selectedIntersection.value
  loading.value = true
  try {
    const [incidentsRes, decisionsRes, statusRes] = await Promise.all([
      getActiveIncidents(intersectionId),
      getSignalDecisions(intersectionId),
      getDeviceStatus(intersectionId)
    ])

    if (intersectionId !== selectedIntersection.value) return

    activeIncidents.value = Array.isArray(incidentsRes) ? incidentsRes : []
    signalDecisions.value = decisionsRes.decisions || []
    deviceStatus.value = statusRes
  } catch (error) {
    console.error('加载数据失败:', error)
  } finally {
    loading.value = false
  }
}

// 手动发送信号
const handleManualControl = async () => {
  if (!selectedIntersection.value) {
    ElMessage.warning('请选择路口')
    return
  }

  sending.value = true
  try {
    const result = await sendSignalCommand({
      intersection_id: selectedIntersection.value,
      road_id: manualForm.road_id,
      adjust_signal: manualForm.adjust_signal,
      source: 'manual',
      valid_seconds: manualForm.valid_seconds
    })

    if (result.success) {
      ElMessage.success('信号发送成功')
      loadData()
    } else {
      ElMessage.error(result.message || '信号发送失败')
    }
  } catch (error) {
    console.error('发送信号失败:', error)
    ElMessage.error('发送信号失败')
  } finally {
    sending.value = false
  }
}

// 创建事故
const handleCreateIncident = async () => {
  if (!incidentForm.intersection_id || !incidentForm.incident_type) {
    ElMessage.warning('请填写必填项')
    return
  }

  creatingIncident.value = true
  try {
    await createIncident({
      ...incidentForm,
      source: 'manual'
    })
    ElMessage.success('事故录入成功')
    showIncidentDialog.value = false
    resetIncidentForm()
    loadData()
  } catch (error) {
    console.error('录入事故失败:', error)
    ElMessage.error('录入事故失败')
  } finally {
    creatingIncident.value = false
  }
}

// 解决事故
const handleResolveIncident = async (incidentId) => {
  try {
    await resolveIncident(incidentId)
    ElMessage.success('事故已标记解决')
    loadData()
  } catch (error) {
    console.error('解决事故失败:', error)
    ElMessage.error('解决事故失败')
  }
}

// 更新事故状态
const handleUpdateStatus = async (incidentId, status) => {
  try {
    await updateIncidentStatus(incidentId, status)
    ElMessage.success('状态更新成功')
    loadData()
  } catch (error) {
    console.error('更新状态失败:', error)
    ElMessage.error('更新状态失败')
  }
}

// 重置事故表单
const resetIncidentForm = () => {
  incidentForm.intersection_id = selectedIntersection.value
  incidentForm.road_id = ''
  incidentForm.incident_type = 'accident'
  incidentForm.severity = 'medium'
  incidentForm.description = ''
}

// 查看事故详情和图片
const handleViewIncidentDetail = async (incident) => {
  currentIncident.value = incident
  showIncidentDetailDialog.value = true
  loadingImages.value = true
  try {
    const images = await getIncidentImages(incident.id)
    incidentImages.value = images || []
  } catch (error) {
    console.error('获取事故图片失败:', error)
    incidentImages.value = []
  } finally {
    loadingImages.value = false
  }
}

// 预览图片
const handlePreviewImage = (imageUrl) => {
  previewImageUrl.value = imageUrl
  showImagePreview.value = true
}

// 上传事故图片
const handleUploadImage = async (event) => {
  const file = event.target.files[0]
  if (!file || !currentIncident.value) return

  uploadingImage.value = true
  try {
    const result = await uploadIncidentImage(currentIncident.value.id, file)
    if (result.success) {
      ElMessage.success('图片上传成功')
      // 刷新图片列表
      await handleViewIncidentDetail(currentIncident.value)
    }
  } catch (error) {
    console.error('上传图片失败:', error)
    ElMessage.error('上传图片失败')
  } finally {
    uploadingImage.value = false
    if (imageInputRef.value) {
      imageInputRef.value.value = ''
    }
  }
}

// 获取图片URL
const getImageUrl = (image) => {
  if (!image) return ''
  // 如果已经有完整URL，直接返回
  if (image.file_url && image.file_url.startsWith('http')) {
    return image.file_url
  }
  // 否则拼接基础URL
  return `${import.meta.env.VITE_API_BASE_URL || ''}${image.file_url}`
}

// ==================== 语音播报相关 ====================

// 发送语音播报
const handleSendBroadcast = async () => {
  if (!selectedIntersection.value) {
    ElMessage.warning('请先选择路口')
    return
  }
  if (!broadcastForm.text.trim()) {
    ElMessage.warning('请输入播报内容')
    return
  }

  sendingBroadcast.value = true
  try {
    const result = await sendBroadcast({
      intersection_id: selectedIntersection.value,
      text: broadcastForm.text.trim(),
      volume: broadcastForm.volume,
      repeat: broadcastForm.repeat
    })

    if (result.success || result.status === 'ok') {
      ElMessage.success('播报发送成功')
      broadcastForm.text = ''
      // 刷新历史记录
      loadBroadcastHistory()
    } else {
      ElMessage.error(result.message || '播报发送失败')
    }
  } catch (error) {
    console.error('发送播报失败:', error)
    ElMessage.error('发送播报失败')
  } finally {
    sendingBroadcast.value = false
  }
}

// 加载播报历史
const loadBroadcastHistory = async () => {
  if (!selectedIntersection.value) return

  loadingBroadcastHistory.value = true
  try {
    const res = await getBroadcastHistory(selectedIntersection.value)
    broadcastHistory.value = Array.isArray(res) ? res : []
  } catch (error) {
    console.error('获取播报历史失败:', error)
    broadcastHistory.value = []
  } finally {
    loadingBroadcastHistory.value = false
  }
}

// 选择快捷模板
const selectTemplate = (template) => {
  broadcastForm.text = template.text
}

// 获取播报状态标签
const getBroadcastStatusType = (status) => {
  const types = {
    pending: 'warning',
    sent: 'success',
    executed: 'success',
    failed: 'danger'
  }
  return types[status] || 'info'
}

const getBroadcastStatusLabel = (status) => {
  const labels = {
    pending: '待发送',
    sent: '已发送',
    executed: '已播报',
    failed: '失败'
  }
  return labels[status] || status
}

// 工具函数
const formatTime = (timestamp) => {
  if (!timestamp) return '-'
  return new Date(timestamp).toLocaleString('zh-CN')
}

const getIncidentTypeLabel = (type) => {
  const types = {
    accident: '交通事故',
    breakdown: '车辆故障',
    hazard: '道路障碍',
    weather: '恶劣天气',
    emergency: '紧急车辆',
    congestion: '拥堵事件'
  }
  return types[type] || type
}

const getSourceLabel = (source) => {
  const sources = {
    auto_prediction: '预测优化',
    incident_response: '事故响应',
    emergency_vehicle: '紧急车辆',
    manual: '手动控制'
  }
  return sources[source] || source
}

const getSeverityLabel = (severity) => {
  const labels = {
    critical: '严重',
    high: '高',
    medium: '中',
    low: '低'
  }
  return labels[severity] || severity
}

const getSeverityType = (severity) => {
  const types = {
    critical: 'danger',
    high: 'danger',
    medium: 'warning',
    low: 'info'
  }
  return types[severity] || 'info'
}

// 路口变化
const handleIntersectionChange = () => {
  incidentForm.intersection_id = selectedIntersection.value
  loadData()
  loadBroadcastHistory()
}

// 定时刷新
let refreshTimer = null

onMounted(async () => {
  await loadIntersections()
  if (selectedIntersection.value) {
    await loadData()
  }
  incidentForm.intersection_id = selectedIntersection.value

  // 每10秒刷新一次
  refreshTimer = setInterval(loadData, 10000)

  // 加载播报历史
  loadBroadcastHistory()
})

onUnmounted(() => {
  if (refreshTimer) clearInterval(refreshTimer)
})

// ==================== AI 信号优化建议 ====================

const getAIColorType = (confidence) => {
  if (confidence >= 0.8) return 'success'
  if (confidence >= 0.5) return 'warning'
  return 'danger'
}

const parseImprovement = (value) => {
  if (!value) return 0
  const num = parseFloat(value.toString().replace(/[^0-9.]/g, ''))
  return Math.min(100, Math.max(0, num))
}

const refreshAISuggestion = async () => {
  if (!selectedIntersection.value) {
    ElMessage.warning('请先选择路口')
    return
  }

  aiLoading.value = true
  aiSuggestion.value.show = true

  try {
    const query = `针对路口 ${selectedIntersection.value}，分析当前交通状况并给出信号配时优化建议。
当前信号决策数量: ${signalDecisions.value.length}
活跃事故数量: ${activeIncidents.value.length}
请返回JSON格式的建议，包含：路口名称、当前周期、建议周期、调整原因、预期改善效果。`

    const response = await agentQuery(query, null, false, 5)

    aiSuggestion.value = {
      show: true,
      confidence: response.confidence || 0.8,
      data: parseAISuggestion(response.answer, response.data_summary)
    }

  } catch (error) {
    console.error('AI建议获取失败:', error)
    ElMessage.error('AI分析失败，请稍后重试')
    aiSuggestion.value.show = false
  } finally {
    aiLoading.value = false
  }
}

const parseAISuggestion = (answer, dataSummary) => {
  // 尝试从回答中解析建议
  let suggested_cycle = 135
  let current_cycle = 120
  let change = 15
  let reason = ''
  let expected_improvement = '预计提升通行效率15%'
  let intersection_name = selectedIntersection.value

  // 尝试从 data_summary 中获取
  if (dataSummary?.key_findings) {
    const signalFinding = dataSummary.key_findings.find(f => f.type === 'signal' || f.suggested_cycle)
    if (signalFinding) {
      suggested_cycle = signalFinding.suggested_cycle || suggested_cycle
      current_cycle = signalFinding.current_cycle || current_cycle
      reason = signalFinding.suggestion || signalFinding.reason || ''
      intersection_name = signalFinding.intersection_name || intersection_name
    }
  }

  // 从回答文本中提取关键信息
  if (answer) {
    const cycleMatch = answer.match(/周期[：:]\s*(\d+)/)
    if (cycleMatch) suggested_cycle = parseInt(cycleMatch[1])
    
    const currentMatch = answer.match(/当前[：:]\s*(\d+)/)
    if (currentMatch) current_cycle = parseInt(currentMatch[1])

    const improveMatch = answer.match(/(?:提升|改善)[^\d]*(\d+)%/)
    if (improveMatch) expected_improvement = `预计提升通行效率${improveMatch[1]}%`

    reason = answer.substring(0, 200)
  }

  change = suggested_cycle - current_cycle

  return {
    intersection_name,
    current_cycle,
    suggested_cycle,
    change,
    reason,
    expected_improvement
  }
}

const applyAISuggestion = () => {
  if (!aiSuggestion.value.data) return

  const suggestion = aiSuggestion.value.data
  
  // 填充到手动控制表单
  manualForm.road_id = selectedIntersection.value
  manualForm.adjust_signal = 1
  manualForm.valid_seconds = 300

  ElMessage.success('已应用AI优化建议，请确认后发送')
  
  // 可以选择自动发送
  // handleManualControl()
}
</script>

<style scoped>
.signal-control-container {
  padding: 20px;
  background-color: #f0f2f5;
}

.control-bar {
  display: flex;
  gap: 16px;
  margin-bottom: 20px;
  align-items: center;
  background: #fff;
  padding: 16px;
  border-radius: 8px;
}

/* 状态卡片 */
.status-cards {
  margin-bottom: 20px;
}

.status-card {
  display: flex;
  align-items: center;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  margin-bottom: 20px;
  transition: all 0.3s ease;
}

.status-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.status-card.status-online .status-icon {
  background: linear-gradient(135deg, #67c23a 0%, #85ce61 100%);
}

.status-card.status-offline .status-icon {
  background: linear-gradient(135deg, #f56c6c 0%, #f78989 100%);
}

.status-card.status-active .status-icon {
  background: linear-gradient(135deg, #409eff 0%, #66b1ff 100%);
}

.status-icon {
  width: 50px;
  height: 50px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 16px;
  color: #fff;
}

.status-content {
  flex: 1;
}

.status-title {
  font-size: 14px;
  color: #909399;
  margin-bottom: 4px;
}

.status-value {
  font-size: 24px;
  font-weight: bold;
  color: #303133;
}

/* 主内容 */
.main-content {
  margin-bottom: 20px;
}

.control-panel,
.incident-panel {
  height: 100%;
}

:deep(.el-card__header) {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 12px;
  padding-bottom: 8px;
  border-bottom: 1px solid #f0f0f0;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 30px;
  color: #909399;
}

/* 信号决策 */
.decisions-section,
.incidents-section {
  margin-bottom: 20px;
}

.decisions-list,
.incidents-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: 400px;
  overflow-y: auto;
}

.decision-item,
.incident-item {
  padding: 12px;
  background: #f5f7fa;
  border-radius: 6px;
  border-left: 3px solid #409eff;
  transition: all 0.3s ease;
}

.decision-item:hover,
.incident-item:hover {
  background: #ecf5ff;
}

.decision-item.priority-high,
.incident-item.severity-critical {
  border-left-color: #f56c6c;
  background: #fef0f0;
}

.decision-item.priority-medium,
.incident-item.severity-high {
  border-left-color: #e6a23c;
  background: #fdf6ec;
}

.decision-item.priority-low,
.incident-item.severity-medium {
  border-left-color: #409eff;
}

.decision-item.priority-very-low,
.incident-item.severity-low {
  border-left-color: #909399;
  background: #f4f4f5;
}

.decision-header,
.incident-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.road-id,
.incident-type {
  font-weight: 600;
  color: #303133;
}

.decision-detail,
.incident-detail {
  font-size: 13px;
  color: #606266;
  margin-bottom: 4px;
  display: flex;
  gap: 16px;
}

.decision-footer,
.incident-time {
  font-size: 12px;
  color: #909399;
}

.incident-actions {
  margin-top: 8px;
  display: flex;
  gap: 8px;
}

/* 手动控制 */
.manual-control {
  margin-top: 16px;
}

/* 事故详情 */
.incident-description {
  font-size: 13px;
  color: #606266;
  margin: 6px 0;
  padding: 6px;
  background: #f5f7fa;
  border-radius: 4px;
}

.incident-detail-content {
  padding: 10px 0;
}

.incident-images-section {
  margin-top: 20px;
}

.incident-images-section .section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.incident-images-section .section-title {
  font-weight: 600;
  color: #303133;
}

.loading-state {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 20px;
  color: #909399;
  justify-content: center;
}

.images-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 12px;
}

.image-item {
  position: relative;
  aspect-ratio: 1;
  border-radius: 8px;
  overflow: hidden;
  cursor: pointer;
  border: 2px solid #ebeef5;
  transition: all 0.3s ease;
}

.image-item.default-image {
  cursor: default;
  border: 2px dashed #dcdfe6;
}

.image-item.default-image:hover {
  border-color: #dcdfe6;
  transform: none;
  box-shadow: none;
}

.image-item:hover {
  border-color: #409eff;
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.image-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.image-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.3s ease;
  color: #fff;
  font-size: 24px;
}

.image-item:hover .image-overlay {
  opacity: 1;
}

/* 图片上传 */
.upload-area {
  text-align: center;
  padding: 40px 20px;
  border: 2px dashed #dcdfe6;
  border-radius: 8px;
  background: #fafafa;
  cursor: pointer;
  transition: all 0.3s ease;
}

.upload-area:hover {
  border-color: #409eff;
  background: #f0f7ff;
}

.upload-area .file-input {
  display: block;
  width: 100%;
  height: 100%;
  position: absolute;
  top: 0;
  left: 0;
  opacity: 0;
  cursor: pointer;
}

.upload-area p {
  margin: 10px 0;
  color: #606266;
}

.upload-area .upload-tip {
  font-size: 12px;
  color: #909399;
}

/* 图片预览 */
.image-preview-container {
  text-align: center;
  background: #000;
  padding: 10px;
}

.image-preview-container img {
  max-width: 100%;
  max-height: 70vh;
  object-fit: contain;
}

:deep(.el-divider) {
  margin: 16px 0;
}

/* ==================== 语音播报样式 ==================== */

.broadcast-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.broadcast-panel {
  margin-bottom: 20px;
}

.broadcast-history {
  margin-top: 0;
}

.history-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 250px;
  overflow-y: auto;
}

.history-item {
  padding: 12px;
  background: #f5f7fa;
  border-radius: 6px;
  border-left: 3px solid #e6a23c;
  transition: all 0.3s ease;
}

.history-item:hover {
  background: #fdf6ec;
}

.history-content {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 6px;
}

.history-text {
  font-size: 14px;
  color: #303133;
  flex: 1;
  line-height: 1.5;
}

.history-meta {
  display: flex;
  gap: 16px;
  font-size: 12px;
  color: #909399;
}

/* 快捷模板 */
.template-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.template-tag {
  cursor: pointer;
  transition: all 0.3s ease;
}

.template-tag:hover {
  background: #409eff;
  color: #fff;
  border-color: #409eff;
}

/* 音量控制 */
.volume-control {
  display: flex;
  align-items: center;
  gap: 16px;
  width: 100%;
}

.volume-control :deep(.el-slider) {
  flex: 1;
}

.volume-value {
  min-width: 50px;
  text-align: right;
  color: #606266;
  font-size: 14px;
}

/* AI 优化建议卡片 */
.ai-suggestion-card {
  position: fixed;
  right: 20px;
  bottom: 20px;
  width: 380px;
  background: #ffffff;
  border: 1px solid #ebeef5;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
  z-index: 100;
}

.ai-suggestion-card :deep(.el-card__header) {
  background: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
  padding: 12px 16px;
  color: #303133;
}

.ai-suggestion-card :deep(.el-card__body) {
  padding: 16px;
  color: #303133;
}

.ai-suggestion-card .card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.ai-suggestion-card .header-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 600;
  color: #303133;
}

.ai-suggestion-card .header-actions {
  display: flex;
  gap: 8px;
}

.ai-suggestion-card .header-actions .el-button {
  color: #606266;
}

.suggestion-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.current-state, .suggested-state {
  display: flex;
  gap: 20px;
  justify-content: center;
}

.state-item {
  text-align: center;
}

.state-item .label {
  display: block;
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
}

.state-item .value {
  font-size: 18px;
  font-weight: 600;
  color: #303133;
}

.state-item .value.big {
  font-size: 28px;
  color: #409eff;
}

.state-item .change-badge {
  display: inline-block;
  padding: 4px 10px;
  background: #f0f9eb;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 600;
  margin-top: 8px;
  color: #67c23a;
}

.suggestion-arrow {
  display: flex;
  justify-content: center;
  gap: 4px;
  color: #909399;
}

.suggestion-reason {
  background: #f5f7fa;
  border-radius: 8px;
  padding: 12px;
}

.reason-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: #606266;
  margin-bottom: 8px;
}

.reason-text {
  font-size: 13px;
  line-height: 1.5;
  color: #606266;
}

.suggestion-effect {
  background: #f5f7fa;
  border-radius: 8px;
  padding: 12px;
}

.effect-label {
  font-size: 12px;
  color: #909399;
  margin-bottom: 8px;
}

.effect-value {
  display: flex;
  align-items: center;
  gap: 12px;
}

.effect-value .el-progress {
  flex: 1;
}

.effect-value .effect-text {
  font-size: 13px;
  font-weight: 500;
  color: #303133;
  min-width: 100px;
}

.suggestion-actions {
  display: flex;
  gap: 12px;
  justify-content: center;
}

.suggestion-actions .el-button {
  min-width: 100px;
}

.suggestion-actions .el-button:first-child {
  background: #409eff;
  border-color: #409eff;
  color: white;
}

.suggestion-actions .el-button:first-child:hover {
  background: #66b1ff;
  border-color: #66b1ff;
}

.suggestion-actions .el-button:not(:first-child) {
  background: transparent;
  border-color: #dcdfe6;
  color: #606266;
}

.suggestion-actions .el-button:not(:first-child):hover {
  background: #f5f7fa;
  border-color: #409eff;
  color: #409eff;
}

.loading-state {
  padding: 20px;
}

.loading-state :deep(.el-skeleton) {
  background: rgba(255,255,255,0.1);
}
</style>
