<template>
  <div class="map3d-wrapper" ref="wrapperRef">
    <!-- 高德地图容器 -->
    <div ref="mapContainerRef" class="map-container"></div>
    
    <!-- 控制面板 -->
    <div v-if="showControls" class="control-panel">
      <div class="panel-header">
        <el-icon><DataAnalysis /></el-icon>
        <span>3D 交通态势</span>
      </div>
      
      <!-- 视角切换 -->
      <div class="control-section">
        <div class="section-title">视角切换</div>
        <div class="view-buttons">
          <el-button 
            v-for="view in viewPresets" 
            :key="view.name"
            :type="currentView === view.name ? 'primary' : 'default'"
            size="small"
            @click="setView(view)"
          >
            {{ view.label }}
          </el-button>
        </div>
      </div>
      
      <!-- 统计 -->
      <div class="stats-row">
        <div class="stat-box">
          <div class="stat-num">{{ intersections.length }}</div>
          <div class="stat-label">路口</div>
        </div>
        <div class="stat-box">
          <div class="stat-num">{{ roads.length }}</div>
          <div class="stat-label">道路</div>
        </div>
        <div class="stat-box">
          <div class="stat-num">{{ congestedCount }}</div>
          <div class="stat-label">拥堵</div>
        </div>
      </div>
      
      <!-- 图例 -->
      <div class="legend-section">
        <div class="section-title">拥堵等级</div>
        <div class="legend-grid">
          <div class="legend-item">
            <span class="legend-dot" style="background: #52c41a;"></span>
            <span>畅通</span>
          </div>
          <div class="legend-item">
            <span class="legend-dot" style="background: #faad14;"></span>
            <span>缓行</span>
          </div>
          <div class="legend-item">
            <span class="legend-dot" style="background: #ff4d4f;"></span>
            <span>拥堵</span>
          </div>
          <div class="legend-item">
            <span class="legend-dot" style="background: #8B0000;"></span>
            <span>严重</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { DataAnalysis } from '@element-plus/icons-vue'
import loadAMap from '@/utils/amap'

const props = defineProps({
  intersections: {
    type: Array,
    default: () => []
  },
  roads: {
    type: Array,
    default: () => []
  },
  cameras: {
    type: Array,
    default: () => []
  },
  showControls: {
    type: Boolean,
    default: true
  },
  maxRange: {
    type: Number,
    default: 5000
  }
})

const emit = defineEmits(['intersectionClick', 'roadClick'])

// Refs
const wrapperRef = ref(null)
const mapContainerRef = ref(null)
const mapInstance = ref(null)
const AMapInstance = ref(null)

// 控制状态
const currentView = ref('oblique')

// 拥堵数量
const congestedCount = computed(() => {
  return props.roads.filter(r => (r.congestion_level || 0) >= 0.4).length
})

// 视角预设
const viewPresets = [
  { name: 'top', label: '俯视', pitch: 0, zoom: 16 },
  { name: 'oblique', label: '斜视', pitch: 45, zoom: 15 },
  { name: 'street', label: '街道', pitch: 70, zoom: 17 }
]

// 地图元素
const mapElements = ref([])

// 拥堵颜色（与 MapView 一致）
const congestionColors = {
  smooth: '#00ff00',
  slow: '#ffaa00',
  congested: '#ff0000',
  severe: '#8B0000'
}

const roadTypeColors = {
  main_road: '#409eff',
  secondary: '#67c23a',
  branch: '#909399'
}

const getCongestionColor = (level) => {
  if (level === undefined || level === null) return congestionColors.smooth
  const congestion = Number(level)
  if (congestion >= 0.8) return congestionColors.severe
  if (congestion >= 0.6) return congestionColors.congested
  if (congestion >= 0.4) return congestionColors.slow
  return congestionColors.smooth
}

// 计算道路路径（包含中间点）
const getRoadPath = (road, intersections) => {
  const intersectionsMap = {}
  intersections.forEach(i => {
    intersectionsMap[i.id] = i
  })
  
  const start = intersectionsMap[road.start_intersection_id]
  const end = intersectionsMap[road.end_intersection_id]
  
  if (!start || !end) return null
  
  const startLng = Number(start.longitude)
  const startLat = Number(start.latitude)
  const endLng = Number(end.longitude)
  const endLat = Number(end.latitude)
  
  if (!startLng || !startLat || !endLng || !endLat) return null
  
  // 如果有中间点（coordinates），则与起点终点合并形成完整路径
  if (road.coordinates && Array.isArray(road.coordinates) && road.coordinates.length >= 1) {
    const path = [[startLng, startLat]]
    road.coordinates.forEach(p => {
      const lng = Number(p.longitude)
      const lat = Number(p.latitude)
      if (lng && lat) {
        path.push([lng, lat])
      }
    })
    path.push([endLng, endLat])
    return path
  }
  
  // 否则直接连接起点和终点
  return [[startLng, startLat], [endLng, endLat]]
}

