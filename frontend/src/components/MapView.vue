<template>
  <div class="map-container" ref="mapContainer">
    <slot></slot>
  </div>
</template>

<script setup>
import { ref, watch, onMounted, onUnmounted, nextTick } from 'vue'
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
  showRoads: {
    type: Boolean,
    default: true
  },
  showIntersections: {
    type: Boolean,
    default: true
  },
  showCameras: {
    type: Boolean,
    default: false
  },
  clickable: {
    type: Boolean,
    default: true
  },
  selectedRoadPoints: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['intersectionClick', 'roadClick', 'cameraClick', 'mapClick'])

// Refs
const mapContainer = ref(null)
const mapInstance = ref(null)
const AMapInstance = ref(null)

// Map elements
const circleMarkers = ref([])
const textMarkers = ref([])
const roadPolylines = ref([])
const roadLabels = ref([])
const cameraMarkers = ref([])
const selectedPointMarkers = ref([])

// Colors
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

const cameraStatusColors = {
  online: '#00ff00',
  offline: '#ff0000',
  error: '#E6A23C',
  normal: '#22c55e',
  maintenance: '#facc15',
  broken: '#ef4444'
}

// Initialize map
onMounted(async () => {
  await nextTick()
  await initMap()

  // 如果地图已经完成加载（快速切换模式时可能发生），确保数据被渲染
  if (mapInstance.value) {
    renderMapData()
    if (props.clickable) {
      mapInstance.value.off('click', handleMapClick)
      mapInstance.value.on('click', handleMapClick)
    }
  }
})

onUnmounted(() => {
  if (mapInstance.value) {
    mapInstance.value.destroy()
  }
})

const initMap = async () => {
  try {
    const AMap = await loadAMap()
    AMapInstance.value = AMap

    // Calculate center
    let centerLng = 114.2695
    let centerLat = 30.4590
    if (props.intersections.length > 0) {
      const lngs = props.intersections.map(i => Number(i.longitude)).filter(l => l)
      const lats = props.intersections.map(i => Number(i.latitude)).filter(l => l)
      if (lngs.length > 0 && lats.length > 0) {
        centerLng = lngs.reduce((a, b) => a + b) / lngs.length
        centerLat = lats.reduce((a, b) => a + b) / lats.length
      }
    }

    console.log('[MapView] Initializing map with center:', [centerLng, centerLat])
    console.log('[MapView] Container element:', mapContainer.value)

    const map = new AMap.Map(mapContainer.value, {
      zoom: 15,
      center: [centerLng, centerLat],
      mapStyle: 'amap://styles/whitesmoke',
      viewMode: '2D',
      showLabel: false,
      features: ['bg', 'road'],
      resizeEnable: true
    })

    mapInstance.value = map
    console.log('[MapView] Map instance created:', map)

    map.on('complete', () => {
      console.log('[MapView] Map loaded complete')
      setTimeout(() => {
        if (mapInstance.value) {
          mapInstance.value.resize()
          mapInstance.value.setFitView()
          // 地图加载完成后，渲染数据并绑定点击监听
          console.log('[MapView] Map complete, calling renderMapData')
          renderMapData()
          // 如果 clickable 为 true，确保点击监听器已绑定
          if (props.clickable) {
            console.log('[MapView] Attaching click listener on map complete')
            mapInstance.value.off('click', handleMapClick)
            mapInstance.value.on('click', handleMapClick)
          }
        }
      }, 100)
    })

    // 不要在这里调用 renderMapData()，让它在 complete 事件中调用
    // renderMapData() 会在 watch 中被调用当数据变化时
  } catch (e) {
    console.error('地图加载失败', e)
  }
}

// 将点击处理函数提取出来
const handleMapClick = (e) => {
  console.log('[MapView] Map clicked:', e.lnglat.getLng(), e.lnglat.getLat())
  emit('mapClick', { lng: e.lnglat.getLng(), lat: e.lnglat.getLat() })
}

// 动态监听 clickable 属性变化
watch(
  () => props.clickable,
  (isClickable) => {
    console.log('[MapView] clickable changed:', isClickable, 'map ready:', !!mapInstance.value)

    if (!mapInstance.value) {
      console.log('[MapView] Map not ready, will attach listener later')
      return
    }

    // 总是先移除旧监听器，再添加新的
    mapInstance.value.off('click', handleMapClick)

    if (isClickable) {
      console.log('[MapView] Attaching click listener')
      mapInstance.value.on('click', handleMapClick)
    }
  },
  { immediate: true }
)

