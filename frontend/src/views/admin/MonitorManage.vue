<template>
  <div class="monitor-manage-container" v-loading="loading">
    <!-- 地图工具栏 -->
    <div class="map-toolbar">
      <div class="toolbar-left">
        <span class="toolbar-title">
          <el-icon><Location /></el-icon>
          监控点管理
        </span>
      </div>
      <div class="toolbar-center">
        <el-input 
          v-model="searchKeyword" 
          placeholder="搜索路口/摄像头..." 
          clearable
          @input="handleSearch"
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>
      </div>
      <div class="toolbar-right">
        <el-button-group>
          <el-button :type="showLayer.traffic ? 'primary' : ''" @click="toggleLayer('traffic')">
            <el-icon><DataLine /></el-icon> 路况
          </el-button>
          <el-button :type="showLayer.camera ? 'primary' : ''" @click="toggleLayer('camera')">
            <el-icon><VideoCamera /></el-icon> 摄像头
          </el-button>
        </el-button-group>
        <el-button type="primary" @click="handleAddCamera">
          <el-icon><Plus /></el-icon> 添加摄像头
        </el-button>
        <el-button @click="fitAllMarkers" title="全览">
          <el-icon><FullScreen /></el-icon>
        </el-button>
      </div>
    </div>

    <div class="content-wrapper">
      <MapView
        ref="mapViewRef"
        :intersections="intersections"
        :roads="roads"
        :cameras="showLayer.camera ? cameras : []"
        :show-roads="showLayer.traffic"
        :show-intersections="true"
        :show-cameras="showLayer.camera"
        @intersection-click="handleIntersectionClick"
        @camera-click="handleCameraClick"
      >
        <!-- 图例 -->
        <div class="map-legend">
          <div class="legend-title">图例</div>
          <div class="legend-item">
            <span class="legend-color" style="background: #00ff00;"></span> 路口(畅通)
          </div>
          <div class="legend-item">
            <span class="legend-color" style="background: #ffaa00;"></span> 路口(缓行)
          </div>
          <div class="legend-item">
            <span class="legend-color" style="background: #ff0000;"></span> 路口(拥堵)
          </div>
          <div class="legend-item">
            <span class="legend-color" style="background: #8B0000;"></span> 路口(严重)
          </div>
          <div class="legend-divider"></div>
          <div class="legend-item">
            <span class="legend-color" style="background: #00ff00;"></span> 摄像头(在线)
          </div>
          <div class="legend-item">
            <span class="legend-color" style="background: #ff0000;"></span> 摄像头(离线)
          </div>
          <div class="legend-item">
            <span class="legend-color" style="background: #E6A23C;"></span> 摄像头(故障)
          </div>
        </div>
      </MapView>

      <div class="sidebar">
        <el-tabs v-model="activeTab">
          <el-tab-pane label="摄像头列表" name="camera">
            <div class="sidebar-header">
              <span class="sidebar-count">共 {{ filteredCameras.length }} 个</span>
            </div>
            <el-table 
              :data="filteredCameras" 
              border 
              size="small" 
              style="width: 100%; margin-top: 10px;"
              highlight-current-row
              @row-click="handleRowClick"
            >
              <el-table-column prop="id" label="ID" width="70" />
              <el-table-column prop="name" label="名称" min-width="80" show-overflow-tooltip />
              <el-table-column prop="status" label="状态" width="70">
                <template #default="scope">
                  <el-tag :type="getCameraTagType(scope.row.status)" size="small">
                    {{ getCameraStatusText(scope.row.status) }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="70" fixed="right">
                <template #default="scope">
                  <el-button size="small" type="primary" link @click.stop="handleEditCamera(scope.row)">编辑</el-button>
                  <el-button size="small" type="danger" link @click.stop="handleDeleteCamera(scope.row.id)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
          
          <el-tab-pane label="路口列表" name="intersection">
            <div class="sidebar-header">
              <span class="sidebar-count">共 {{ filteredIntersections.length }} 个</span>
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
              <el-table-column prop="name" label="名称" min-width="80" show-overflow-tooltip />
              <el-table-column label="位置" min-width="60">
                <template #default="scope">
                  {{ typeof scope.row.longitude === 'number' ? scope.row.longitude.toFixed(4) : scope.row.longitude }}, {{ typeof scope.row.latitude === 'number' ? scope.row.latitude.toFixed(4) : scope.row.latitude }}
                </template>
              </el-table-column>
              <el-table-column label="摄像头" width="60">
                <template #default="scope">
                  {{ getCameraCountByIntersection(scope.row.id) }}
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
          <el-descriptions-item label="经度">{{ selectedIntersection.longitude }}</el-descriptions-item>
          <el-descriptions-item label="纬度">{{ selectedIntersection.latitude }}</el-descriptions-item>
          <el-descriptions-item label="关联摄像头">
            {{ getCameraCountByIntersection(selectedIntersection.id) }} 个
          </el-descriptions-item>
          <el-descriptions-item label="关联道路">
            {{ getRoadCountByIntersection(selectedIntersection.id) }} 条
          </el-descriptions-item>
        </el-descriptions>
        
        <div class="detail-section">
          <h4>关联摄像头</h4>
          <el-tag 
            v-for="cam in getCamerasByIntersection(selectedIntersection.id)" 
            :key="cam.id"
            :type="cam.status === 'online' ? 'success' : cam.status === 'error' ? 'warning' : 'danger'"
            style="margin: 4px;"
          >
            {{ cam.name }}
          </el-tag>
          <span v-if="getCamerasByIntersection(selectedIntersection.id).length === 0" class="empty-text">
            暂无关联摄像头
          </span>
        </div>
        
        <div class="detail-section">
          <h4>关联道路</h4>
          <div 
            v-for="road in getRoadsByIntersection(selectedIntersection.id)" 
            :key="road.id"
            class="road-item"
          >
            <span class="road-name">{{ road.name }}</span>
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

    <!-- 摄像头编辑对话框 -->
    <el-dialog v-model="cameraDialogVisible" :title="isEditCamera ? '编辑摄像头' : '新增摄像头'" width="500px">
      <el-form :model="cameraForm" label-width="80px">
        <el-form-item label="摄像头ID">
          <el-input v-model="cameraForm.id" :disabled="isEditCamera" />
        </el-form-item>
        <el-form-item label="名称">
          <el-input v-model="cameraForm.name" />
        </el-form-item>
        
        <el-form-item label="路口">
          <el-select v-model="cameraForm.intersection_id" placeholder="选择路口" @change="handleIntersectionChange">
            <el-option label="无" value="" />
            <el-option v-for="i in intersections" :key="i.id" :label="i.name" :value="i.id" />
          </el-select>
        </el-form-item>

        <el-form-item label="道路">
          <el-select 
            v-model="cameraForm.road_id" 
            placeholder="选择道路" 
            @change="handleRoadChange"
          >
            <el-option label="无" value="" />
            <el-option v-for="r in roads" :key="r.id" :label="r.name" :value="r.id" />
          </el-select>
        </el-form-item>

        <el-form-item label="RTSP地址">
          <el-input v-model="cameraForm.rtsp_url" type="textarea" :rows="3"
            placeholder="可选；本机 video-streamer 容器示例: rtsp://10.0.0.17:9000/live/<streamKey>" />
        </el-form-item>
        
        <el-form-item label="状态">
          <el-select v-model="cameraForm.status">
            <el-option label="在线" value="online" />
            <el-option label="离线" value="offline" />
            <el-option label="故障" value="error" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="cameraDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleCameraSubmit">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import MapView from '@/components/MapView.vue'
import api from '@/utils/api'

// ============== 地图引用 ==============
const mapViewRef = ref(null)
const loading = ref(false)

// ============== 数据 ==============
const cameras = ref([])
const intersections = ref([])
const roads = ref([])
const activeTab = ref('camera')

// ============== UI状态 ==============
const searchKeyword = ref('')
const showLayer = ref({
  traffic: true,
  camera: true
})

// 路口详情抽屉
const intersectionDrawerVisible = ref(false)
const selectedIntersection = ref(null)

// 摄像头对话框
const cameraDialogVisible = ref(false)
const isEditCamera = ref(false)
const cameraForm = ref({
  id: '',
  name: '',
  cameraType: 'intersection',
  intersection_id: '',
  road_id: '',
  rtsp_url: '',
  status: 'offline'
})

// ============== 工具函数 ==============

// 拥堵颜色映射
const congestionColors = {
  smooth: '#00ff00',
  slow: '#ffaa00',
  congested: '#ff0000',
  severe: '#8B0000'
}

// 摄像头状态颜色
const cameraStatusColors = {
  online: '#00ff00',
  offline: '#ff0000',
  error: '#E6A23C'
}

// 获取摄像头标签类型
const getCameraTagType = (status) => {
  const map = { online: 'success', offline: 'danger', error: 'warning' }
  return map[status] || 'info'
}

// 获取摄像头状态文本
const getCameraStatusText = (status) => {
  const map = { online: '在线', offline: '离线', error: '故障' }
  return map[status] || status
}

// 根据路口获取摄像头数量
const getCameraCountByIntersection = (intersectionId) => {
  return cameras.value.filter(c => c.intersection_id === intersectionId).length
}

// 根据路口获取道路数量
const getRoadCountByIntersection = (intersectionId) => {
  return roads.value.filter(r => 
    r.start_intersection_id === intersectionId || r.end_intersection_id === intersectionId
  ).length
}

// 根据路口获取摄像头列表
const getCamerasByIntersection = (intersectionId) => {
  return cameras.value.filter(c => c.intersection_id === intersectionId)
}

// 根据路口获取道路列表
const getRoadsByIntersection = (intersectionId) => {
  return roads.value.filter(r => 
    r.start_intersection_id === intersectionId || r.end_intersection_id === intersectionId
  )
}

// 获取路口名称
const getIntersectionName = (id) => {
  const intersection = intersections.value.find(i => i.id === id)
  return intersection?.name || id
}

// 搜索过滤
const filteredCameras = computed(() => {
  if (!searchKeyword.value) return cameras.value
  const kw = searchKeyword.value.toLowerCase()
  return cameras.value.filter(c => 
    c.name?.toLowerCase().includes(kw) || 
    c.id?.toLowerCase().includes(kw)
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
    return
  }
  
  // 搜索摄像头
  const camera = cameras.value.find(c => 
    c.name?.toLowerCase().includes(keyword) || 
    c.id?.toLowerCase().includes(keyword)
  )
  
  if (camera) {
    const intersection = intersections.value.find(i => i.id === camera.intersection_id)
    if (intersection) {
      mapViewRef.value?.setCenter(intersection.longitude, intersection.latitude, 18)
    }
    return
  }
  
  // 搜索路口
  const intersection = intersections.value.find(i => 
    i.name?.toLowerCase().includes(keyword)
  )
  
  if (intersection) {
    mapViewRef.value?.setCenter(intersection.longitude, intersection.latitude, 18)
  }
}

// ============== 图层控制 ==============
const toggleLayer = (layer) => {
  showLayer.value[layer] = !showLayer.value[layer]
}

// 全览
const fitAllMarkers = () => {
  mapViewRef.value?.fitAllMarkers()
}

// ============== 行点击事件 ==============
const handleRowClick = (row) => {
  const intersection = intersections.value.find(i => i.id === row.intersection_id)
  if (intersection) {
    mapViewRef.value?.setCenter(intersection.longitude, intersection.latitude, 18)
  }
}

const handleIntersectionRowClick = (row) => {
  selectedIntersection.value = row
  intersectionDrawerVisible.value = true
  mapViewRef.value?.setCenter(row.longitude, row.latitude, 18)
}

// ============== 地图事件处理 ==============
const handleIntersectionClick = (item) => {
  selectedIntersection.value = item
  intersectionDrawerVisible.value = true
}

const handleCameraClick = (item) => {
  handleEditCamera(item)
}

// ============== 获取数据 ==============
const fetchData = async () => {
  loading.value = true
  try {
    const [camerasRes, intersectionsRes, roadsRes] = await Promise.all([
      api.get('/cameras/'),
      api.get('/intersections/'),
      api.get('/roads/')
    ])
    cameras.value = camerasRes || []
    intersections.value = intersectionsRes?.intersections || []
    roads.value = Array.isArray(roadsRes) ? roadsRes : []
  } catch (error) {
    console.error('获取数据失败', error)
    ElMessage.error('获取数据失败: ' + error.message)
  } finally {
    loading.value = false
  }
}

// ============== 摄像头CRUD ==============
const handleAddCamera = () => {
  cameraForm.value = {
    id: 'C' + new Date().getTime(),
    name: '',
    cameraType: 'intersection',
    intersection_id: '',
    road_id: '',
    rtsp_url: '',
    status: 'offline'
  }
  isEditCamera.value = false
  cameraDialogVisible.value = true
}

const handleEditCamera = (row) => {
  cameraForm.value = {
    ...row,
    intersection_id: row.intersection_id === "-1" ? "" : row.intersection_id
  }
  isEditCamera.value = true
  cameraDialogVisible.value = true
}

const handleDeleteCamera = async (id) => {
  try {
    await ElMessageBox.confirm('确定要删除该摄像头吗?', '提示', { type: 'warning' })
    await api.delete(`/cameras/${id}`)
    ElMessage.success('删除成功')
    fetchData()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error('删除失败')
  }
}

const handleIntersectionChange = (val) => {
  console.log('Intersection changed:', val)
}

const handleRoadChange = (val) => {
  console.log('Road changed:', val)
}

const handleCameraSubmit = async () => {
  if (!cameraForm.value.name) {
    ElMessage.warning('请输入名称')
    return
  }
  
  if (!cameraForm.value.intersection_id && !cameraForm.value.road_id) {
    ElMessage.warning('请至少选择路口或道路之一')
    return
  }

  const payload = {
    ...cameraForm.value,
    intersection_id: cameraForm.value.intersection_id || null,
    road_id: cameraForm.value.road_id || null
  }
  
  delete payload.cameraType

  try {
    if (isEditCamera.value) {
      await api.put(`/cameras/${cameraForm.value.id}`, payload)
      ElMessage.success('更新成功')
    } else {
      await api.post('/cameras/', payload)
      ElMessage.success('添加成功')
    }
    cameraDialogVisible.value = false
    fetchData()
  } catch (error) {
    console.error(error)
    ElMessage.error('操作失败: ' + (error.response?.data?.detail || error.message))
  }
}

// ============== 生命周期 ==============
onMounted(async () => {
  await fetchData()
})
</script>

<style scoped>
.monitor-manage-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 10px;
  background: #f0f2f5;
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
}

.map-container {
  flex: 1;
  height: 100%;
  min-height: 500px;
  position: relative;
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

.legend-color {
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
</style>
