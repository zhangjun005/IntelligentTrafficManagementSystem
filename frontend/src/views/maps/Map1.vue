<template>
  <div class="map-page">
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

    <!-- 地图容器 -->
    <div class="content-wrapper">
      <!-- 2D地图 -->
      <MapView
        v-if="viewMode === '2d'"
        ref="mapViewRef"
        :intersections="intersections"
        :roads="roads"
        :cameras="[]"
        :show-roads="true"
        :show-intersections="true"
        :show-cameras="false"
        :clickable="true"
        @intersectionClick="handleIntersectionClick"
        @roadClick="handleRoadClick"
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
        @intersectionClick="handleIntersectionClick"
        @roadClick="handleRoadClick"
      />
    </div>

    <!-- 图例 -->
    <div class="map-legend">
      <div class="legend-title">拥堵状态</div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #00ff00;"></span> 畅通
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #ffaa00;"></span> 缓行
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #ff4444;"></span> 拥堵
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #8B0000;"></span> 严重拥堵
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { MapLocation, Box } from '@element-plus/icons-vue'
import MapView from '@/components/MapView.vue'
import Map3D from '@/components/Map3D.vue'
import api from '@/utils/api'
import { getAllRecentTrafficFlow } from '@/api/traffic'

const mapViewRef = ref(null)
const map3DRef = ref(null)
const viewMode = ref('2d')

const intersections = ref([])
const roads = ref([])

// 路口拥堵数据
const intersectionCongestionMap = ref({})

// 处理后的路口数据（包含拥堵等级）
const processedIntersections = computed(() => {
  return intersections.value.map(intersection => {
    const congestionData = intersectionCongestionMap.value[intersection.id] || {}
    return {
      ...intersection,
      congestion_level: Number(congestionData.congestion_level) || 0,
      avg_speed: Number(congestionData.avg_speed) || 45
    }
  })
})

// 处理后的道路数据
const processedRoads = computed(() => {
  return roads.value.map(road => {
    // 计算道路拥堵（基于关联路口）
    const startCong = intersectionCongestionMap.value[road.start_intersection_id] || {}
    const endCong = intersectionCongestionMap.value[road.end_intersection_id] || {}
    
    const congestionAB = Number(endCong.congestion_level) || 0
    const congestionBA = Number(startCong.congestion_level) || 0
    const congestion_level = Math.max(congestionAB, congestionBA)
    
    // 优先使用原始值，否则使用计算的拥堵值
    const finalCongestion = (road.congestion_level !== undefined && road.congestion_level !== null && road.congestion_level !== '')
      ? Number(road.congestion_level) || congestion_level
      : congestion_level
    
    return {
      ...road,
      congestion_level: finalCongestion
    }
  })
})

onMounted(async () => {
  await fetchMapData()
  await loadCongestionData()
})

const fetchMapData = async () => {
  try {
    const [intersectionsRes, roadsRes] = await Promise.all([
      api.get('/intersections/'),
      api.get('/roads/')
    ])
    
    intersections.value = intersectionsRes?.intersections || []
    roads.value = Array.isArray(roadsRes) ? roadsRes : []
    
    console.log('[Map1] Loaded data:', {
      intersections: intersections.value.length,
      roads: roads.value.length
    })
    
    // 调试：检查数据结构
    if (intersections.value.length > 0) {
      console.log('[Map1] Intersection sample:', JSON.stringify(intersections.value[0]))
    }
    if (roads.value.length > 0) {
      console.log('[Map1] Road sample:', JSON.stringify(roads.value[0]))
    }
    
    if (intersections.value.length === 0) {
      ElMessage.warning('暂无路口数据')
    }
  } catch (error) {
    console.error('[Map1] Failed to fetch map data:', error)
    ElMessage.error('获取地图数据失败')
  }
}

// 加载拥堵数据
const loadCongestionData = async () => {
  try {
    const flowData = await getAllRecentTrafficFlow(1)
    
    if (!Array.isArray(flowData) || flowData.length === 0) {
      console.log('[Map1] 暂无车流数据')
      return
    }
    
    const congestionMap = {}
    flowData.forEach(item => {
      const intersectionId = item.intersection_id
      const timestamp = new Date(item.timestamp)
      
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
    console.log('[Map1] 加载拥堵数据:', Object.keys(congestionMap).length, '个路口')
  } catch (error) {
    console.error('[Map1] 获取拥堵数据失败:', error)
  }
}

const handleIntersectionClick = (intersection) => {
  console.log('[Map1] Clicked intersection:', intersection)
  ElMessage.info(`路口: ${intersection.name || intersection.id}`)
}

const handleRoadClick = (road) => {
  console.log('[Map1] Clicked road:', road)
  ElMessage.info(`道路: ${road.name || road.id}`)
}
</script>

<style scoped>
.map-page {
  width: 100%;
  height: 100%;
  padding: 16px;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 10px;
  position: relative;
}

/* 视图模式切换 */
.view-mode-tabs {
  display: flex;
  gap: 4px;
  background: #fff;
  padding: 6px 10px;
  border-radius: 8px;
  width: fit-content;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  z-index: 10;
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

/* 地图容器 */
.content-wrapper {
  flex: 1;
  display: flex;
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  height: 100%;
  box-sizing: border-box;
}

.content-wrapper :deep(.map-container) {
  width: 100%;
  height: 100%;
}

/* 图例 */
.map-legend {
  position: absolute;
  bottom: 30px;
  left: 30px;
  background: rgba(255, 255, 255, 0.95);
  padding: 12px 16px;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  z-index: 10;
}

.legend-title {
  font-size: 13px;
  font-weight: bold;
  color: #303133;
  margin-bottom: 10px;
  padding-bottom: 8px;
  border-bottom: 1px solid #e4e7ed;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #606266;
  font-size: 12px;
  margin: 6px 0;
}

.legend-dot {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  flex-shrink: 0;
  box-shadow: 0 0 4px currentColor;
}
</style>