// 初始化地图
const initMap = async () => {
  try {
    const AMap = await loadAMap()
    AMapInstance.value = AMap

    // 计算中心点 - 使用更严格的验证
    let centerLng = 114.2695
    let centerLat = 30.4590
    if (props.intersections.length > 0) {
      const validIntersections = props.intersections.filter(i => {
        const lng = Number(i.longitude)
        const lat = Number(i.latitude)
        return lng && lat && lng > 100 && lng < 120 && lat > 20 && lat < 40
      })
      
      if (validIntersections.length > 0) {
        const lngs = validIntersections.map(i => Number(i.longitude))
        const lats = validIntersections.map(i => Number(i.latitude))
        centerLng = lngs.reduce((a, b) => a + b, 0) / lngs.length
        centerLat = lats.reduce((a, b) => a + b, 0) / lats.length
      }
    }
    
    console.log('[Map3D] Center:', centerLng, centerLat)

    // 使用默认中心点确保有效
    const validCenter = (centerLng && centerLat && !isNaN(centerLng) && !isNaN(centerLat))
      ? [centerLng, centerLat]
      : [114.2695, 30.4590]
    
    console.log('[Map3D] Creating map with center:', validCenter)

    // 尝试使用 2D 模式避免 NaN 问题
    const map = new AMap.Map(mapContainerRef.value, {
      zoom: 15,
      center: validCenter,
      viewMode: '3D',  // 保留3D视图模式
      mapStyle: 'amap://styles/whitesmoke',
      features: ['bg', 'road'],
      pitch: 45,
      resizeEnable: true,
      showLabel: false,
      isHotspot: false
    })

    mapInstance.value = map

    map.on('complete', () => {
      console.log('[Map3D] Map loaded complete')
      setTimeout(() => {
        if (mapInstance.value) {
          mapInstance.value.resize()
          renderMapData()
        }
      }, 100)
    })

  } catch (e) {
    console.error('[Map3D] Map init error:', e)
  }
}

// 清除所有地图元素
const clearMapElements = () => {
  if (mapInstance.value && mapElements.value.length > 0) {
    mapInstance.value.remove(mapElements.value)
    mapElements.value = []
  }
}