// Watch for data changes
watch(
  () => [props.intersections, props.roads, props.cameras],
  () => {
    renderMapData()
  },
  { deep: true }
)

// Watch for selected road points changes
watch(
  () => props.selectedRoadPoints,
  () => {
    renderSelectedRoadPoints()
  },
  { deep: true }
)

// Public methods
const fitAllMarkers = () => {
  if (mapInstance.value) {
    mapInstance.value.setFitView()
  }
}

const setCenter = (lng, lat, zoom = 18) => {
  if (mapInstance.value) {
    mapInstance.value.setCenter([Number(lng), Number(lat)])
    mapInstance.value.setZoom(zoom)
  }
}

// Public method to refresh map (for when container size changes)
const refreshMap = () => {
  if (mapInstance.value) {
    console.log('[MapView] Refreshing map')
    mapInstance.value.resize()
    renderMapData()
    // 确保点击监听器已绑定
    if (props.clickable) {
      mapInstance.value.off('click', handleMapClick)
      mapInstance.value.on('click', handleMapClick)
    }
  }
}

defineExpose({ fitAllMarkers, setCenter, mapInstance, refreshMap })

// Clear all layers
const clearAllLayers = () => {
  if (!mapInstance.value) return

  circleMarkers.value.forEach(m => mapInstance.value.remove(m))
  textMarkers.value.forEach(m => mapInstance.value.remove(m))
  roadPolylines.value.forEach(p => mapInstance.value.remove(p))
  roadLabels.value.forEach(l => mapInstance.value.remove(l))
  cameraMarkers.value.forEach(c => mapInstance.value.remove(c))
  selectedPointMarkers.value.forEach(m => mapInstance.value.remove(m))

  // 使用 triggerRef 手动触发更新，避免深层响应式追踪
  circleMarkers.value = []
  textMarkers.value = []
  roadPolylines.value = []
  roadLabels.value = []
  cameraMarkers.value = []
  selectedPointMarkers.value = []
}

// Render all data
const renderMapData = () => {
  if (!mapInstance.value || !AMapInstance.value) {
    console.log('[MapView] renderMapData skipped: map not ready')
    return
  }
  const AMap = AMapInstance.value

  console.log('[MapView] renderMapData called:', {
    intersections: props.intersections.length,
    roads: props.roads.length,
    cameras: props.cameras.length,
    showIntersections: props.showIntersections,
    showRoads: props.showRoads,
    showCameras: props.showCameras,
    clickable: props.clickable
  })

  clearAllLayers()

  if (props.showIntersections) {
    renderIntersections(AMap)
  }
  if (props.showRoads) {
    renderRoads(AMap)
  }
  if (props.showCameras) {
    renderCameras(AMap)
  }
  if (props.selectedRoadPoints && props.selectedRoadPoints.length > 0) {
    renderSelectedRoadPoints()
  }

  // 确保点击监听器已绑定
  if (props.clickable) {
    console.log('[MapView] renderMapData: ensuring click listener is attached')
    mapInstance.value.off('click', handleMapClick)
    mapInstance.value.on('click', handleMapClick)
  }
}

