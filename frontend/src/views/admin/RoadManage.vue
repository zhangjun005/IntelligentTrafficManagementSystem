<template>
  <div class="road-manage-container">
    <!-- 工具栏 -->
    <div class="map-toolbar">
      <div class="toolbar-left">
        <span class="toolbar-title">
          <el-icon><Operation /></el-icon>
          道路管理
        </span>
        <el-tag v-if="currentMode" type="warning" style="margin-left: 10px">
          {{ currentMode === 'add_intersection' ? '添加路口 (地图模式)' : '添加道路' }}
        </el-tag>
      </div>
      <div class="toolbar-center">
        <el-input 
          v-model="searchKeyword" 
          placeholder="搜索路口/道路..." 
          clearable
          @input="handleSearch"
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>
      </div>
      <div class="toolbar-right">
        <el-button type="primary" @click="handleAddIntersection(false)">
          <el-icon><Plus /></el-icon> 添加路口
        </el-button>
        <el-button type="info" @click="handleAddIntersection(true)">
          <el-icon><Location /></el-icon> 地图选点
        </el-button>
        <el-button type="success" @click="handleAddRoad">
          <el-icon><Plus /></el-icon> 添加道路
        </el-button>
        <el-button @click="handleCancel">
          <el-icon><Close /></el-icon> 取消
        </el-button>
        <el-button @click="fitAllMarkers" title="全览">
          <el-icon><FullScreen /></el-icon>
        </el-button>
      </div>
    </div>

    <!-- 统计卡片 -->
    <el-row :gutter="20" class="statistics-cards">
      <el-col :xs="12" :sm="6">
        <div class="stat-card stat-intersection">
          <div class="stat-icon">
            <el-icon :size="28"><Location /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ intersections.length }}</div>
            <div class="stat-label">路口总数</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6">
        <div class="stat-card stat-road">
          <div class="stat-icon">
            <el-icon :size="28"><Operation /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ roads.length }}</div>
            <div class="stat-label">道路总数</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6">
        <div class="stat-card stat-normal">
          <div class="stat-icon">
            <el-icon :size="28"><Warning /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ congestedRoadCount }}</div>
            <div class="stat-label">拥堵道路</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6">
        <div class="stat-card stat-warning">
          <div class="stat-icon">
            <el-icon :size="28"><Warning /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ warningRoadCount }}</div>
            <div class="stat-label">施工/维护中</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 视图模式切换 -->
    <div class="view-mode-tabs">
      <button 
        :class="{ active: viewMode === '2d' }"
        @click="viewMode = '2d'"
      >
        <el-icon><MapLocation /></el-icon> 2D视图
      </button>
      <button 
        :class="{ active: viewMode === '3d' }"
        @click="viewMode = '3d'"
      >
        <el-icon><Box /></el-icon> 3D视图
      </button>
    </div>

    <div class="content-wrapper">
      <!-- 2D地图 -->
      <MapView
        v-if="viewMode === '2d'"
        ref="mapViewRef"
        :intersections="intersections"
        :roads="roads"
        :cameras="[]"
        :showRoads="true"
        :showIntersections="true"
        :showCameras="false"
        :clickable="currentMode === 'add_intersection'"
        @intersectionClick="handleMapIntersectionClick"
        @roadClick="handleMapRoadClick"
        @mapClick="handleMapClick"
      >
        <!-- 图例 -->
        <div class="map-legend">
          <div class="legend-title">图例</div>
          <div class="legend-item">
            <span class="legend-line" style="background: #00ff00;"></span> 畅通
          </div>
          <div class="legend-item">
            <span class="legend-line" style="background: #ffaa00;"></span> 缓行
          </div>
          <div class="legend-item">
            <span class="legend-line" style="background: #ff0000;"></span> 拥堵
          </div>
          <div class="legend-divider"></div>
          <div class="legend-item">
            <span class="legend-line" style="background: #3f51b5;"></span> 道路
          </div>
          <div class="legend-item">
            <span class="legend-circle" style="background: #409eff;"></span> 路口
          </div>
        </div>
      </MapView>

      <!-- 3D地图 -->
      <Map3D
        v-else
        ref="map3DRef"
        :intersections="processedIntersections"
        :roads="processedRoads"
        :cameras="[]"
        :showControls="true"
        :maxRange="5000"
        @intersectionClick="handleMapIntersectionClick"
        @roadClick="handleMapRoadClick"
      />

      <div class="sidebar">
        <el-tabs v-model="activeTab">
          <el-tab-pane label="道路管理" name="road">
            <div class="sidebar-header">
              <span class="sidebar-count">共 {{ filteredRoads.length }} 条</span>
              <el-button type="primary" size="small" @click="handleAddRoad">新增道路</el-button>
            </div>
            <el-table 
              :data="filteredRoads" 
              border 
              size="small" 
              style="width: 100%; margin-top: 10px;"
              highlight-current-row
              @row-click="handleRoadRowClick"
            >
              <el-table-column prop="id" label="ID" width="70" />
              <el-table-column prop="name" label="名称" min-width="70" show-overflow-tooltip />
              <el-table-column prop="status" label="状态" width="65">
                <template #default="scope">
                  <el-tag :type="getStatusType(scope.row.status)" size="small">
                    {{ getStatusText(scope.row.status) }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="拥堵" width="80">
                <template #default="scope">
                  <el-tag :type="getCongestionTagType(scope.row.congestion_level)" size="small">
                    {{ scope.row.congestion_level !== undefined ? (scope.row.congestion_level * 100).toFixed(0) + '%' : '-' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="70" fixed="right">
                <template #default="scope">
                  <el-button size="small" type="primary" link @click.stop="handleEditRoad(scope.row)">编辑</el-button>
                  <el-button size="small" type="danger" link @click.stop="handleDeleteRoad(scope.row.id)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="路口管理" name="intersection">
            <div class="sidebar-header">
              <span class="sidebar-count">共 {{ filteredIntersections.length }} 个</span>
              <el-button type="primary" size="small" @click="handleAddIntersection(false)">新增路口</el-button>
            </div>
            <el-table 
              :data="filteredIntersections" 
              border 
              size="small" 
              style="width: 100%; margin-top: 10px;"
              highlight-current-row
              @row-click="handleIntersectionRowClick"
            >
              <el-table-column prop="id" label="ID" width="70" />
              <el-table-column prop="name" label="名称" min-width="70" show-overflow-tooltip />
              <el-table-column prop="type" label="类型" width="70">
                <template #default="scope">
                  {{ getIntersectionTypeText(scope.row.type) }}
                </template>
              </el-table-column>
              <el-table-column label="操作" width="70" fixed="right">
                <template #default="scope">
                  <el-button size="small" type="primary" link @click.stop="handleEditIntersection(scope.row)">编辑</el-button>
                  <el-button size="small" type="danger" link @click.stop="handleDeleteIntersection(scope.row.id)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </div>
    </div>

    <!-- 路口详情抽屉 -->
    <el-drawer v-model="intersectionDrawerVisible" title="路口详情" size="400px" direction="rtl">
      <template #header>
        <div class="drawer-header">
          <el-icon><Location /></el-icon>
          <span>{{ selectedIntersection?.name }}</span>
        </div>
      </template>
      <div class="intersection-detail" v-if="selectedIntersection">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="路口ID">{{ selectedIntersection.id }}</el-descriptions-item>
          <el-descriptions-item label="类型">{{ getIntersectionTypeText(selectedIntersection.type) }}</el-descriptions-item>
          <el-descriptions-item label="经度">{{ selectedIntersection.longitude }}</el-descriptions-item>
          <el-descriptions-item label="纬度">{{ selectedIntersection.latitude }}</el-descriptions-item>
          <el-descriptions-item label="关联道路">{{ getRoadsByIntersection(selectedIntersection.id).length }} 条</el-descriptions-item>
        </el-descriptions>
        
        <div class="detail-section">
          <h4>关联道路</h4>
          <div 
            v-for="road in getRoadsByIntersection(selectedIntersection.id)" 
            :key="road.id"
            class="road-item"
            @click="handleRoadRowClick(road)"
          >
            <span class="road-name">{{ road.name || road.id }}</span>
            <span class="road-connection">
              {{ getIntersectionName(road.start_intersection_id) }} ↔ {{ getIntersectionName(road.end_intersection_id) }}
            </span>
          </div>
          <span v-if="getRoadsByIntersection(selectedIntersection.id).length === 0" class="empty-text">
            暂无关联道路
          </span>
        </div>
      </div>
    </el-drawer>

    <!-- 道路编辑对话框 -->
    <el-dialog v-model="roadDialogVisible" title="编辑道路" width="500px">
      <el-form :model="roadForm" label-width="80px">
        <el-form-item label="道路ID">
          <el-input v-model="roadForm.id" :disabled="isEditRoad" />
        </el-form-item>
        <el-form-item label="名称">
          <el-input v-model="roadForm.name" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="roadForm.type">
            <el-option label="主干道" value="main_road" />
            <el-option label="次干道" value="secondary" />
            <el-option label="支路" value="branch" />
          </el-select>
        </el-form-item>
        <el-form-item label="起点路口">
          <el-select v-model="roadForm.start_intersection_id" placeholder="选择起点">
            <el-option v-for="i in intersections" :key="i.id" :label="i.name" :value="i.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="终点路口">
          <el-select v-model="roadForm.end_intersection_id" placeholder="选择终点">
            <el-option v-for="i in intersections" :key="i.id" :label="i.name" :value="i.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="长度(米)">
          <el-input-number v-model="roadForm.length" :min="0" disabled />
        </el-form-item>
        <el-form-item label="宽度(米)">
          <el-input-number v-model="roadForm.road_width" :min="0" :step="0.5" />
        </el-form-item>
        <el-form-item label="车道数">
          <el-input-number v-model="roadForm.lane_count" :min="1" :max="10" />
        </el-form-item>
        <el-form-item label="限速">
          <el-input-number v-model="roadForm.speed_limit" :min="0" :max="200" />
        </el-form-item>
        <el-form-item label="路面类型">
          <el-select v-model="roadForm.surface_type">
            <el-option label="沥青" value="asphalt" />
            <el-option label="水泥" value="concrete" />
            <el-option label="砾石" value="gravel" />
            <el-option label="其他" value="other" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="roadForm.status">
            <el-option label="正常" value="normal" />
            <el-option label="施工" value="construction" />
            <el-option label="封闭" value="closed" />
            <el-option label="维护" value="maintenance" />
          </el-select>
        </el-form-item>
        <el-form-item label="道路形状">
          <div class="coordinates-input">
            <el-input
              v-model="coordinatesInput"
              type="textarea"
              :rows="3"
              placeholder="输入坐标点，如: 114.26,30.45 | 114.27,30.46"
            />
            <div class="coordinates-tip">
              <span>提示：留空将自动使用贝塞尔曲线模拟</span>
            </div>
            <div class="coordinates-actions">
              <el-button 
                type="info" 
                size="small" 
                @click="handleClearCoordinates"
                :disabled="!coordinatesInput"
              >
                清空
              </el-button>
              <el-button 
                type="primary" 
                size="small" 
                @click="handleAddRoadMode"
                :disabled="!roadForm.start_intersection_id || !roadForm.end_intersection_id"
              >
                <el-icon><Edit /></el-icon> 地图选点
              </el-button>
              <el-button 
                type="success" 
                size="small" 
                @click="handleAutoFitCoordinates"
                :disabled="!roadForm.start_intersection_id || !roadForm.end_intersection_id"
              >
                <el-icon><MagicStick /></el-icon> 自动拟合
              </el-button>
            </div>
            <div v-if="isAddingRoadPoints" class="adding-tip">
              <el-alert type="warning" :closable="false" show-icon>
                当前模式：点击地图添加中间点
                <el-button type="danger" size="small" @click="handleCancelAddPoints" style="margin-left: 10px">
                  取消选点
                </el-button>
              </el-alert>
            </div>
            <div v-if="previewPoints.length > 0" class="preview-tip">
              已添加 {{ previewPoints.length }} 个点
            </div>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="roadDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleRoadSubmit">确定</el-button>
      </template>
    </el-dialog>

    <!-- ==================== 全屏道路选点模式 ==================== -->
    <div v-if="isSelectingRoadPoints" class="road-point-selector-overlay">
      <div class="selector-header">
        <div class="selector-title">
          <el-icon><Edit /></el-icon>
          <span>道路形状选点 - {{ roadForm.name || '新道路' }}</span>
        </div>
        <div class="selector-info">
          <el-tag type="info">
            起点: {{ getIntersectionName(roadForm.start_intersection_id) }}
          </el-tag>
          <span class="arrow">→</span>
          <el-tag type="info">
            终点: {{ getIntersectionName(roadForm.end_intersection_id) }}
          </el-tag>
        </div>
        <div class="selector-actions">
          <el-button @click="handleUndoLastPoint" :disabled="previewPoints.length === 0">
            <el-icon><Back /></el-icon> 撤销
          </el-button>
          <el-button type="success" @click="handleFinishAddPoints" :disabled="previewPoints.length === 0">
            <el-icon><Check /></el-icon> 完成选点 ({{ previewPoints.length }}个)
          </el-button>
          <el-button type="danger" @click="handleCancelAddPoints">
            <el-icon><Close /></el-icon> 取消
          </el-button>
        </div>
      </div>

      <div class="selector-content">
        <MapView
          ref="selectorMapRef"
          :intersections="intersections"
          :roads="selectorRoads"
          :cameras="[]"
          :showRoads="true"
          :showIntersections="true"
          :showCameras="false"
          :clickable="true"
          :selectedRoadPoints="previewPoints"
          @intersectionClick="handleSelectorIntersectionClick"
          @roadClick="() => {}"
          @mapClick="handleSelectorMapClick"
        >
        </MapView>
      </div>

      <div class="selector-footer">
        <div class="point-list">
          <span class="point-label">已选点:</span>
          <div class="point-chips">
            <el-tag
              v-for="(point, index) in previewPoints"
              :key="index"
              type="primary"
              closable
              @close="handleRemovePoint(index)"
              class="point-chip"
            >
              {{ index + 1 }}. {{ point.longitude.toFixed(6) }}, {{ point.latitude.toFixed(6) }}
            </el-tag>
            <span v-if="previewPoints.length === 0" class="no-points">点击地图添加中间点</span>
          </div>
        </div>
        <div class="help-text">
          <el-icon><InfoFilled /></el-icon>
          提示：点击地图添加道路中间点，完成后点击"完成选点"
        </div>
      </div>
    </div>

    <!-- 路口编辑对话框 -->
    <el-dialog v-model="intersectionDialogVisible" :title="isEditIntersection ? '编辑路口' : '新增路口'" width="500px">
      <el-form :model="intersectionForm" label-width="80px">
        <el-form-item label="路口ID">
          <el-input v-model="intersectionForm.id" :disabled="isEditIntersection" />
        </el-form-item>
        <el-form-item label="名称">
          <el-input v-model="intersectionForm.name" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="intersectionForm.type">
            <el-option label="十字路口" value="crossroad" />
            <el-option label="T形路口" value="threeway" />
          </el-select>
        </el-form-item>
        <el-form-item label="经度">
          <el-input-number v-model="intersectionForm.longitude" :step="0.0001" />
        </el-form-item>
        <el-form-item label="纬度">
          <el-input-number v-model="intersectionForm.latitude" :step="0.0001" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="intersectionDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitIntersectionForm">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Operation, Location, CircleCheck, Warning, Search, Plus, Close, FullScreen, Edit, Finished, Tools, MapLocation, Box } from '@element-plus/icons-vue'
import api from '@/utils/api'
import { getAllRecentTrafficFlow } from '@/api/traffic'
import MapView from '@/components/MapView.vue'
import Map3D from '@/components/Map3D.vue'

// ============== 地图组件引用 ==============
const mapViewRef = ref(null)
const map3DRef = ref(null)
const selectorMapRef = ref(null)

// ============== 视图模式 ==============
const viewMode = ref('2d')

// ============== 数据 ==============
const roads = ref([])
const intersections = ref([])
const activeTab = ref('road')
const searchKeyword = ref('')

// ============== 拥堵数据 ==============
// 路口拥堵映射 { intersection_id: { congestion_level, avg_speed, timestamp } }
const intersectionCongestionMap = ref({})

// 定时刷新拥堵数据
let congestionRefreshTimer = null

// ============== 处理后的数据（用于3D视图）==============
// 为路口和道路添加拥堵信息
const processedIntersections = computed(() => {
  return intersections.value.map(intersection => {
    const congestionData = intersectionCongestionMap.value[intersection.id] || {}
    return {
      ...intersection,
      congestion_level: congestionData.congestion_level || 0,
      avg_speed: congestionData.avg_speed || 45,
      total_count: congestionData.total_count || 0
    }
  })
})

const processedRoads = computed(() => {
  return roads.value.map(road => ({
    ...road,
    // 道路拥堵等级已在 calculateRoadCongestion 中计算
    congestion_level: road.congestion_level || 0
  }))
})

// ============== UI状态 ==============
const currentMode = ref(null)
const roadDialogVisible = ref(false)
const isEditRoad = ref(false)
const intersectionDialogVisible = ref(false)
const isEditIntersection = ref(false)
const intersectionDrawerVisible = ref(false)
const selectedIntersection = ref(null)

// ============== 表单数据 ==============
const intersectionForm = ref({
  id: '',
  name: '',
  type: 'crossroad',
  latitude: 0,
  longitude: 0
})

const roadForm = ref({
  id: '',
  name: '',
  type: 'main_road',
  start_intersection_id: '',
  end_intersection_id: '',
  length: null,
  speed_limit: 60
})

const coordinatesInput = ref('')
const isAddingRoadPoints = ref(false)
const previewPoints = ref([])
const isSelectingRoadPoints = ref(false)
const selectorRoads = ref([])

// ============== 工具函数 ==============
const getStatusType = (status) => {
  const map = { normal: 'success', construction: 'warning', closed: 'danger', maintenance: 'warning' }
  return map[status] || 'info'
}

const getStatusText = (status) => {
  const map = { normal: '正常', construction: '施工', closed: '封闭', maintenance: '维护' }
  return map[status] || status
}

// 统计计算属性
const normalRoadCount = computed(() => {
  return roads.value.filter(r => r.status === 'normal').length
})

const warningRoadCount = computed(() => {
  return roads.value.filter(r => r.status === 'construction' || r.status === 'maintenance').length
})

// 拥堵道路数量（拥堵等级 >= 0.5）
const congestedRoadCount = computed(() => {
  return roads.value.filter(r => r.congestion_level !== undefined && r.congestion_level >= 0.5).length
})

// 严重拥堵道路数量（拥堵等级 >= 0.7）
const severeCongestedRoadCount = computed(() => {
  return roads.value.filter(r => r.congestion_level !== undefined && r.congestion_level >= 0.7).length
})

const getIntersectionTypeText = (type) => {
  const map = { crossroad: '十字路口', threeway: 'T形路口' }
  return map[type] || type
}

const getIntersectionName = (id) => {
  const intersection = intersections.value.find(i => i.id === id)
  return intersection?.name || id
}

const getRoadsByIntersection = (intersectionId) => {
  return roads.value.filter(r => 
    r.start_intersection_id === intersectionId || r.end_intersection_id === intersectionId
  )
}

// 搜索过滤
const filteredRoads = computed(() => {
  if (!searchKeyword.value) return roads.value
  const kw = searchKeyword.value.toLowerCase()
  return roads.value.filter(r => 
    r.name?.toLowerCase().includes(kw) || 
    r.id?.toLowerCase().includes(kw)
  )
})

const filteredIntersections = computed(() => {
  if (!searchKeyword.value) return intersections.value
  const kw = searchKeyword.value.toLowerCase()
  return intersections.value.filter(i => 
    i.name?.toLowerCase().includes(kw) || 
    i.id?.toLowerCase().includes(kw)
  )
})

// ============== 搜索定位 ==============
const handleSearch = () => {
  const keyword = searchKeyword.value.trim()
  
  if (!keyword) {
    mapViewRef.value?.fitAllMarkers()
    return
  }
  
  // 搜索路口
  const intersection = intersections.value.find(i => 
    i.name?.toLowerCase().includes(keyword)
  )
  
  if (intersection) {
    mapViewRef.value?.setCenter(Number(intersection.longitude), Number(intersection.latitude), 18)
    return
  }
  
  // 搜索道路
  const road = roads.value.find(r => 
    r.name?.toLowerCase().includes(keyword)
  )
  
  if (road) {
    const start = intersections.value.find(i => i.id === road.start_intersection_id)
    const end = intersections.value.find(i => i.id === road.end_intersection_id)
    if (start && end) {
      const lng = (Number(start.longitude) + Number(end.longitude)) / 2
      const lat = (Number(start.latitude) + Number(end.latitude)) / 2
      mapViewRef.value?.setCenter(lng, lat, 17)
    }
  }
}

// 全览
const fitAllMarkers = () => {
  mapViewRef.value?.fitAllMarkers()
}

// ============== 行点击事件 ==============
const handleRoadRowClick = (row) => {
  const start = intersections.value.find(i => i.id === row.start_intersection_id)
  const end = intersections.value.find(i => i.id === row.end_intersection_id)
  if (start && end) {
    const lng = (Number(start.longitude) + Number(end.longitude)) / 2
    const lat = (Number(start.latitude) + Number(end.latitude)) / 2
    mapViewRef.value?.setCenter(lng, lat, 17)
  }
}

const handleIntersectionRowClick = (row) => {
  selectedIntersection.value = row
  intersectionDrawerVisible.value = true
  mapViewRef.value?.setCenter(Number(row.longitude), Number(row.latitude), 18)
}

// ============== 获取数据 ==============
const fetchData = async () => {
  try {
    const [roadsRes, intersectionsRes] = await Promise.all([
      api.get('/roads/'),
      api.get('/intersections/')
    ])
    roads.value = Array.isArray(roadsRes) ? roadsRes : []
    intersections.value = intersectionsRes?.intersections || []
    
    // 调试日志：检查是否有 coordinates 字段
    if (roads.value.length > 0) {
      console.log('[RoadManage] fetchData roads sample:', roads.value[0])
      console.log('[RoadManage] Has coordinates:', 'coordinates' in roads.value[0], roads.value[0].coordinates)
    }
  } catch (error) {
    console.error('获取数据失败', error)
    ElMessage.error('获取数据失败')
  }
}

// ============== 路口拥堵数据处理 ==============

/**
 * 获取路口拥堵等级颜色
 * @param {number} level - 拥堵等级 0-1
 * @returns {string} 颜色值
 */
const getCongestionColor = (level) => {
  if (level === undefined || level === null) return '#00ff00'
  if (level >= 0.8) return '#8B0000'  // 严重拥堵
  if (level >= 0.6) return '#ff0000'  // 拥堵
  if (level >= 0.4) return '#ffaa00'  // 缓行
  return '#00ff00'  // 畅通
}

/**
 * 获取拥堵状态文本
 * @param {number} level - 拥堵等级 0-1
 * @returns {string} 状态文本
 */
const getCongestionText = (level) => {
  if (level === undefined || level === null) return '畅通'
  if (level >= 0.8) return '严重拥堵'
  if (level >= 0.6) return '拥堵'
  if (level >= 0.4) return '缓行'
  return '畅通'
}

/**
 * 获取拥堵状态标签类型
 * @param {number} level - 拥堵等级 0-1
 * @returns {string} Element Plus 标签类型
 */
const getCongestionTagType = (level) => {
  if (level === undefined || level === null) return 'success'
  if (level >= 0.8) return 'danger'
  if (level >= 0.6) return 'danger'
  if (level >= 0.4) return 'warning'
  return 'success'
}

/**
 * 加载路口拥堵数据并计算道路拥堵
 * 基于后端 road_congestion_calculator.py 的逻辑：
 * - A→B 方向：取决于终点路口B的拥堵程度（下游路口）
 * - B→A 方向：取决于起点路口A的拥堵程度（下游路口）
 * - 综合拥堵等级：取两个方向的最大值
 */
const loadIntersectionCongestion = async () => {
  try {
    // 获取所有路口最近1小时的车流数据
    const flowData = await getAllRecentTrafficFlow(1)
    
    if (!Array.isArray(flowData) || flowData.length === 0) {
      console.log('[RoadManage] 暂无车流数据')
      return
    }
    
    // 构建路口ID到最新拥堵数据的映射
    const congestionMap = {}
    flowData.forEach(item => {
      const intersectionId = item.intersection_id
      const timestamp = new Date(item.timestamp)
      
      // 只保留最新的数据
      if (!congestionMap[intersectionId] || timestamp > new Date(congestionMap[intersectionId].timestamp)) {
        congestionMap[intersectionId] = {
          congestion_level: item.detection_data?.congestion_level ?? 0,
          avg_speed: item.detection_data?.avg_speed ?? 45,
          total_count: item.detection_data?.total_count ?? 0,
          timestamp: item.timestamp
        }
      }
    })
    
    intersectionCongestionMap.value = congestionMap
    console.log('[RoadManage] 加载路口拥堵数据:', Object.keys(congestionMap).length, '个路口')
    
    // 根据路口拥堵数据计算道路拥堵
    calculateRoadCongestion()
  } catch (error) {
    console.error('获取路口拥堵数据失败:', error)
  }
}

/**
 * 根据路口拥堵数据计算道路拥堵等级
 * 核心逻辑（与后端 road_congestion_calculator.py 一致）：
 * - A→B 方向：使用终点路口B的数据（下游路口）
 * - B→A 方向：使用起点路口A的数据（下游路口）
 * - 综合拥堵等级：取两个方向的最大值
 */
const calculateRoadCongestion = () => {
  const congestionMap = intersectionCongestionMap.value
  
  roads.value = roads.value.map(road => {
    const startCong = congestionMap[road.start_intersection_id] || {}
    const endCong = congestionMap[road.end_intersection_id] || {}
    
    // A→B 方向：终点路口拥堵程度（下游路口）
    const congestionAB = endCong.congestion_level ?? 0
    // B→A 方向：起点路口拥堵程度（下游路口）
    const congestionBA = startCong.congestion_level ?? 0
    
    // 综合拥堵等级：取两个方向的最大值
    const overallCongestion = Math.max(congestionAB, congestionBA)
    
    return {
      ...road,
      congestion_level: overallCongestion,
      congestion_AB: congestionAB,      // A→B 方向拥堵
      congestion_BA: congestionBA,      // B→A 方向拥堵
      speed_AB: endCong.avg_speed ?? 45,
      speed_BA: startCong.avg_speed ?? 45
    }
  })
  
  console.log('[RoadManage] 道路拥堵计算完成:', roads.value.filter(r => r.congestion_level > 0).length, '条道路有拥堵数据')
}

/**
 * 启动定时刷新拥堵数据（每30秒刷新一次）
 */
const startCongestionRefresh = () => {
  if (congestionRefreshTimer) return
  
  // 立即加载一次
  loadIntersectionCongestion()
  
  // 每30秒刷新
  congestionRefreshTimer = setInterval(() => {
    loadIntersectionCongestion()
  }, 30000)
}

/**
 * 停止定时刷新
 */
const stopCongestionRefresh = () => {
  if (congestionRefreshTimer) {
    clearInterval(congestionRefreshTimer)
    congestionRefreshTimer = null
  }
}

// ============== 地图事件处理 ==============
const handleMapIntersectionClick = (item) => {
  selectedIntersection.value = item
  intersectionDrawerVisible.value = true
}

const handleMapRoadClick = (item) => {
  handleEditRoad(item)
}

const handleMapClick = async ({ lng, lat }) => {
  if (currentMode.value === 'add_intersection') {
    const id = 'I' + new Date().getTime()
    try {
      await api.post('/intersections/', {
        id,
        name: '新路口',
        type: 'crossroad',
        latitude: lat,
        longitude: lng,
        status: 'active'
      })
      ElMessage.success('路口添加成功')
      currentMode.value = null
      fetchData()
    } catch (error) {
      console.error(error)
      ElMessage.error('添加路口失败')
    }
  }
}

// ============== 路口CRUD ==============
const handleAddIntersection = (useMapMode = false) => {
  if (useMapMode) {
    currentMode.value = 'add_intersection'
    ElMessage.info('请在地图上点击位置添加路口')
    return
  }

  const lng = 114.26 + Math.random() * 0.02
  const lat = 30.45 + Math.random() * 0.02

  intersectionForm.value = {
    id: 'I' + new Date().getTime(),
    name: '',
    type: 'crossroad',
    latitude: lat,
    longitude: lng
  }
  isEditIntersection.value = false
  intersectionDialogVisible.value = true
  currentMode.value = null
}

const handleEditIntersection = (row) => {
  intersectionForm.value = { ...row }
  isEditIntersection.value = true
  intersectionDialogVisible.value = true
  currentMode.value = null
}

const handleDeleteIntersection = async (id) => {
  try {
    await ElMessageBox.confirm('确定要删除该路口吗?', '提示', { type: 'warning' })
    await api.delete(`/intersections/${id}`)
    ElMessage.success('删除成功')
    fetchData()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error('删除失败')
  }
}

const submitIntersectionForm = async () => {
  if (!intersectionForm.value.name) {
    ElMessage.warning('请输入名称')
    return
  }
  try {
    if (isEditIntersection.value) {
      await api.put(`/intersections/${intersectionForm.value.id}`, intersectionForm.value)
      ElMessage.success('更新成功')
    } else {
      await api.post('/intersections/', intersectionForm.value)
      ElMessage.success('添加成功')
    }
    intersectionDialogVisible.value = false
    fetchData()
  } catch (error) {
    console.error(error)
    ElMessage.error('操作失败')
  }
}

// ============== 道路形状拟合 ==============
const handleAddRoadMode = () => {
  if (!roadForm.value.start_intersection_id || !roadForm.value.end_intersection_id) {
    ElMessage.warning('请先选择起点和终点路口')
    return
  }

  // 保存当前道路信息用于选点时显示
  const currentRoadInfo = {
    ...roadForm.value,
    coordinates: parseCoordinatesInput(coordinatesInput.value)
  }

  // 初始化选点状态
  previewPoints.value = []
  if (currentRoadInfo.coordinates && currentRoadInfo.coordinates.length > 0) {
    // 如果有现有坐标，加载它们
    previewPoints.value = [...currentRoadInfo.coordinates]
  }

  // 构建用于显示的道路数组（只有起点到终点的一条线）
  selectorRoads.value = [{
    ...currentRoadInfo,
    id: '__temp_road__',
    start_intersection_id: roadForm.value.start_intersection_id,
    end_intersection_id: roadForm.value.end_intersection_id
  }]

  // 关闭对话框，进入全屏选点模式
  roadDialogVisible.value = false
  isSelectingRoadPoints.value = true
  currentMode.value = 'select_road_points'

  // 等待 DOM 更新后刷新地图
  nextTick(() => {
    selectorMapRef.value?.refreshMap()
  })

  ElMessage.info('请在地图上点击添加道路中间点')
}

const handleSelectorIntersectionClick = (item) => {
  // 在选点模式下，点击路口可以查看信息
  selectedIntersection.value = item
  ElMessage.info(`路口: ${item.name}`)
}

const handleSelectorMapClick = async ({ lng, lat }) => {
  console.log('[RoadManage] handleSelectorMapClick called:', lng, lat, 'isSelectingRoadPoints:', isSelectingRoadPoints.value)
  if (!isSelectingRoadPoints.value) return

  // 添加点
  previewPoints.value.push({ longitude: lng, latitude: lat })

  ElMessage.success(`已添加第 ${previewPoints.value.length} 个点`)
}

const handleUndoLastPoint = () => {
  if (previewPoints.value.length > 0) {
    previewPoints.value.pop()
    ElMessage.info('已撤销上一个点')
  }
}

const handleRemovePoint = (index) => {
  previewPoints.value.splice(index, 1)
}

const handleFinishAddPoints = () => {
  console.log('[RoadManage] handleFinishAddPoints called, previewPoints:', previewPoints.value)
  
  // 将选中的点转换回坐标字符串格式
  coordinatesInput.value = previewPoints.value
    .map(p => `${p.longitude.toFixed(6)},${p.latitude.toFixed(6)}`)
    .join(' | ')
  
  console.log('[RoadManage] coordinatesInput set to:', coordinatesInput.value)

  // 退出选点模式
  isSelectingRoadPoints.value = false
  currentMode.value = null
  selectorRoads.value = []

  // 重新打开道路编辑对话框
  roadDialogVisible.value = true

  ElMessage.success(`已添加 ${previewPoints.value.length} 个中间点`)
}

const handleCancelAddPoints = () => {
  isAddingRoadPoints.value = false
  isSelectingRoadPoints.value = false
  previewPoints.value = []
  selectorRoads.value = []
  currentMode.value = null
  // 不关闭对话框，让用户可以继续编辑
  roadDialogVisible.value = true
  ElMessage.info('已取消选点')
}

const handleClearCoordinates = () => {
  coordinatesInput.value = ''
  previewPoints.value = []
  isAddingRoadPoints.value = false
  ElMessage.info('已清空所有坐标点')
}

const handleAutoFitCoordinates = () => {
  if (!roadForm.value.start_intersection_id || !roadForm.value.end_intersection_id) {
    ElMessage.warning('请先选择起点和终点路口')
    return
  }
  
  const start = intersections.value.find(i => i.id === roadForm.value.start_intersection_id)
  const end = intersections.value.find(i => i.id === roadForm.value.end_intersection_id)
  
  if (!start || !end) {
    ElMessage.error('未找到起点或终点路口')
    return
  }
  
  const startLng = Number(start.longitude)
  const startLat = Number(start.latitude)
  const endLng = Number(end.longitude)
  const endLat = Number(end.latitude)
  
  if (!startLng || !startLat || !endLng || !endLat) {
    ElMessage.error('路口坐标数据不完整')
    return
  }
  
  // 贝塞尔曲线控制点计算
  const midLng = (startLng + endLng) / 2
  const midLat = (startLat + endLat) / 2
  const dx = endLng - startLng
  const dy = endLat - startLat
  const len = Math.sqrt(dx * dx + dy * dy) || 1
  const offset = Math.min(len * 0.1, 0.0008)
  const ctrlLng = midLng - (dy / len) * offset
  const ctrlLat = midLat + (dx / len) * offset
  
  // 格式：lng,lat | lng,lat
  coordinatesInput.value = `${startLng.toFixed(6)},${startLat.toFixed(6)} | ${ctrlLng.toFixed(6)},${ctrlLat.toFixed(6)} | ${endLng.toFixed(6)},${endLat.toFixed(6)}`
  ElMessage.success('已生成贝塞尔曲线形状')
}

// 解析 coordinates 输入（兼容旧格式和新格式）
const parseCoordinatesInput = (input) => {
  if (!input || !input.trim()) {
    console.log('[RoadManage] parseCoordinatesInput: empty input')
    return null
  }
  
  try {
    // 尝试 JSON 格式
    const parsed = JSON.parse(input)
    if (Array.isArray(parsed)) {
      console.log('[RoadManage] parseCoordinatesInput: parsed JSON format:', parsed)
      return parsed
    }
  } catch (e) {
    console.log('[RoadManage] parseCoordinatesInput: not JSON, trying pipe format')
    // 尝试简单格式：lng,lat | lng,lat
    const parts = input.split('|').map(p => p.trim()).filter(p => p)
    console.log('[RoadManage] parseCoordinatesInput: parts:', parts)
    if (parts.length > 0) {
      const result = parts.map(p => {
        const [lng, lat] = p.split(',').map(s => parseFloat(s.trim()))
        console.log('[RoadManage] parseCoordinatesInput: point:', lng, lat)
        if (isNaN(lng) || isNaN(lat)) return null
        return { longitude: lng, latitude: lat }
      }).filter(p => p !== null)
      console.log('[RoadManage] parseCoordinatesInput: returning:', result)
      return result
    }
  }
  console.log('[RoadManage] parseCoordinatesInput: returning null')
  return null
}

// ============== 道路CRUD ==============
const handleAddRoad = () => {
  roadForm.value = {
    id: 'R' + new Date().getTime(),
    name: '',
    type: 'main_road',
    start_intersection_id: '',
    end_intersection_id: '',
    length: null,
    road_width: 10,
    lane_count: 4,
    speed_limit: 60,
    surface_type: 'asphalt',
    status: 'normal'
  }
  isEditRoad.value = false
  roadDialogVisible.value = true
  currentMode.value = null
  coordinatesInput.value = ''
}

const handleEditRoad = (row) => {
  roadForm.value = {
    ...row,
    length: row.length && row.length > 0 ? Number(row.length) : null,
    road_width: row.road_width && row.road_width > 0 ? Number(row.road_width) : null,
    lane_count: row.lane_count && row.lane_count >= 1 ? Number(row.lane_count) : null,
    speed_limit: row.speed_limit && row.speed_limit > 0 ? Number(row.speed_limit) : null
  }
  isEditRoad.value = true
  roadDialogVisible.value = true
  currentMode.value = null
  
  // 加载 coordinates 字段
  if (row.coordinates && Array.isArray(row.coordinates) && row.coordinates.length > 0) {
    // 确保坐标值是普通数字
    const convertedCoords = row.coordinates.map(p => ({
      longitude: parseFloat(p.longitude),
      latitude: parseFloat(p.latitude)
    }))
    coordinatesInput.value = convertedCoords
      .map(p => `${p.longitude.toFixed(6)},${p.latitude.toFixed(6)}`)
      .join(' | ')
    previewPoints.value = convertedCoords
  } else {
    coordinatesInput.value = ''
    previewPoints.value = []
  }
  isAddingRoadPoints.value = false
}

const handleDeleteRoad = async (id) => {
  try {
    await ElMessageBox.confirm('确认删除该道路吗?', '提示', { type: 'warning' })
    await api.delete(`/roads/${id}`)
    ElMessage.success('删除成功')
    fetchData()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error('删除失败')
  }
}

const handleRoadSubmit = async () => {
  if (!roadForm.value.length || roadForm.value.length <= 0) {
    roadForm.value.length = null
  }

  // 解析 coordinates 输入
  const coords = parseCoordinatesInput(coordinatesInput.value)
  console.log('[RoadManage] Submitting road:', roadForm.value)
  console.log('[RoadManage] Parsed coordinates:', coords)
  
  if (coords && coords.length >= 1) {
    // 将坐标转换为普通数字，避免 Decimal 序列化问题
    roadForm.value.coordinates = coords.map(p => ({
      latitude: parseFloat(p.latitude),
      longitude: parseFloat(p.longitude)
    }))
    console.log('[RoadManage] Coordinates will be saved:', roadForm.value.coordinates)
  } else {
    // 如果留空，则不设置 coordinates（让后端/前端自动处理）
    roadForm.value.coordinates = null
    console.log('[RoadManage] No coordinates to save')
  }

  // 准备提交数据（使用已转换的 coordinates）
  const submitData = { ...roadForm.value }
  console.log('[RoadManage] Full submit data:', JSON.stringify(submitData, null, 2))

  try {
    if (isEditRoad.value) {
      console.log('[RoadManage] PUT /roads/', submitData)
      await api.put(`/roads/${roadForm.value.id}`, submitData)
    } else {
      console.log('[RoadManage] POST /roads/', submitData)
      await api.post('/roads/', submitData)
    }
    ElMessage.success('保存成功')
    roadDialogVisible.value = false
    isAddingRoadPoints.value = false
    previewPoints.value = []
    coordinatesInput.value = ''
    fetchData()
  } catch (error) {
    console.error('[RoadManage] Submit error:', error)
    ElMessage.error('操作失败')
  }
}

const handleCancel = () => {
  currentMode.value = null
}

// ============== 生命周期 ==============
onMounted(() => {
  fetchData()
  startCongestionRefresh()
})

onUnmounted(() => {
  stopCongestionRefresh()
})
</script>

<style scoped>
.road-manage-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 100vh;  /* 确保最小高度为视口高度 */
  padding: 10px;
  background: #f0f2f5;
  box-sizing: border-box;
}

/* ============== 统计卡片 ============== */
.statistics-cards {
  margin-bottom: 10px;
}

.stat-card {
  display: flex;
  align-items: center;
  padding: 16px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  transition: all 0.3s ease;
}

.stat-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.stat-icon {
  width: 50px;
  height: 50px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 16px;
  color: #fff;
}

.stat-intersection .stat-icon {
  background: linear-gradient(135deg, #409EFF 0%, #66B1FF 100%);
}

.stat-road .stat-icon {
  background: linear-gradient(135deg, #67C23A 0%, #85CE61 100%);
}

.stat-normal .stat-icon {
  background: linear-gradient(135deg, #67C23A 0%, #85CE61 100%);
}

.stat-warning .stat-icon {
  background: linear-gradient(135deg, #E6A23C 0%, #EBB563 100%);
}

.stat-congested .stat-icon {
  background: linear-gradient(135deg, #F56C6C 0%, #F78989 100%);
}

.stat-content {
  flex: 1;
}

.stat-value {
  font-size: 24px;
  font-weight: bold;
  color: #303133;
}

.stat-label {
  font-size: 13px;
  color: #909399;
  margin-top: 4px;
}

/* ============== 工具栏 ============== */
.map-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background: #fff;
  border-radius: 8px;
  margin-bottom: 10px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.toolbar-left {
  display: flex;
  align-items: center;
}

.toolbar-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: bold;
  color: #303133;
}

.toolbar-center {
  flex: 1;
  max-width: 300px;
  margin: 0 20px;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* ============== 内容区 ============== */
.content-wrapper {
  flex: 1;
  display: flex;
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  height: 100%;  /* 确保有明确高度 */
  box-sizing: border-box;
}

/* ============== 图例 ============== */
.map-legend {
  position: absolute;
  top: 10px;
  left: 10px;
  background: rgba(255, 255, 255, 0.95);
  padding: 12px;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  z-index: 100;
  font-size: 12px;
}

.legend-title {
  font-weight: bold;
  color: #303133;
  margin-bottom: 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid #e4e7ed;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #606266;
  margin: 4px 0;
}

.legend-line {
  width: 20px;
  height: 4px;
  border-radius: 2px;
}

.legend-circle {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 1px solid rgba(0, 0, 0, 0.1);
}

.legend-divider {
  height: 1px;
  background: #e4e7ed;
  margin: 8px 0;
}

/* ============== 侧边栏 ============== */
.sidebar {
  width: 380px;
  flex-shrink: 0;
  height: 100%;
  max-height: 900px;
  padding: 15px;
  border-left: 1px solid #e4e7ed;
  overflow-y: auto;
  background: #fff;
  box-sizing: border-box;
}

.sidebar-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.sidebar-count {
  color: #909399;
  font-size: 13px;
}

/* ============== 道路形状输入 ============== */
.coordinates-input {
  width: 100%;
}

.coordinates-input :deep(.el-textarea__inner) {
  font-family: 'Courier New', monospace;
  font-size: 12px;
}

.coordinates-tip {
  font-size: 11px;
  color: #909399;
  margin-top: 4px;
  line-height: 1.4;
}

.coordinates-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}

.adding-tip {
  margin-top: 8px;
}

.preview-tip {
  font-size: 11px;
  color: #67c23a;
  margin-top: 4px;
}

/* ==================== 全屏道路选点模式 ==================== */
.road-point-selector-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 2000;
  display: flex;
  flex-direction: column;
  background: #f0f2f5;
}

.selector-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 20px;
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.selector-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: bold;
  color: #303133;
}

.selector-info {
  display: flex;
  align-items: center;
  gap: 10px;
}

.selector-info .arrow {
  color: #909399;
  font-weight: bold;
}

.selector-actions {
  display: flex;
  gap: 10px;
}

.selector-content {
  flex: 1;
  position: relative;
  overflow: hidden;
}

.selector-content .map-container {
  width: 100%;
  height: 100%;
}

.selector-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 20px;
  background: #fff;
  border-top: 1px solid #e4e7ed;
}

.point-list {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  flex: 1;
}

.point-label {
  font-size: 13px;
  color: #606266;
  font-weight: 500;
  flex-shrink: 0;
}

.point-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  max-width: calc(100% - 80px);
}

.point-chip {
  font-size: 11px;
}

.no-points {
  font-size: 13px;
  color: #909399;
  font-style: italic;
}

.help-text {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #909399;
  flex-shrink: 0;
  margin-left: 20px;
}

/* 响应式调整 */
@media (max-width: 1024px) {
  .selector-header {
    flex-wrap: wrap;
    gap: 10px;
  }

  .selector-info {
    order: 3;
    width: 100%;
  }

  .selector-footer {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }

  .help-text {
    margin-left: 0;
    width: 100%;
  }
}

/* ============== 视图模式切换 ============== */
.view-mode-tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 10px;
  background: #fff;
  padding: 8px 12px;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.view-mode-tabs button {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  border: 1px solid #dcdfe6;
  background: #fff;
  color: #606266;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
}

.view-mode-tabs button:hover {
  color: #409eff;
  border-color: #c6e2ff;
  background: #ecf5ff;
}

.view-mode-tabs button.active {
  color: #fff;
  background: #409eff;
  border-color: #409eff;
}
</style>