// 渲染地图数据
const renderMapData = () => {
  clearMapElements()
  
  if (!mapInstance.value || !AMapInstance.value) return
  
  const AMap = AMapInstance.value
  const elements = []

  // ===== 渲染道路 =====
  let validRoads = 0
  props.roads.forEach(road => {
    const path = getRoadPath(road, props.intersections)
    if (!path || path.length < 2) {
      console.log('[Map3D] Invalid path for road:', road.id, path)
      return
    }
    
    // 验证所有坐标
    for (const point of path) {
      if (isNaN(point[0]) || isNaN(point[1])) {
        console.log('[Map3D] Invalid point in path:', road.id, point, 'path:', path)
        return
      }
    }
    
    validRoads++
    
    let strokeColor = roadTypeColors[road.type] || '#3f51b5'
    if (road.status === 'closed') strokeColor = '#f44336'
    else if (road.status === 'construction') strokeColor = '#ff9800'
    else if (road.status === 'maintenance') strokeColor = '#9c27b0'
    else if (road.congestion_level !== undefined && road.congestion_level !== null) {
      strokeColor = getCongestionColor(road.congestion_level)
    }
    
    let strokeWeight = 6
    if (road.type === 'main_road') strokeWeight = 8
    else if (road.type === 'secondary') strokeWeight = 7
    else if (road.type === 'branch') strokeWeight = 5
    
    const polyline = new AMap.Polyline({
      path: path,
      strokeColor: strokeColor,
      strokeWeight: strokeWeight,
      strokeOpacity: 0.8,
      zIndex: 10,
      extData: road
    })
    
    // 鼠标悬停效果
    const originalColor = strokeColor
    polyline.on('mouseover', () => {
      polyline.setOptions({
        strokeColor: '#00ffff',
        strokeWeight: strokeWeight + 2
      })
    })
    polyline.on('mouseout', () => {
      polyline.setOptions({
        strokeColor: originalColor,
        strokeWeight: strokeWeight
      })
    })
    
    polyline.on('click', () => {
      emit('roadClick', road)
    })
    
    elements.push(polyline)
    
    // 道路中点标签
    const midIndex = Math.floor(path.length / 2)
    const midPoint = path[midIndex]
    
    if (!midPoint || isNaN(midPoint[0]) || isNaN(midPoint[1])) {
      console.log('[Map3D] Invalid mid point:', road.id, midIndex, midPoint, 'path:', path)
    }
    
    const midLng = midPoint ? midPoint[0] : path[0][0]
    const midLat = midPoint ? midPoint[1] : path[0][1]
    
    const congestionText = road.congestion_level !== undefined && road.congestion_level !== null
      ? ` (${Math.round(Number(road.congestion_level) * 100)}%)`
      : ''
    const labelText = road.name || road.id
    
    const text = new AMap.Text({
      text: labelText + congestionText,
      position: [midLng, midLat],
      style: {
        color: '#ffffff',
        fontSize: '10px',
        backgroundColor: 'rgba(0,0,0,0.7)',
        padding: '2px 6px',
        borderRadius: '3px',
        border: 'none'
      },
      offset: new AMap.Pixel(-10, -10),
      zIndex: 15
    })
    
    text.on('click', () => {
      emit('roadClick', road)
    })
    
    elements.push(text)
  })
  
  console.log('[Map3D] Rendered', validRoads, 'roads')

  // ===== 渲染路口 =====
  let validIntersections = 0
  props.intersections.forEach(intersection => {
    const lng = Number(intersection.longitude)
    const lat = Number(intersection.latitude)
    
    if (isNaN(lng) || isNaN(lat) || lng < 50 || lng > 150 || lat < 10 || lat > 60) {
      console.log('[Map3D] Skipping invalid intersection:', intersection.id, lng, lat)
      return
    }
    validIntersections++
    
    const congestion = intersection.congestion_level || 0
    const color = getCongestionColor(congestion)
    const radius = 12 + congestion * 12
    
    // 圆形标记
    const circleMarker = new AMap.CircleMarker({
      center: [lng, lat],
      radius: radius,
      fillColor: color,
      fillOpacity: 0.85,
      strokeColor: '#ffffff',
      strokeWeight: 2,
      zIndex: 20,
      extData: intersection
    })
    
    circleMarker.on('click', () => {
      emit('intersectionClick', intersection)
    })
    
    elements.push(circleMarker)
    
    // 路口名称标签
    const labelContent = `<div style="
      background: ${color};
      color: #fff;
      padding: 3px 8px;
      border-radius: 4px;
      font-size: 11px;
      font-weight: 500;
      white-space: nowrap;
      box-shadow: 0 2px 8px rgba(0,0,0,0.3);
      border: 1px solid rgba(255,255,255,0.4);
    ">${intersection.name || intersection.id}</div>`
    
    const markerLabel = new AMap.Marker({
      position: [lng, lat],
      content: labelContent,
      offset: new AMap.Pixel(0, -radius - 25),
      zIndex: 25
    })
    
    elements.push(markerLabel)
  })
  
  console.log('[Map3D] Rendered', validIntersections, 'intersections')

  // 添加到地图
  if (elements.length > 0) {
    mapInstance.value.add(elements)
    mapElements.value = elements
  }

  // 自动调整视野
  if (elements.length > 0) {
    setTimeout(() => {
      if (mapInstance.value) {
        mapInstance.value.setFitView()
      }
    }, 100)
  }
}

// 设置视角
const setView = (view) => {
  currentView.value = view.name
  if (mapInstance.value) {
    mapInstance.value.setPitch(view.pitch)
    mapInstance.value.setZoom(view.zoom, true)
  }
}

// 生命周期
onMounted(async () => {
  await nextTick()
  await initMap()
})

onUnmounted(() => {
  if (mapInstance.value) {
    mapInstance.value.destroy()
    mapInstance.value = null
  }
})

// 监听数据变化
watch([() => props.intersections, () => props.roads], () => {
  if (mapInstance.value) {
    renderMapData()
  }
}, { deep: true })
</script>

<style scoped>
.map3d-wrapper {
  width: 100%;
  height: 100%;
  position: relative;
  overflow: hidden;
}

.map-container {
  width: 100%;
  height: 100%;
}

/* 控制面板 */
.control-panel {
  position: absolute;
  top: 16px;
  right: 16px;
  width: 200px;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.08);
  overflow: hidden;
  z-index: 100;
}

.panel-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 14px 16px;
  background: linear-gradient(135deg, #409eff 0%, #66b1ff 100%);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
}

.control-section {
  padding: 12px 16px;
  border-bottom: 1px solid #f0f0f0;
}

.section-title {
  font-size: 12px;
  color: #909399;
  margin-bottom: 10px;
}

.view-buttons {
  display: flex;
  gap: 6px;
}

.view-buttons :deep(.el-button) {
  flex: 1;
  padding: 6px 4px;
  font-size: 12px;
}

/* 统计行 */
.stats-row {
  display: flex;
  padding: 12px 16px;
  background: #fafafa;
  border-bottom: 1px solid #f0f0f0;
}

.stat-box {
  flex: 1;
  text-align: center;
}

.stat-box + .stat-box {
  border-left: 1px solid #e8e8e8;
}

.stat-num {
  font-size: 20px;
  font-weight: 700;
  color: #409eff;
}

.stat-label {
  font-size: 11px;
  color: #909399;
  margin-top: 2px;
}

/* 图例 */
.legend-section {
  padding: 12px 16px;
}

.legend-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #606266;
}

.legend-dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  flex-shrink: 0;
}
</style>