// Render intersections
const renderIntersections = (AMap) => {
  // Count roads per intersection
  const roadCounts = {}
  props.roads.forEach(r => {
    if (r.start_intersection_id) roadCounts[r.start_intersection_id] = (roadCounts[r.start_intersection_id] || 0) + 1
    if (r.end_intersection_id) roadCounts[r.end_intersection_id] = (roadCounts[r.end_intersection_id] || 0) + 1
  })

  props.intersections.forEach(item => {
    const lng = Number(item.longitude)
    const lat = Number(item.latitude)
    if (!lng || !lat) return

    const count = roadCounts[item.id] || 0
    const radius = Math.min(15 + count * 3, 30)

    let fillColor = congestionColors.smooth
    const connectedRoads = getRoadsByIntersection(item.id)
    if (connectedRoads.some(r => r.status === 'closed')) {
      fillColor = '#f44336'
    } else if (connectedRoads.some(r => r.status === 'construction' || r.status === 'maintenance')) {
      fillColor = '#ff9800'
    }

    const circleMarker = new AMap.CircleMarker({
      center: [lng, lat],
      radius: radius,
      fillColor: fillColor,
      strokeColor: '#ffffff',
      strokeWeight: 2,
      strokeOpacity: 0.8
    })

    const text = new AMap.Text({
      text: item.name,
      position: [lng, lat],
      style: {
        color: '#ffffff',
        fontSize: '12px',
        fontWeight: 'bold',
        backgroundColor: 'rgba(0,0,0,0.7)',
        padding: '3px 8px',
        borderRadius: '4px',
        border: 'none'
      },
      offset: new AMap.Pixel(-10, -15)
    })

    // Hover event
    let infoWindow = null
    const showInfoWindow = () => {
      infoWindow = new AMap.InfoWindow({
        isCustom: true,
        content: createIntersectionInfoWindow(item, fillColor, count),
        offset: new AMap.Pixel(0, -25),
        closeWhenClickMap: true
      })
      infoWindow.open(mapInstance.value, [lng, lat])
    }
    const hideInfoWindow = () => {
      if (infoWindow) infoWindow.close()
    }

    circleMarker.on('mouseover', showInfoWindow)
    circleMarker.on('mouseout', hideInfoWindow)
    text.on('mouseover', showInfoWindow)
    text.on('mouseout', hideInfoWindow)

    // Click event
    circleMarker.on('click', () => emit('intersectionClick', item))
    text.on('click', () => emit('intersectionClick', item))

    mapInstance.value.add(circleMarker)
    mapInstance.value.add(text)
    circleMarkers.value.push(circleMarker)
    textMarkers.value.push(text)
  })
}

// Helper: 计算道路路径
// 优先级：起点+中间点+终点 > 起点+终点
const getRoadPath = (road, intersections) => {
  const start = intersections.find(i => i.id === road.start_intersection_id)
  const end = intersections.find(i => i.id === road.end_intersection_id)
  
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

// Render roads
const renderRoads = (AMap) => {
  props.roads.forEach(item => {
    // 使用辅助函数计算路径（中间点优先，否则直线连接）
    const path = getRoadPath(item, props.intersections)
    if (!path) return

    let strokeColor = roadTypeColors[item.type] || '#3f51b5'
    if (item.status === 'closed') strokeColor = '#f44336'
    else if (item.status === 'construction') strokeColor = '#ff9800'
    else if (item.status === 'maintenance') strokeColor = '#9c27b0'
    else if (item.congestion_level !== undefined && item.congestion_level !== null) {
      const congestion = Number(item.congestion_level)
      if (congestion >= 0.8) strokeColor = '#8B0000'
      else if (congestion >= 0.6) strokeColor = '#ff0000'
      else if (congestion >= 0.4) strokeColor = '#ffaa00'
      else strokeColor = '#00ff00'
    }

    let strokeWeight = 5
    if (item.type === 'main_road') strokeWeight = 8
    else if (item.type === 'secondary') strokeWeight = 7
    else if (item.type === 'branch') strokeWeight = 5

    const polyline = new AMap.Polyline({
      path: path,
      strokeColor: strokeColor,
      strokeWeight: strokeWeight,
      strokeOpacity: 0.8,
      bubble: true  // 让点击事件冒泡到地图
    })

    // 计算路径中点用于放置标签
    const midIndex = Math.floor(path.length / 2)
    const midLng = path[midIndex][0]
    const midLat = path[midIndex][1]

    const congestionText = item.congestion_level !== undefined && item.congestion_level !== null
      ? ` (${Math.round(Number(item.congestion_level) * 100)}%)`
      : ''
    const labelText = item.name || item.id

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
      offset: new AMap.Pixel(-10, -10)
    })

    // Hover highlight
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

    polyline.on('click', () => emit('roadClick', item))
    text.on('click', () => emit('roadClick', item))

    mapInstance.value.add(polyline)
    mapInstance.value.add(text)
    roadPolylines.value.push(polyline)
    roadLabels.value.push(text)
  })
}

