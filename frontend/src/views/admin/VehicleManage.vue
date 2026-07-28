<template>
  <div class="vehicle-manage">
    <!-- 统计卡片区 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :span="6">
        <div class="stat-card">
          <div class="stat-icon" style="background: #e6f7ff;">
            <el-icon style="color: #409EFF; font-size: 24px;"><Van /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.total_vehicles }}</div>
            <div class="stat-label">车辆总数</div>
          </div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="stat-card">
          <div class="stat-icon" style="background: #fff7e6;">
            <el-icon style="color: #E6A23C; font-size: 24px;"><Warning /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.dangerous_vehicles }}</div>
            <div class="stat-label">危险品车辆</div>
          </div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="stat-card">
          <div class="stat-icon" style="background: #f6ffed;">
            <el-icon style="color: #67C23A; font-size: 24px;"><Timer /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.recent_passages }}</div>
            <div class="stat-label">今日通行</div>
          </div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="stat-card">
          <div class="stat-icon" style="background: #fff0f6;">
            <el-icon style="color: #F56C6C; font-size: 24px;"><AlarmClock /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.violation_total }}</div>
            <div class="stat-label">违章总数</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 工具栏 -->
    <div class="toolbar">
      <div class="toolbar-left">
        <el-input
          v-model="searchKeyword"
          placeholder="搜索车牌号/车主"
          style="width: 200px;"
          clearable
          @keyup.enter="handleSearch"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        
        <el-select v-model="filterType" placeholder="车辆类型" clearable style="width: 130px;">
          <el-option label="全部" value="" />
          <el-option label="私家车" value="private" />
          <el-option label="出租车" value="taxi" />
          <el-option label="网约车" value="rideshare" />
          <el-option label="货车" value="truck" />
          <el-option label="公交车" value="bus" />
          <el-option label="摩托车" value="motorcycle" />
          <el-option label="紧急车辆" value="emergency" />
        </el-select>
        
        <el-select v-model="filterDangerous" placeholder="危险品" clearable style="width: 110px;">
          <el-option label="全部" value="" />
          <el-option label="危险品" :value="true" />
          <el-option label="普通" :value="false" />
        </el-select>

        <el-select v-model="filterIntersection" placeholder="路口（最近72h）" clearable filterable style="width: 180px;">
          <el-option label="全部路口" value="" />
          <el-option
            v-for="i in intersections"
            :key="i.id"
            :label="i.name"
            :value="i.id"
          />
        </el-select>

        <el-button type="primary" @click="handleSearch">搜索</el-button>
        <el-button @click="handleReset">重置</el-button>
      </div>
      
      <div class="toolbar-right">
        <el-button type="primary" @click="handleAdd">新增车辆</el-button>
      </div>
    </div>

    <!-- 数据表格 -->
    <el-table
      v-loading="loading"
      :data="vehicles"
      border
      stripe
      style="width: 100%"
      @sort-change="handleSortChange"
    >
      <el-table-column prop="license_plate" label="车牌号" width="140" sortable="custom">
        <template #default="{ row }">
          <el-tag type="info" effect="plain">{{ row.license_plate }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="抓拍图" width="80" align="center">
        <template #default="{ row }">
          <el-image
            v-if="row.last_passage_image_url"
            :src="row.last_passage_image_url"
            :preview-src-list="[row.last_passage_image_url]"
            :preview-teleported="true"
            fit="cover"
            class="plate-thumb"
            loading="lazy"
            hide-on-click-modal
          >
            <template #error>
              <div class="plate-thumb-error"><el-icon><Picture /></el-icon></div>
            </template>
          </el-image>
          <span v-else class="text-muted">—</span>
        </template>
      </el-table-column>
      <el-table-column prop="type" label="类型" width="100" sortable="custom">
        <template #default="{ row }">
          <el-tag :type="getTypeTagType(row.type)">{{ getTypeLabel(row.type) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="owner_name" label="车主" width="120">
        <template #default="{ row }">
          <span v-if="row.owner_name">{{ row.owner_name }}</span>
          <span v-else class="text-muted">-</span>
        </template>
      </el-table-column>
      <el-table-column prop="owner_phone" label="联系电话" width="130">
        <template #default="{ row }">
          <span v-if="row.owner_phone">{{ row.owner_phone }}</span>
          <span v-else class="text-muted">-</span>
        </template>
      </el-table-column>
      <el-table-column prop="priority_level" label="优先级" width="100" sortable="custom">
        <template #default="{ row }">
          <el-rate v-model="row.priority_level" :max="10" disabled size="small" />
        </template>
      </el-table-column>
      <el-table-column prop="is_dangerous" label="危险品" width="80" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.is_dangerous" type="danger" size="small">危险</el-tag>
          <el-tag v-else type="info" size="small">普通</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="violation_count" label="违章" width="70" sortable="custom">
        <template #default="{ row }">
          <span :class="row.violation_count > 0 ? 'text-danger' : ''">
            {{ row.violation_count }}
          </span>
        </template>
      </el-table-column>
      <el-table-column prop="passage_count" label="通行" width="80" sortable="custom">
        <template #default="{ row }">
          <span :class="row.passage_count > 0 ? 'text-success' : ''">
            {{ row.passage_count }}
          </span>
        </template>
      </el-table-column>
      <el-table-column prop="last_seen" label="最后出现" width="160" sortable="custom">
        <template #default="{ row }">
          <span v-if="row.last_seen">{{ formatTime(row.last_seen) }}</span>
          <span v-else class="text-muted">未记录</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" fixed="right" width="180">
        <template #default="scope">
          <el-button size="small" link type="primary" @click="handleViewPassages(scope.row)">
            通行记录
          </el-button>
          <el-button size="small" @click="handleEdit(scope.row)">编辑</el-button>
          <el-button size="small" type="danger" @click="handleDelete(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 分页 -->
    <div class="pagination-wrapper">
      <el-pagination
        v-model:current-page="pagination.page"
        v-model:page-size="pagination.pageSize"
        :page-sizes="[10, 20, 50, 100]"
        :total="pagination.total"
        layout="total, sizes, prev, pager, next, jumper"
        @size-change="handlePageChange"
        @current-change="handlePageChange"
      />
    </div>

    <!-- 编辑对话框 -->
    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑车辆' : '新增车辆'" width="600px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="车牌号" prop="license_plate">
              <el-input v-model="form.license_plate" placeholder="如: 京A12345" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="车辆类型" prop="type">
              <el-select v-model="form.type" placeholder="请选择">
                <el-option label="私家车" value="private" />
                <el-option label="出租车" value="taxi" />
                <el-option label="网约车" value="rideshare" />
                <el-option label="货车" value="truck" />
                <el-option label="公交车" value="bus" />
                <el-option label="摩托车" value="motorcycle" />
                <el-option label="紧急车辆" value="emergency" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="车主姓名">
              <el-input v-model="form.owner_name" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="联系电话">
              <el-input v-model="form.owner_phone" placeholder="手机号码" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="优先级">
              <el-input-number v-model="form.priority_level" :min="1" :max="10" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="危险品">
              <el-switch v-model="form.is_dangerous" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">确定</el-button>
      </template>
    </el-dialog>

    <!-- 通行记录对话框 -->
    <el-dialog 
      v-model="passageDialogVisible" 
      :title="`通行记录 - ${currentVehiclePlate}`" 
      width="1000px"
      :destroy-on-close="true"
    >
      <div class="passage-dialog-content">
        <!-- 地图区域 (占主要空间) -->
        <div class="map-section">
          <div ref="passageMapContainer" class="passage-map"></div>
          <div v-if="allPassages.length === 0 && !passageLoading" class="map-empty">
            暂无轨迹数据
          </div>
        </div>
        
        <!-- 时间范围选择条 -->
        <div class="time-range-section" v-if="allPassages.length > 0">
          <div class="time-range-header">
            <span class="time-range-label">时间范围筛选</span>
            <span class="time-range-info">
              {{ formatTimeForRange(timeRangeStart) }} ~ {{ formatTimeForRange(timeRangeEnd) }}
            </span>
          </div>
          <div class="time-slider-container">
            <span class="time-extreme">{{ formatTimeForRange(dataTimeMin) }}</span>
            <el-slider
              v-model="timeRange"
              range
              :min="0"
              :max="100"
              :step="1"
              :format-tooltip="formatTimeTooltip"
              @change="handleTimeRangeChange"
            />
            <span class="time-extreme">{{ formatTimeForRange(dataTimeMax) }}</span>
          </div>
        </div>
        
        <!-- 表格区域 -->
        <div class="table-section">
          <el-table 
            :data="filteredPassages" 
            border 
            max-height="180"
            v-loading="passageLoading"
            highlight-current-row
            @row-click="handlePassageRowClick"
          >
            <el-table-column prop="timestamp" label="通行时间" width="170">
              <template #default="{ row }">
                <span class="time-cell">{{ formatTime(row.timestamp) }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="intersection_name" label="路口" width="120">
              <template #default="{ row }">
                {{ row.intersection_name || getIntersectionName(row.intersection_id) }}
              </template>
            </el-table-column>
            <el-table-column prop="direction" label="方向" width="80">
              <template #default="{ row }">
                <el-tag size="small">{{ getDirectionLabel(row.direction) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="speed" label="车速" width="80">
              <template #default="{ row }">
                {{ row.speed ? row.speed + ' km/h' : '-' }}
              </template>
            </el-table-column>
            <el-table-column prop="camera_id" label="摄像头" min-width="150" show-overflow-tooltip />
          </el-table>
        </div>
      </div>
      <template #footer>
        <span class="passage-info" v-if="allPassages.length > 0">
          共 {{ filteredPassages.length }} / {{ allPassages.length }} 条记录
        </span>
        <el-button @click="passageDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, nextTick, watch, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Van, Warning, Timer, AlarmClock, Picture } from '@element-plus/icons-vue'
import api from '@/utils/api'
import { getVehiclesWithImages } from '@/api/vehicle'
import loadAMap from '@/utils/amap'

// 状态
const loading = ref(false)
const submitting = ref(false)
const passageLoading = ref(false)
const dialogVisible = ref(false)
const passageDialogVisible = ref(false)
const isEdit = ref(false)
const formRef = ref(null)

// 通行记录相关
const passages = ref([])
const allPassages = ref([])  // 所有通行记录
const intersections = ref([])
const roads = ref([])
const currentVehiclePlate = ref('')
const passageMapContainer = ref(null)
let passageMapInstance = null
let passageAMapInstance = null
let trackPolyline = null
let trackMarkers = []
let infoWindow = null

// 时间范围筛选
const timeRange = ref([0, 100])
const dataTimeMin = ref(null)
const dataTimeMax = ref(null)
const timeRangeStart = ref(null)
const timeRangeEnd = ref(null)

// 车辆列表
const vehicles = ref([])

// 方向映射
const directionMap = {
  in: '驶入',
  out: '驶出',
  straight: '直行',
  left: '左转',
  right: '右转',
  'u_turn': '掉头'
}

const getDirectionLabel = (dir) => directionMap[dir] || dir || '-'

// 获取路口名称
const getIntersectionName = (id) => {
  const intersection = intersections.value.find(i => i.id === id)
  return intersection ? intersection.name : id
}

// 筛选后的通行记录
const filteredPassages = computed(() => {
  if (!timeRangeStart.value || !timeRangeEnd.value) {
    return allPassages.value
  }
  const startMs = timeRangeStart.value.getTime ? timeRangeStart.value.getTime() : timeRangeStart.value
  const endMs = timeRangeEnd.value.getTime ? timeRangeEnd.value.getTime() : timeRangeEnd.value
  
  return allPassages.value.filter(p => {
    const pTime = new Date(p.timestamp).getTime()
    return pTime >= startMs && pTime <= endMs
  })
})

// 时间范围格式化
const formatTimeForRange = (date) => {
  if (!date) return '-'
  const d = date instanceof Date ? date : new Date(date)
  return `${d.getMonth() + 1}/${d.getDate()} ${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`
}

const formatTimeTooltip = (val) => {
  if (!dataTimeMin.value || !dataTimeMax.value) return val
  const minMs = dataTimeMin.value instanceof Date ? dataTimeMin.value.getTime() : dataTimeMin.value
  const maxMs = dataTimeMax.value instanceof Date ? dataTimeMax.value.getTime() : dataTimeMax.value
  const totalMs = maxMs - minMs
  const ms = minMs + (totalMs * val / 100)
  const d = new Date(ms)
  return `${d.getMonth() + 1}/${d.getDate()} ${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`
}

// 更新时间范围
let mapReady = false
const handleTimeRangeChange = () => {
  if (!dataTimeMin.value || !dataTimeMax.value) return
  const minMs = dataTimeMin.value instanceof Date ? dataTimeMin.value.getTime() : dataTimeMin.value
  const maxMs = dataTimeMax.value instanceof Date ? dataTimeMax.value.getTime() : dataTimeMax.value
  const totalMs = maxMs - minMs
  const startMs = minMs + (totalMs * timeRange.value[0] / 100)
  const endMs = minMs + (totalMs * timeRange.value[1] / 100)
  timeRangeStart.value = new Date(startMs)
  timeRangeEnd.value = new Date(endMs)
  
  // 只有在地图准备好后才更新地图轨迹
  if (mapReady) {
    renderTrack()
  }
}

// 监听时间范围变化，更新地图
watch([timeRangeStart, timeRangeEnd], () => {
  if (mapReady) {
    renderTrack()
  }
})

const searchKeyword = ref('')
const filterType = ref('')
const filterDangerous = ref('')
const filterIntersection = ref('')

// 分页
const pagination = reactive({
  page: 1,
  pageSize: 20,
  total: 0
})

// 排序
const sortConfig = reactive({
  prop: '',
  order: ''
})

// 统计
const statistics = reactive({
  total_vehicles: 0,
  dangerous_vehicles: 0,
  recent_passages: 0,
  violation_total: 0,
  vehicles_by_type: {}
})

// 表单
const form = ref({
  license_plate: '',
  type: 'private',
  owner_name: '',
  owner_phone: '',
  priority_level: 1,
  is_dangerous: false
})

// 表单验证
const rules = {
  license_plate: [
    { required: true, message: '请输入车牌号', trigger: 'blur' }
  ],
  type: [
    { required: true, message: '请选择车辆类型', trigger: 'change' }
  ]
}

// 类型映射
const typeMap = {
  private: { label: '私家车', tagType: '' },
  taxi: { label: '出租车', tagType: 'success' },
  rideshare: { label: '网约车', tagType: 'warning' },
  truck: { label: '货车', tagType: 'danger' },
  bus: { label: '公交车', tagType: 'info' },
  motorcycle: { label: '摩托车', tagType: '' },
  emergency: { label: '紧急车辆', tagType: 'danger' },
  dangerous: { label: '危险品', tagType: 'danger' }
}

const getTypeLabel = (type) => typeMap[type]?.label || type
const getTypeTagType = (type) => typeMap[type]?.tagType || 'info'

// 时间格式化
const formatTime = (time) => {
  if (!time) return ''
  if (typeof time === 'string') {
    return time.replace('T', ' ').substring(0, 19)
  }
  return new Date(time).toLocaleString('zh-CN', { hour12: false })
}

// 加载数据
const fetchVehicles = async () => {
  loading.value = true
  try {
    const params = {
      skip: (pagination.page - 1) * pagination.pageSize,
      limit: pagination.pageSize,
      search: searchKeyword.value || undefined,
      vehicle_type: filterType.value || undefined,
      is_dangerous: filterDangerous.value !== '' ? filterDangerous.value : undefined,
      intersection_id: filterIntersection.value || undefined,
      hours: 72,
      sort_by: sortConfig.prop || undefined,
      sort_order: sortConfig.order === 'ascending' ? 'asc' : 'desc'
    }

    const res = await getVehiclesWithImages(params)

    // 处理分页响应
    vehicles.value = res.items || []
    pagination.total = res.total || 0
  } catch (error) {
    console.error('获取车辆列表失败', error)
    ElMessage.error('获取车辆列表失败')
  } finally {
    loading.value = false
  }
}

// 加载统计
const fetchStatistics = async () => {
  try {
    const res = await api.get('/vehicles/stats/overview')
    Object.assign(statistics, res)
  } catch (error) {
    console.error('获取统计数据失败', error)
  }
}

// 搜索
const handleSearch = () => {
  pagination.page = 1
  fetchVehicles()
}

// 重置
const handleReset = () => {
  searchKeyword.value = ''
  filterType.value = ''
  filterDangerous.value = ''
  filterIntersection.value = ''
  sortConfig.prop = ''
  sortConfig.order = ''
  pagination.page = 1
  fetchVehicles()
}

// 分页
const handlePageChange = () => {
  fetchVehicles()
}

// 排序
const handleSortChange = ({ prop, order }) => {
  sortConfig.prop = prop
  sortConfig.order = order
  fetchVehicles()
}

// 新增
const handleAdd = () => {
  form.value = {
    license_plate: '',
    type: 'private',
    owner_name: '',
    owner_phone: '',
    priority_level: 1,
    is_dangerous: false
  }
  isEdit.value = false
  dialogVisible.value = true
}

// 编辑
const handleEdit = (row) => {
  form.value = { ...row }
  isEdit.value = true
  dialogVisible.value = true
}

// 删除
const handleDelete = async (id) => {
  try {
    await ElMessageBox.confirm('确认删除该车辆吗?', '提示', { type: 'warning' })
    await api.delete(`/vehicles/${id}`)
    ElMessage.success('删除成功')
    fetchVehicles()
    fetchStatistics()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除失败')
    }
  }
}

// 查看通行记录
const handleViewPassages = async (row) => {
  passageDialogVisible.value = true
  passageLoading.value = true
  passages.value = []
  allPassages.value = []
  currentVehiclePlate.value = row.license_plate
  
  try {
    // 并行获取通行记录、路口和道路数据
    const [passageRes, intersectionRes, roadRes] = await Promise.all([
      api.get(`/vehicles/${row.id}/passages`),
      api.get('/intersections/'),
      api.get('/roads/')
    ])
    
    allPassages.value = passageRes.passages || []
    passages.value = allPassages.value
    intersections.value = intersectionRes.intersections || []
    roads.value = roadRes.roads || []
    
    // 设置时间范围
    if (allPassages.value.length > 0) {
      const times = allPassages.value.map(p => new Date(p.timestamp).getTime())
      dataTimeMin.value = new Date(Math.min(...times))
      dataTimeMax.value = new Date(Math.max(...times))
      timeRange.value = [0, 100]
      // 立即更新初始时间范围
      handleTimeRangeChange()
    } else {
      dataTimeMin.value = null
      dataTimeMax.value = null
      timeRangeStart.value = null
      timeRangeEnd.value = null
    }
    
    // 等待对话框渲染完成后初始化地图
    await nextTick()
    setTimeout(() => {
      initPassageMap()
    }, 100)
  } catch (error) {
    console.error('获取通行记录失败', error)
    ElMessage.error('获取通行记录失败')
  } finally {
    passageLoading.value = false
  }
}

// 初始化通行记录地图
const initPassageMap = async () => {
  if (!passageMapContainer.value) return
  if (allPassages.value.length === 0) return
  
  try {
    const AMap = await loadAMap()
    passageAMapInstance = AMap
    
    // 计算中心点（基于所有数据）
    const passageCoords = allPassages.value
      .map(p => {
        const int = intersections.value.find(i => i.id === p.intersection_id)
        return int ? { lng: Number(int.longitude), lat: Number(int.latitude) } : null
      })
      .filter(c => c && c.lng && c.lat)
    
    let center = [114.2695, 30.4590]
    if (passageCoords.length > 0) {
      const lngs = passageCoords.map(c => c.lng)
      const lats = passageCoords.map(c => c.lat)
      center = [lngs.reduce((a, b) => a + b) / lngs.length, lats.reduce((a, b) => a + b) / lats.length]
    }
    
    // 清除旧地图实例
    if (passageMapInstance) {
      passageMapInstance.destroy()
      passageMapInstance = null
    }
    
    passageMapInstance = new AMap.Map(passageMapContainer.value, {
      zoom: 15,
      center: center,
      mapStyle: 'amap://styles/whitesmoke',
      viewMode: '2D',
      features: ['bg', 'road']
    })
    
    // 渲染路网和轨迹
    renderRoadNetwork()
    renderTrack()
    mapReady = true  // 标记地图已准备好
    
    // 地图加载完成后自适应视野
    passageMapInstance.on('complete', () => {
      setTimeout(() => {
        if (passageMapInstance) {
          passageMapInstance.setFitView()
        }
      }, 200)
    })
  } catch (e) {
    console.error('地图初始化失败', e)
  }
}

// 计算道路路径（支持中间点）
const getRoadPath = (road) => {
  const start = intersections.value.find(i => i.id === road.start_intersection_id)
  const end = intersections.value.find(i => i.id === road.end_intersection_id)
  
  if (!start || !end) return null
  
  const startLng = Number(start.longitude)
  const startLat = Number(start.latitude)
  const endLng = Number(end.longitude)
  const endLat = Number(end.latitude)
  
  if (!startLng || !startLat || !endLng || !endLat) return null
  
  // 1. 如果有中间点（coordinates），则与起点终点合并形成完整路径
  if (road.coordinates && Array.isArray(road.coordinates) && road.coordinates.length >= 1) {
    const path = [[startLng, startLat]]
    path.push(...road.coordinates.map(p => [Number(p.longitude), Number(p.latitude)]))
    path.push([endLng, endLat])
    return path
  }
  
  // 2. 如果没有中间点，直接连接起点和终点
  return [[startLng, startLat], [endLng, endLat]]
}

// 渲染路网
const renderRoadNetwork = () => {
  if (!passageMapInstance || !passageAMapInstance) return
  const AMap = passageAMapInstance
  
  // 道路颜色映射
  const roadTypeColors = {
    main_road: '#409eff',
    secondary: '#67c23a',
    branch: '#909399'
  }
  
  // 渲染道路
  roads.value.forEach(road => {
    const path = getRoadPath(road)
    if (!path || path.length < 2) return
    
    const strokeColor = roadTypeColors[road.type] || '#409eff'
    
    const polyline = new AMap.Polyline({
      path: path,
      strokeColor: strokeColor,
      strokeWeight: road.type === 'main_road' ? 6 : 4,
      strokeOpacity: 0.6,
      bubble: true
    })
    
    passageMapInstance.add(polyline)
  })
  
  // 渲染路口
  intersections.value.forEach(int => {
    const lng = Number(int.longitude)
    const lat = Number(int.latitude)
    if (!lng || !lat) return
    
    const circleMarker = new AMap.CircleMarker({
      center: [lng, lat],
      radius: 10,
      fillColor: '#409eff',
      strokeColor: '#fff',
      strokeWeight: 2
    })
    
    const text = new AMap.Text({
      text: int.name,
      position: [lng, lat],
      style: {
        color: '#fff',
        fontSize: '11px',
        fontWeight: 'bold',
        backgroundColor: 'rgba(0,0,0,0.6)',
        padding: '2px 6px',
        borderRadius: '3px'
      },
      offset: new AMap.Pixel(-10, -15)
    })
    
    passageMapInstance.add(circleMarker)
    passageMapInstance.add(text)
  })
}

// 渲染轨迹
const renderTrack = () => {
  if (!passageMapInstance || !passageAMapInstance) return
  if (filteredPassages.value.length === 0) return
  
  const AMap = passageAMapInstance
  
  // 清除旧轨迹
  if (trackPolyline) {
    passageMapInstance.remove(trackPolyline)
    trackPolyline = null
  }
  trackMarkers.forEach(m => passageMapInstance.remove(m))
  trackMarkers = []
  
  // 按时间排序
  const sortedPassages = [...filteredPassages.value].sort((a, b) => 
    new Date(a.timestamp) - new Date(b.timestamp)
  )
  
  // 构建轨迹路径
  const path = []
  sortedPassages.forEach((p, index) => {
    const int = intersections.value.find(i => i.id === p.intersection_id)
    if (int && int.longitude && int.latitude) {
      path.push([Number(int.longitude), Number(int.latitude)])
    }
  })
  
  if (path.length < 2) return
  
  // 绘制轨迹线
  trackPolyline = new AMap.Polyline({
    path: path,
    strokeColor: '#ff6600',
    strokeWeight: 4,
    strokeOpacity: 0.8,
    borderWeight: 2,
    showDir: true
  })
  passageMapInstance.add(trackPolyline)
  
  // 绘制轨迹点标记
  sortedPassages.forEach((p, index) => {
    const int = intersections.value.find(i => i.id === p.intersection_id)
    if (!int || !int.longitude || !int.latitude) return
    
    const isFirst = index === 0
    const isLast = index === sortedPassages.length - 1
    const markerColor = isFirst ? '#67c23a' : (isLast ? '#f56c6c' : '#409eff')
    
    const marker = new AMap.Marker({
      position: [Number(int.longitude), Number(int.latitude)],
      content: `<div style="
        background: ${markerColor};
        color: #fff;
        padding: 4px 8px;
        border-radius: 50%;
        font-size: 12px;
        font-weight: bold;
        text-align: center;
        line-height: 20px;
        box-shadow: 0 2px 6px rgba(0,0,0,0.3);
        border: 2px solid #fff;
      ">${index + 1}</div>`,
      offset: new AMap.Pixel(-12, -12)
    })
    
    // 鼠标悬停显示信息
    marker.on('mouseover', () => {
      if (infoWindow) infoWindow.close()
      const time = formatTime(p.timestamp)
      const direction = getDirectionLabel(p.direction)
      const name = int.name || p.intersection_id
      
      infoWindow = new AMap.InfoWindow({
        isCustom: true,
        content: `<div style="
          padding: 10px 14px;
          background: #fff;
          border-radius: 8px;
          box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        ">
          <div style="font-weight: bold; color: #409eff; margin-bottom: 6px;">${name}</div>
          <div style="color: #666; font-size: 12px;">时间: ${time}</div>
          <div style="color: #666; font-size: 12px;">方向: ${direction}</div>
          <div style="color: #666; font-size: 12px;">车速: ${p.speed ? p.speed + ' km/h' : '-'}</div>
        </div>`,
        offset: new AMap.Pixel(0, -25)
      })
      infoWindow.open(passageMapInstance, [Number(int.longitude), Number(int.latitude)])
    })
    
    marker.on('mouseout', () => {
      if (infoWindow) {
        setTimeout(() => infoWindow.close(), 100)
      }
    })
    
    passageMapInstance.add(marker)
    trackMarkers.push(marker)
  })
}

// 点击表格行
const handlePassageRowClick = (row) => {
  if (!passageMapInstance || !passageAMapInstance) return
  
  const int = intersections.value.find(i => i.id === row.intersection_id)
  if (!int || !int.longitude || !int.latitude) return
  
  // 定位到该点
  passageMapInstance.setCenter([Number(int.longitude), Number(int.latitude)])
  passageMapInstance.setZoom(17)
  
  // 找到该点在轨迹中的位置
  const sortedPassages = [...passages.value].sort((a, b) => 
    new Date(a.timestamp) - new Date(b.timestamp)
  )
  const index = sortedPassages.findIndex(p => p.id === row.id)
  
  // 高亮对应标记
  if (index >= 0 && trackMarkers[index]) {
    trackMarkers.forEach((m, i) => {
      // 可以添加高亮效果
    })
  }
}

// 提交表单
const submitForm = async () => {
  if (!formRef.value) return
  await formRef.value.validate(async (valid) => {
    if (!valid) return
    
    submitting.value = true
    try {
      if (isEdit.value) {
        await api.put(`/vehicles/${form.value.id}`, form.value)
        ElMessage.success('更新成功')
      } else {
        await api.post('/vehicles/', form.value)
        ElMessage.success('创建成功')
      }
      dialogVisible.value = false
      fetchVehicles()
      fetchStatistics()
    } catch (error) {
      ElMessage.error(error.response?.data?.detail || '操作失败')
    } finally {
      submitting.value = false
    }
  })
}

// 加载路口列表（用于顶部过滤）
const fetchIntersections = async () => {
  try {
    const res = await api.get('/intersections/')
    // 接口返回 {total, intersections: [...]}，兼容其他形状
    intersections.value = Array.isArray(res)
      ? res
      : (res.items || res.intersections || res.data || [])
  } catch (error) {
    console.error('获取路口列表失败', error)
  }
}

onMounted(() => {
  fetchVehicles()
  fetchStatistics()
  fetchIntersections()
})
</script>

<style scoped>
.vehicle-manage {
  padding: 20px;
  background: #f5f7fa;
  min-height: calc(100vh - 140px);
}

.stats-row {
  margin-bottom: 20px;
}

.stat-card {
  display: flex;
  align-items: center;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.08);
}

.stat-icon {
  width: 56px;
  height: 56px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 16px;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-top: 4px;
}

.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  background: #fff;
  border-radius: 8px;
  margin-bottom: 16px;
}

.toolbar-left, .toolbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.pagination-wrapper {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
  padding: 16px;
  background: #fff;
  border-radius: 8px;
}

.text-muted {
  color: #c0c4cc;
}

.text-danger {
  color: #f56c6c;
  font-weight: bold;
}

.text-success {
  color: #67c23a;
  font-weight: 500;
}

/* 通行记录对话框样式 */
.passage-dialog-content {
  display: flex;
  flex-direction: column;
  height: 500px;
}

.map-section {
  flex: 3;
  position: relative;
  border-radius: 8px;
  overflow: hidden;
  background: #f5f7fa;
}

.passage-map {
  width: 100%;
  height: 100%;
  min-height: 350px;
}

.map-empty {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  color: #909399;
  font-size: 14px;
}

.table-section {
  flex: 1;
  margin-top: 12px;
  min-height: 180px;
  max-height: 200px;
}

.table-section :deep(.el-table) {
  border-radius: 8px;
}

.table-section :deep(.el-table__header th) {
  background-color: #f5f7fa;
  color: #606266;
  font-weight: 600;
}

.time-cell {
  font-size: 12px;
  color: #606266;
}

.passage-info {
  color: #909399;
  font-size: 13px;
}

/* 时间范围选择条样式 */
.time-range-section {
  padding: 12px 16px;
  background: #f5f7fa;
  border-radius: 8px;
  margin: 12px 0;
}

.time-range-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.time-range-label {
  font-size: 13px;
  font-weight: 500;
  color: #606266;
}

.time-range-info {
  font-size: 12px;
  color: #409eff;
  font-weight: 500;
}

.time-slider-container {
  display: flex;
  align-items: center;
  gap: 12px;
}

.time-slider-container .el-slider {
  flex: 1;
}

.time-extreme {
  font-size: 11px;
  color: #909399;
  min-width: 80px;
  text-align: center;
}

/* 列表抓拍图缩略图 */
.plate-thumb {
  width: 56px;
  height: 40px;
  border-radius: 4px;
  display: block;
}

.plate-thumb :deep(.el-image__inner) {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.plate-thumb-error {
  width: 56px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f7fa;
  color: #c0c4cc;
  border-radius: 4px;
  font-size: 18px;
}
</style>
