<template>
  <div class="source-manage-container">
    <!-- 统计卡片 -->
    <el-row :gutter="20" class="stats-row">
      <el-col :span="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon total">
              <el-icon :size="32"><Location /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ summary.total }}</div>
              <div class="stat-label">路口总数</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon real">
              <el-icon :size="32"><Monitor /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ summary.real_count }}</div>
              <div class="stat-label">真实路口</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon simulation">
              <el-icon :size="32"><Cpu /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ summary.simulation_count }}</div>
              <div class="stat-label">模拟路口</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon device">
              <el-icon :size="32"><Connection /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ summary.real_devices?.length || 0 }}</div>
              <div class="stat-label">已绑定设备</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 模拟器控制面板 -->
    <el-card shadow="never" class="control-panel">
      <template #header>
        <div class="panel-header">
          <span class="panel-title">模拟器控制</span>
          <el-tag :type="simulatorStatus?.is_running ? 'success' : 'info'" effect="dark">
            {{ simulatorStatus?.is_running ? '运行中' : '已停止' }}
          </el-tag>
        </div>
      </template>
      <div class="control-content">
        <div class="control-info">
          <el-row :gutter="40">
            <el-col :span="6">
              <div class="info-item">
                <span class="info-label">运行状态:</span>
                <span class="info-value">{{ simulatorStatus?.is_running ? '运行中' : '已停止' }}</span>
              </div>
            </el-col>
            <el-col :span="6">
              <div class="info-item">
                <span class="info-label">总执行次数:</span>
                <span class="info-value">{{ simulatorStatus?.total_executions || 0 }}</span>
              </div>
            </el-col>
            <el-col :span="6">
              <div class="info-item">
                <span class="info-label">最后执行:</span>
                <span class="info-value">{{ formatTime(simulatorStatus?.last_execution) }}</span>
              </div>
            </el-col>
            <el-col :span="6">
              <div class="info-item">
                <span class="info-label">执行间隔:</span>
                <span class="info-value">{{ simulatorStatus?.interval_seconds || 300 }}秒</span>
              </div>
            </el-col>
          </el-row>
        </div>
        <div class="control-actions">
          <el-button
            type="success"
            :loading="controlLoading"
            :disabled="simulatorStatus?.is_running"
            @click="handleStartSimulator"
          >
            <el-icon><VideoPlay /></el-icon>
            启动模拟器
          </el-button>
          <el-button
            type="danger"
            :loading="controlLoading"
            :disabled="!simulatorStatus?.is_running"
            @click="handleStopSimulator"
          >
            <el-icon><VideoPause /></el-icon>
            停止模拟器
          </el-button>
          <el-button
            type="warning"
            :loading="controlLoading"
            :disabled="!simulatorStatus?.is_running"
            @click="handleTriggerRun"
          >
            <el-icon><RefreshRight /></el-icon>
            立即执行
          </el-button>
          <el-button
            type="info"
            :loading="controlLoading"
            @click="handleResetStats"
          >
            <el-icon><Refresh /></el-icon>
            重置统计
          </el-button>
        </div>
      </div>
    </el-card>

    <!-- 标签页：模拟器配置 / 数据来源 -->
    <el-card shadow="never" class="main-card">
      <el-tabs v-model="activeTab">
        <!-- 模拟器配置 -->
        <el-tab-pane label="模拟器配置" name="simulator">
          <div class="tab-header">
            <el-button type="primary" @click="showSimulatorDialog = true">
              <el-icon><Plus /></el-icon>
              添加配置
            </el-button>
            <el-button type="success" @click="handleBulkCreate">
              <el-icon><DocumentCopy /></el-icon>
              批量创建
            </el-button>
          </div>
          <el-table
            v-loading="simulatorLoading"
            :data="simulatorConfigs"
            stripe
            border
            style="width: 100%"
          >
            <el-table-column prop="id" label="配置ID" width="150" />
            <el-table-column prop="intersection_id" label="路口ID" width="180" />
            <el-table-column label="路口名称" min-width="120">
              <template #default="{ row }">
                {{ intersectionsMap[row.intersection_id] || '-' }}
              </template>
            </el-table-column>
            <el-table-column prop="camera_id" label="摄像头ID" width="150">
              <template #default="{ row }">
                {{ row.camera_id || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="激活状态" width="100" align="center">
              <template #default="{ row }">
                <el-tag :type="row.is_active ? 'success' : 'info'" size="small">
                  {{ row.is_active ? '已激活' : '未激活' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="基础流量" width="120" align="center">
              <template #default="{ row }">
                {{ row.base_flow || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="高峰倍数" width="100" align="center">
              <template #default="{ row }">
                {{ row.peak_multiplier || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="操作" width="200" fixed="right" align="center">
              <template #default="{ row }">
                <el-button
                  :type="row.is_active ? 'warning' : 'success'"
                  size="small"
                  link
                  @click="handleToggleSimulatorActive(row)"
                >
                  {{ row.is_active ? '停用' : '激活' }}
                </el-button>
                <el-button type="primary" size="small" link @click="handleEditSimulator(row)">
                  编辑
                </el-button>
                <el-button type="danger" size="small" link @click="handleDeleteSimulator(row)">
                  删除
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 数据来源管理 -->
        <el-tab-pane label="数据来源管理" name="source">
          <div class="tab-header">
            <el-form :inline="true" :model="filterForm">
              <el-form-item label="数据来源">
                <el-select v-model="filterForm.source_type" placeholder="全部类型" clearable @change="handleFilter">
                  <el-option label="真实路口" value="real" />
                  <el-option label="模拟路口" value="simulation" />
                </el-select>
              </el-form-item>
              <el-form-item label="状态">
                <el-select v-model="filterForm.is_active" placeholder="全部状态" clearable @change="handleFilter">
                  <el-option label="启用" :value="true" />
                  <el-option label="停用" :value="false" />
                </el-select>
              </el-form-item>
              <el-form-item label="搜索">
                <el-input
                  v-model="filterForm.search"
                  placeholder="搜索路口ID/名称"
                  clearable
                  @clear="handleFilter"
                />
              </el-form-item>
            </el-form>
            <el-button type="primary" @click="showSourceDialog = true">
              <el-icon><Plus /></el-icon>
              添加配置
            </el-button>
          </div>
          <el-table
            v-loading="sourceLoading"
            :data="filteredList"
            stripe
            border
            style="width: 100%"
          >
            <el-table-column prop="intersection_id" label="路口ID" width="180" />
            <el-table-column prop="intersection_name" label="路口名称" min-width="120">
              <template #default="{ row }">
                {{ row.intersection_name || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="数据来源" width="120" align="center">
              <template #default="{ row }">
                <el-tag :type="row.data_source_type === 'real' ? 'danger' : 'warning'" effect="dark">
                  {{ row.data_source_type === 'real' ? '真实' : '模拟' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="device_id" label="关联设备" width="140">
              <template #default="{ row }">
                <span v-if="row.device_id">{{ row.device_id }}</span>
                <span v-else class="text-muted">-</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="80" align="center">
              <template #default="{ row }">
                <el-tag :type="row.is_active ? 'success' : 'info'" size="small">
                  {{ row.is_active ? '活跃' : '停用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="notes" label="备注" min-width="150">
              <template #default="{ row }">
                {{ row.notes || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="操作" width="200" fixed="right" align="center">
              <template #default="{ row }">
                <el-button type="primary" size="small" link @click="handleEditSource(row)">
                  编辑
                </el-button>
                <el-button
                  :type="row.data_source_type === 'real' ? 'warning' : 'danger'"
                  size="small"
                  link
                  @click="handleToggleSourceType(row)"
                >
                  切换{{ row.data_source_type === 'real' ? '模拟' : '真实' }}
                </el-button>
                <el-button
                  v-if="row.data_source_type === 'real'"
                  type="success"
                  size="small"
                  link
                  @click="handleBindDevice(row)"
                >
                  绑定设备
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <!-- 模拟器配置对话框 -->
    <el-dialog
      v-model="showSimulatorDialog"
      :title="simulatorEditId ? '编辑模拟器配置' : '添加模拟器配置'"
      width="500px"
      @close="resetSimulatorForm"
    >
      <el-form ref="simulatorFormRef" :model="simulatorForm" :rules="simulatorRules" label-width="100px">
        <el-form-item label="路口ID" prop="intersection_id">
          <el-select
            v-model="simulatorForm.intersection_id"
            filterable
            placeholder="选择路口"
            style="width: 100%"
            :disabled="!!simulatorEditId"
          >
            <el-option
              v-for="item in availableIntersections"
              :key="item.id"
              :label="`${item.name} (${item.id})`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="摄像头ID" prop="camera_id">
          <el-input v-model="simulatorForm.camera_id" placeholder="请输入摄像头ID（可选）" />
        </el-form-item>
        <el-form-item label="基础流量" prop="base_flow">
          <el-input-number v-model="simulatorForm.base_flow" :min="0" :max="1000" />
        </el-form-item>
        <el-form-item label="高峰倍数" prop="peak_multiplier">
          <el-input-number v-model="simulatorForm.peak_multiplier" :min="1" :max="10" :precision="1" />
        </el-form-item>
        <el-form-item label="激活状态">
          <el-switch v-model="simulatorForm.is_active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showSimulatorDialog = false">取消</el-button>
        <el-button type="primary" @click="handleSaveSimulator">保存</el-button>
      </template>
    </el-dialog>

    <!-- 数据来源对话框 -->
    <el-dialog
      v-model="showSourceDialog"
      title="编辑路口数据来源"
      width="500px"
      @close="resetSourceForm"
    >
      <el-form ref="sourceFormRef" :model="sourceForm" :rules="sourceRules" label-width="100px">
        <el-form-item label="路口ID">
          <el-select
            v-model="sourceForm.intersection_id"
            filterable
            placeholder="选择路口"
            style="width: 100%"
            :disabled="!!sourceEditId"
          >
            <el-option
              v-for="item in availableIntersections"
              :key="item.id"
              :label="`${item.name} (${item.id})`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="数据来源" prop="data_source_type">
          <el-select v-model="sourceForm.data_source_type" style="width: 100%">
            <el-option label="真实路口" value="real" />
            <el-option label="模拟路口" value="simulation" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="sourceForm.data_source_type === 'real'" label="设备ID" prop="device_id">
          <el-input v-model="sourceForm.device_id" placeholder="请输入设备ID" />
        </el-form-item>
        <el-form-item label="启用状态">
          <el-switch v-model="sourceForm.is_active" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="sourceForm.notes" type="textarea" :rows="3" placeholder="请输入备注信息" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showSourceDialog = false">取消</el-button>
        <el-button type="primary" @click="handleSaveSource">保存</el-button>
      </template>
    </el-dialog>

    <!-- 绑定设备对话框 -->
    <el-dialog v-model="showBindDialog" title="绑定设备" width="400px">
      <el-form label-width="80px">
        <el-form-item label="路口ID">
          <span>{{ bindForm.intersection_id }}</span>
        </el-form-item>
        <el-form-item label="设备ID">
          <el-input v-model="bindForm.device_id" placeholder="请输入设备ID" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showBindDialog = false">取消</el-button>
        <el-button type="danger" @click="handleUnbindDevice">解除绑定</el-button>
        <el-button type="primary" @click="handleSaveBind">绑定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Location,
  Monitor,
  Cpu,
  Connection,
  VideoPlay,
  VideoPause,
  RefreshRight,
  Refresh,
  Plus,
  DocumentCopy
} from '@element-plus/icons-vue'
import api from '@/utils/api'
import {
  getIntersectionSources,
  getIntersectionSourceSummary,
  createIntersectionSource,
  updateIntersectionSource,
  updateSourceType,
  bindDevice,
  unbindDevice
} from '@/api/intersectionSource'
import {
  getSimulatorConfigs,
  getSimulatorStatus,
  createSimulatorConfig,
  updateSimulatorConfig,
  deleteSimulatorConfig,
  activateSimulatorConfig,
  deactivateSimulatorConfig,
  controlSimulator,
  triggerSimulatorRun,
  resetSimulatorStats
} from '@/api/simulator'

// 状态
const activeTab = ref('simulator')
const loading = ref(false)
const controlLoading = ref(false)
const simulatorLoading = ref(false)
const sourceLoading = ref(false)

// 统计数据
const summary = ref({
  total: 0,
  real_count: 0,
  simulation_count: 0,
  real_devices: []
})

// 模拟器状态
const simulatorStatus = ref(null)
const simulatorConfigs = ref([])

// 数据来源列表
const dataList = ref([])
const intersectionsMap = ref({})

// 可用路口列表
const availableIntersections = ref([])

// 筛选表单
const filterForm = reactive({
  source_type: '',
  is_active: '',
  search: ''
})

// 模拟器配置对话框
const showSimulatorDialog = ref(false)
const simulatorEditId = ref(null)
const simulatorFormRef = ref(null)
const simulatorForm = reactive({
  intersection_id: '',
  camera_id: '',
  base_flow: 50,
  peak_multiplier: 2.0,
  is_active: true
})
const simulatorRules = {
  intersection_id: [{ required: true, message: '请选择路口', trigger: 'change' }]
}

// 数据来源对话框
const showSourceDialog = ref(false)
const sourceEditId = ref(null)
const sourceFormRef = ref(null)
const sourceForm = reactive({
  intersection_id: '',
  data_source_type: 'simulation',
  device_id: '',
  is_active: true,
  notes: ''
})
const sourceRules = {
  intersection_id: [{ required: true, message: '请选择路口', trigger: 'change' }],
  data_source_type: [{ required: true, message: '请选择数据来源类型', trigger: 'change' }]
}

// 绑定设备对话框
const showBindDialog = ref(false)
const bindForm = reactive({
  intersection_id: '',
  device_id: ''
})

// 计算属性：带路口名称的数据列表
const enrichedList = computed(() => {
  return dataList.value.map(item => ({
    ...item,
    intersection_name: intersectionsMap.value[item.intersection_id] || ''
  }))
})

// 计算属性：过滤后的列表
const filteredList = computed(() => {
  let result = enrichedList.value

  if (filterForm.source_type) {
    result = result.filter(item => item.data_source_type === filterForm.source_type)
  }

  if (filterForm.is_active !== '') {
    result = result.filter(item => item.is_active === filterForm.is_active)
  }

  if (filterForm.search) {
    const search = filterForm.search.toLowerCase()
    result = result.filter(item =>
      item.intersection_id?.toLowerCase().includes(search) ||
      item.intersection_name?.toLowerCase().includes(search)
    )
  }

  return result
})

// 获取路口列表
const fetchIntersections = async () => {
  try {
    const res = await api.get('/intersections/')
    availableIntersections.value = res.intersections
    const map = {}
    res.intersections.forEach(item => {
      map[item.id] = item.name
    })
    intersectionsMap.value = map
  } catch (error) {
    console.error('获取路口列表失败:', error)
  }
}

// 获取统计数据
const fetchSummary = async () => {
  try {
    const res = await getIntersectionSourceSummary()
    summary.value = res
  } catch (error) {
    console.error('获取统计数据失败:', error)
  }
}

// 获取数据来源列表
const fetchDataSources = async () => {
  sourceLoading.value = true
  try {
    const res = await getIntersectionSources({ limit: 100 })
    dataList.value = res || []
  } catch (error) {
    console.error('获取数据来源列表失败:', error)
  } finally {
    sourceLoading.value = false
  }
}

// 获取模拟器状态
const fetchSimulatorStatus = async () => {
  try {
    const res = await getSimulatorStatus()
    simulatorStatus.value = res
  } catch (error) {
    console.error('获取模拟器状态失败:', error)
  }
}

// 获取模拟器配置列表
const fetchSimulatorConfigs = async () => {
  simulatorLoading.value = true
  try {
    const res = await getSimulatorConfigs({ limit: 100 })
    simulatorConfigs.value = res || []
  } catch (error) {
    console.error('获取模拟器配置失败:', error)
  } finally {
    simulatorLoading.value = false
  }
}

// 刷新全部数据
const refreshAll = async () => {
  loading.value = true
  try {
    await Promise.all([
      fetchSummary(),
      fetchDataSources(),
      fetchIntersections(),
      fetchSimulatorStatus(),
      fetchSimulatorConfigs()
    ])
  } finally {
    loading.value = false
  }
}

// 格式化时间 - 使用北京时间显示
const formatTime = (time) => {
  if (!time) return '-'
  return new Date(time).toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false
  })
}

// ==================== 模拟器控制 ====================

const handleStartSimulator = async () => {
  controlLoading.value = true
  try {
    await controlSimulator('start', 300)
    ElMessage.success('模拟器已启动')
    await fetchSimulatorStatus()
  } catch (error) {
    ElMessage.error('启动失败: ' + (error.message || '未知错误'))
  } finally {
    controlLoading.value = false
  }
}

const handleStopSimulator = async () => {
  controlLoading.value = true
  try {
    await controlSimulator('stop')
    ElMessage.success('模拟器已停止')
    await fetchSimulatorStatus()
  } catch (error) {
    ElMessage.error('停止失败: ' + (error.message || '未知错误'))
  } finally {
    controlLoading.value = false
  }
}

const handleTriggerRun = async () => {
  controlLoading.value = true
  try {
    await triggerSimulatorRun()
    ElMessage.success('已触发立即执行')
    await fetchSimulatorStatus()
  } catch (error) {
    ElMessage.error('触发失败: ' + (error.message || '未知错误'))
  } finally {
    controlLoading.value = false
  }
}

const handleResetStats = async () => {
  try {
    await ElMessageBox.confirm('确定要重置模拟器统计数据吗？', '重置统计', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    await resetSimulatorStats()
    ElMessage.success('统计数据已重置')
    await fetchSimulatorStatus()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('重置失败')
    }
  }
}

// ==================== 模拟器配置管理 ====================

const handleEditSimulator = (row) => {
  simulatorEditId.value = row.id
  Object.assign(simulatorForm, {
    intersection_id: row.intersection_id,
    camera_id: row.camera_id || '',
    base_flow: row.base_flow || 50,
    peak_multiplier: row.peak_multiplier || 2.0,
    is_active: row.is_active
  })
  showSimulatorDialog.value = true
}

const handleSaveSimulator = async () => {
  try {
    await simulatorFormRef.value?.validate()
    if (simulatorEditId.value) {
      await updateSimulatorConfig(simulatorEditId.value, simulatorForm)
      ElMessage.success('配置已更新')
    } else {
      await createSimulatorConfig(simulatorForm)
      ElMessage.success('配置已创建')
    }
    showSimulatorDialog.value = false
    await fetchSimulatorConfigs()
  } catch (error) {
    if (error !== false) {
      ElMessage.error('保存失败')
    }
  }
}

const handleDeleteSimulator = async (row) => {
  try {
    await ElMessageBox.confirm('确定要删除该配置吗？', '删除确认', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    await deleteSimulatorConfig(row.id)
    ElMessage.success('配置已删除')
    await fetchSimulatorConfigs()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除失败')
    }
  }
}

const handleToggleSimulatorActive = async (row) => {
  try {
    if (row.is_active) {
      await deactivateSimulatorConfig(row.id)
      ElMessage.success('配置已停用')
    } else {
      await activateSimulatorConfig(row.id)
      ElMessage.success('配置已激活')
    }
    await fetchSimulatorConfigs()
  } catch (error) {
    ElMessage.error('操作失败')
  }
}

const handleBulkCreate = async () => {
  try {
    await ElMessageBox.confirm(
      '将为所有未配置模拟器的路口创建默认配置',
      '批量创建',
      { confirmButtonText: '确定', cancelButtonText: '取消', type: 'info' }
    )
    // 获取未配置模拟器的路口
    const configuredIds = new Set(simulatorConfigs.value.map(c => c.intersection_id))
    const unconfigured = availableIntersections.value.filter(i => !configuredIds.has(i.id))
    
    if (unconfigured.length === 0) {
      ElMessage.info('所有路口已配置')
      return
    }

    const configs = unconfigured.map(i => ({
      intersection_id: i.id,
      is_active: true
    }))

    await api.post('/simulator/configs/bulk', { configs })
    ElMessage.success(`已创建 ${configs.length} 个配置`)
    await fetchSimulatorConfigs()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('批量创建失败')
    }
  }
}

const resetSimulatorForm = () => {
  simulatorEditId.value = null
  simulatorFormRef.value?.resetFields()
  Object.assign(simulatorForm, {
    intersection_id: '',
    camera_id: '',
    base_flow: 50,
    peak_multiplier: 2.0,
    is_active: true
  })
}

// ==================== 数据来源管理 ====================

const handleFilter = () => {}

const handleEditSource = (row) => {
  sourceEditId.value = row.intersection_id
  Object.assign(sourceForm, {
    intersection_id: row.intersection_id,
    data_source_type: row.data_source_type,
    device_id: row.device_id || '',
    is_active: row.is_active,
    notes: row.notes || ''
  })
  showSourceDialog.value = true
}

const handleSaveSource = async () => {
  try {
    await sourceFormRef.value?.validate()
    if (sourceEditId.value) {
      await updateIntersectionSource(sourceEditId.value, {
        data_source_type: sourceForm.data_source_type,
        device_id: sourceForm.device_id || null,
        is_active: sourceForm.is_active,
        notes: sourceForm.notes || null
      })
      ElMessage.success('配置已更新')
    } else {
      await createIntersectionSource({
        intersection_id: sourceForm.intersection_id,
        data_source_type: sourceForm.data_source_type,
        device_id: sourceForm.device_id || null,
        is_active: sourceForm.is_active,
        notes: sourceForm.notes || null
      })
      ElMessage.success('配置已创建')
    }
    showSourceDialog.value = false
    await Promise.all([fetchDataSources(), fetchSummary()])
  } catch (error) {
    if (error !== false) {
      ElMessage.error('保存失败')
    }
  }
}

const handleToggleSourceType = async (row) => {
  const newType = row.data_source_type === 'real' ? 'simulation' : 'real'
  const typeName = newType === 'real' ? '真实' : '模拟'

  try {
    await ElMessageBox.confirm(
      `确定要将该路口切换为${typeName}路口吗？`,
      '切换数据来源',
      { confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning' }
    )
    await updateSourceType(row.intersection_id, newType)
    ElMessage.success(`已切换为${typeName}路口`)
    await Promise.all([fetchDataSources(), fetchSummary()])
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('切换失败')
    }
  }
}

const handleBindDevice = (row) => {
  Object.assign(bindForm, {
    intersection_id: row.intersection_id,
    device_id: row.device_id || ''
  })
  showBindDialog.value = true
}

const handleSaveBind = async () => {
  if (!bindForm.device_id) {
    ElMessage.warning('请输入设备ID')
    return
  }
  try {
    await bindDevice(bindForm.intersection_id, bindForm.device_id)
    ElMessage.success('设备绑定成功')
    showBindDialog.value = false
    await Promise.all([fetchDataSources(), fetchSummary()])
  } catch (error) {
    ElMessage.error('绑定失败')
  }
}

const handleUnbindDevice = async () => {
  try {
    await ElMessageBox.confirm('确定要解除设备绑定吗？', '解除绑定', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    await unbindDevice(bindForm.intersection_id)
    ElMessage.success('已解除设备绑定')
    showBindDialog.value = false
    await Promise.all([fetchDataSources(), fetchSummary()])
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('解除绑定失败')
    }
  }
}

const resetSourceForm = () => {
  sourceEditId.value = null
  sourceFormRef.value?.resetFields()
  Object.assign(sourceForm, {
    intersection_id: '',
    data_source_type: 'simulation',
    device_id: '',
    is_active: true,
    notes: ''
  })
}

// 页面加载
onMounted(() => {
  refreshAll()
})
</script>

<style scoped>
.source-manage-container {
  padding: 0;
}

.stats-row {
  margin-bottom: 20px;
}

.stat-card :deep(.el-card__body) {
  padding: 20px;
}

.stat-content {
  display: flex;
  align-items: center;
  gap: 16px;
}

.stat-icon {
  width: 56px;
  height: 56px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
}

.stat-icon.total {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
}

.stat-icon.real {
  background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
}

.stat-icon.simulation {
  background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
}

.stat-icon.device {
  background: linear-gradient(135deg, #43e97b 0%, #38f9d7 100%);
}

.stat-info {
  flex: 1;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: #303133;
  line-height: 1;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-top: 8px;
}

.control-panel {
  margin-bottom: 20px;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.panel-title {
  font-weight: 600;
  font-size: 16px;
}

.control-content {
  padding: 10px 0;
}

.control-info {
  margin-bottom: 20px;
}

.info-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.info-label {
  color: #909399;
  font-size: 14px;
}

.info-value {
  color: #303133;
  font-weight: 500;
}

.control-actions {
  display: flex;
  gap: 12px;
}

.main-card {
  margin-bottom: 20px;
}

.tab-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.text-muted {
  color: #c0c4cc;
}
</style>