// Render cameras
const renderCameras = (AMap) => {
  const cameraCounts = {}
  props.cameras.forEach(c => {
    const key = c.intersection_id || 'none'
    cameraCounts[key] = (cameraCounts[key] || 0) + 1
  })

  const currentCounts = {}

  props.cameras.forEach(item => {
    let lng = null
    let lat = null

    const intersection = props.intersections.find(i => i.id === item.intersection_id)
    const road = props.roads.find(r => r.id === item.road_id)

    if (intersection && road) {
      const startInter = props.intersections.find(i => i.id === road.start_intersection_id)
      const endInter = props.intersections.find(i => i.id === road.end_intersection_id)

      if (startInter && endInter) {
        const isStart = String(intersection.id) === String(road.start_intersection_id)
        const isEnd = String(intersection.id) === String(road.end_intersection_id)

        if (isStart || isEnd) {
          const p1 = isStart ? startInter : endInter
          const p2 = isStart ? endInter : startInter

          lng = Number(p1.longitude) + (Number(p2.longitude) - Number(p1.longitude)) * 0.25
          lat = Number(p1.latitude) + (Number(p2.latitude) - Number(p1.latitude)) * 0.25
        } else {
          lng = (Number(startInter.longitude) + Number(endInter.longitude)) / 2
          lat = (Number(startInter.latitude) + Number(endInter.latitude)) / 2
        }
      }
    } else if (intersection) {
      lng = Number(intersection.longitude)
      lat = Number(intersection.latitude)

      const count = cameraCounts[intersection.id] || 1
      if (!currentCounts[intersection.id]) currentCounts[intersection.id] = 0
      const idx = currentCounts[intersection.id]++

      const angle = (2 * Math.PI * idx) / count
      const radius = 0.0003
      lng += Math.cos(angle) * radius
      lat += Math.sin(angle) * radius
    } else if (road) {
      const startInter = props.intersections.find(i => i.id === road.start_intersection_id)
      const endInter = props.intersections.find(i => i.id === road.end_intersection_id)

      if (startInter && endInter) {
        lng = (Number(startInter.longitude) + Number(endInter.longitude)) / 2
        lat = (Number(startInter.latitude) + Number(endInter.latitude)) / 2
      }
    }

    if (lng === null || lat === null) return

    const fillColor = cameraStatusColors[item.status] || '#888888'

    const circleMarker = new AMap.CircleMarker({
      center: [lng, lat],
      radius: 8,
      fillColor: fillColor,
      strokeColor: '#ffffff',
      strokeWeight: 2
    })

    const text = new AMap.Text({
      text: item.name,
      position: [lng, lat],
      style: {
        fontSize: '10px',
        backgroundColor: 'rgba(0,0,0,0.7)',
        color: '#fff',
        padding: '2px'
      },
      offset: new AMap.Pixel(-10, -15)
    })

    let infoWindow = null
    const showCameraInfoWindow = () => {
      infoWindow = new AMap.InfoWindow({
        isCustom: true,
        content: createCameraInfoWindow(item, fillColor),
        offset: new AMap.Pixel(0, -20),
        closeWhenClickMap: true
      })
      infoWindow.open(mapInstance.value, [lng, lat])
    }
    const hideCameraInfoWindow = () => {
      if (infoWindow) infoWindow.close()
    }

    circleMarker.on('mouseover', showCameraInfoWindow)
    circleMarker.on('mouseout', hideCameraInfoWindow)
    text.on('mouseover', showCameraInfoWindow)
    text.on('mouseout', hideCameraInfoWindow)

    circleMarker.on('click', () => emit('cameraClick', item))
    text.on('click', () => emit('cameraClick', item))

    mapInstance.value.add(circleMarker)
    mapInstance.value.add(text)
    cameraMarkers.value.push(circleMarker)
    cameraMarkers.value.push(text)
  })
}

// Render selected road points (for road point selector)
const renderSelectedRoadPoints = () => {
  if (!mapInstance.value || !AMapInstance.value) return
  const AMap = AMapInstance.value

  // Clear existing markers
  selectedPointMarkers.value.forEach(m => mapInstance.value.remove(m))
  selectedPointMarkers.value = []

  // Don't render if empty
  if (!props.selectedRoadPoints || props.selectedRoadPoints.length === 0) return

  props.selectedRoadPoints.forEach((point, index) => {
    const lng = Number(point.longitude)
    const lat = Number(point.latitude)
    if (!lng || !lat) return

    // Create a marker for the point
    const marker = new AMap.Marker({
      position: [lng, lat],
      content: `<div style="
        background: #409eff;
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

    // Add tooltip
    marker.setTitle(`${point.longitude.toFixed(6)}, ${point.latitude.toFixed(6)}`)

    mapInstance.value.add(marker)
    selectedPointMarkers.value.push(marker)
  })

  // Draw a connecting line through all points if there are multiple
  if (props.selectedRoadPoints.length >= 2) {
    const path = props.selectedRoadPoints.map(p => [Number(p.longitude), Number(p.latitude)])
    const polyline = new AMap.Polyline({
      path: path,
      strokeColor: '#409eff',
      strokeWeight: 4,
      strokeOpacity: 0.8,
      strokeStyle: 'dashed',
      bubble: true  // 冒泡到地图点击事件
    })
    mapInstance.value.add(polyline)
    selectedPointMarkers.value.push(polyline)
  }

  // 确保点击监听器已绑定
  if (props.clickable) {
    mapInstance.value.off('click', handleMapClick)
    mapInstance.value.on('click', handleMapClick)
  }
}

// Helper functions
const getRoadsByIntersection = (intersectionId) => {
  return props.roads.filter(r =>
    String(r.start_intersection_id) === String(intersectionId) ||
    String(r.end_intersection_id) === String(intersectionId)
  )
}

const getCameraStatusText = (status) => {
  const statusMap = {
    online: '在线',
    offline: '离线',
    error: '故障',
    normal: '在线',
    maintenance: '维护中',
    broken: '故障'
  }
  return statusMap[status] || status || '未知'
}

const createIntersectionInfoWindow = (item, fillColor, roadCount) => {
  return `
    <div style="
      padding: 14px 16px;
      background: #ffffff;
      border-radius: 10px;
      box-shadow: 0 4px 20px rgba(0,0,0,0.2);
      min-width: 150px;
      border: 1px solid #e5e7eb;
    ">
      <div style="
        font-size: 15px;
        font-weight: 600;
        margin-bottom: 10px;
        color: ${fillColor};
        padding-bottom: 8px;
        border-bottom: 1px solid #e5e7eb;
      ">
        ${item.name}
      </div>
      <div style="display: flex; align-items: center; margin-bottom: 6px;">
        <span style="color: #6b7280; font-size: 12px;">ID:</span>
        <span style="color: #374151; font-size: 12px; margin-left: 8px;">${item.id}</span>
      </div>
      <div style="display: flex; align-items: center;">
        <span style="color: #6b7280; font-size: 12px;">连接道路:</span>
        <span style="color: #22c55e; font-size: 13px; font-weight: 600; margin-left: 8px;">${roadCount} 条</span>
      </div>
    </div>
  `
}

const createCameraInfoWindow = (item, fillColor) => {
  const statusText = getCameraStatusText(item.status)
  return `
    <div style="
      padding: 14px 16px;
      background: #ffffff;
      border-radius: 10px;
      box-shadow: 0 4px 20px rgba(0,0,0,0.2);
      min-width: 150px;
      border: 1px solid #e5e7eb;
    ">
      <div style="
        font-size: 14px;
        font-weight: 600;
        margin-bottom: 10px;
        color: #374151;
        padding-bottom: 8px;
        border-bottom: 1px solid #e5e7eb;
      ">
        ${item.name}
      </div>
      <div style="display: flex; align-items: center; margin-bottom: 6px;">
        <span style="color: #6b7280; font-size: 12px;">ID:</span>
        <span style="color: #374151; font-size: 12px; margin-left: 8px;">${item.id}</span>
      </div>
      <div style="display: flex; align-items: center;">
        <span style="color: #6b7280; font-size: 12px;">状态:</span>
        <span style="color: ${fillColor}; font-size: 13px; font-weight: 600; margin-left: 8px;">${statusText}</span>
      </div>
    </div>
  `
}
</script>

<style scoped>
.map-container {
  flex: 1;
  height: 100%;
  min-height: 500px;
  position: relative;
  width: 100%;
}
</style>
