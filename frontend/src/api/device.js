/**
 * 设备管理 API
 * 与后端 /api/v1/devices 和 /api/v1/video 端点对接
 */
import api from '@/utils/api'

// ==================== 设备代码浏览命令 ====================

/**
 * 创建设备项目目录查询命令
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 查询参数
 * @returns {Promise<Object>} 命令创建结果
 */
export function createProjectTreeCommand(deviceId, data = {}) {
  return api.post(`/devices/${deviceId}/commands/project-tree`, data)
}

/**
 * 创建设备项目文件读取命令
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 文件读取参数
 * @returns {Promise<Object>} 命令创建结果
 */
export function createProjectFileCommand(deviceId, data) {
  return api.post(`/devices/${deviceId}/commands/project-file`, data)
}

/**
 * 获取设备命令详情
 * @param {string} deviceId - 设备ID
 * @param {string} commandId - 命令ID
 * @returns {Promise<Object>} 命令详情
 */
export function getDeviceCommandDetail(deviceId, commandId) {
  return api.get(`/devices/${deviceId}/commands/${commandId}`)
}

export function createDeviceCommand(deviceId, command, params = {}) {
  return api.post(`/devices/${deviceId}/commands`, {
    device_id: deviceId,
    command,
    params,
    priority: 8,
    expired_seconds: 300
  })
}

// ==================== 设备注册与心跳 ====================

/**
 * 设备注册
 * @param {Object} data - 注册数据
 * @returns {Promise<Object>} 注册结果
 */
export function registerDevice(data) {
  return api.post('/devices/register', data)
}

/**
 * 设备心跳
 * @param {Object} data - 心跳数据
 * @returns {Promise<Object>} 心跳响应
 */
export function deviceHeartbeat(data) {
  return api.post('/devices/heartbeat', data)
}

// ==================== 设备 CRUD ====================

/**
 * 获取设备列表
 * @param {Object} params - 查询参数
 * @param {number} params.skip - 跳过数量
 * @param {number} params.limit - 返回数量
 * @param {string} params.status - 按状态筛选
 * @param {string} params.device_type - 按类型筛选
 * @returns {Promise<Object>} 设备列表响应
 */
export function getDeviceList(params = {}) {
  return api.get('/devices/list', { params })
}

/**
 * 获取设备详情
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} 设备详情
 */
export function getDevice(deviceId) {
  return api.get(`/devices/${deviceId}`)
}

/**
 * 创建设备
 * @param {Object} data - 设备数据
 * @returns {Promise<Object>} 创建的设备
 */
export function createDevice(data) {
  return api.post('/devices/create', data)
}

/**
 * 更新设备
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 更新数据
 * @returns {Promise<Object>} 更新后的设备
 */
export function updateDevice(deviceId, data) {
  return api.put(`/devices/${deviceId}`, data)
}

/**
 * 删除设备
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} 删除结果
 */
export function deleteDevice(deviceId) {
  return api.delete(`/devices/${deviceId}`)
}

// ==================== 设备统计 ====================

/**
 * 获取设备统计
 * @returns {Promise<Object>} 设备统计信息
 */
export function getDeviceStatistics() {
  return api.get('/devices/statistics/summary')
}

// ==================== 路口管理 ====================

/**
 * 获取路口列表
 * @param {Object} params - 查询参数
 * @param {number} params.skip - 跳过数量
 * @param {number} params.limit - 返回数量
 * @returns {Promise<Object>} 路口列表
 */
export function getIntersections(params = {}) {
  return api.get('/intersections/', { params })
}

// ==================== 设备路口管理 ====================

/**
 * 获取设备管理的路口列表
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} 路口列表
 */
export function getDeviceIntersections(deviceId) {
  return api.get(`/devices/${deviceId}/intersections`)
}

/**
 * 绑定路口到设备
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 绑定数据
 * @returns {Promise<Object>} 绑定结果
 */
export function bindIntersectionToDevice(deviceId, data) {
  return api.post(`/devices/${deviceId}/intersections`, data)
}

/**
 * 解绑路口
 * @param {string} deviceId - 设备ID
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 解绑结果
 */
export function unbindIntersection(deviceId, intersectionId) {
  return api.delete(`/devices/${deviceId}/intersections/${intersectionId}`)
}

/**
 * 获取路口的摄像头列表
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 摄像头列表
 */
export function getIntersectionCameras(intersectionId) {
  return api.get(`/intersections/${intersectionId}/cameras`)
}

// ==================== RTSP 流管理 ====================

/**
 * 获取设备的 RTSP 流列表
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} 流列表
 */
export function getDeviceStreams(deviceId) {
  return api.get(`/devices/${deviceId}/streams`)
}

/**
 * 创建 RTSP 流配置
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 流配置数据
 * @returns {Promise<Object>} 创建的流
 */
export function createDeviceStream(deviceId, data) {
  return api.post(`/devices/${deviceId}/streams`, data)
}

/**
 * 更新 RTSP 流配置
 * @param {string} deviceId - 设备ID
 * @param {string} streamId - 流ID
 * @param {Object} data - 更新数据
 * @returns {Promise<Object>} 更新后的流
 */
export function updateDeviceStream(deviceId, streamId, data) {
  return api.put(`/devices/${deviceId}/streams/${streamId}`, data)
}

/**
 * 删除 RTSP 流配置
 * @param {string} deviceId - 设备ID
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} 删除结果
 */
export function deleteDeviceStream(deviceId, streamId) {
  return api.delete(`/devices/${deviceId}/streams/${streamId}`)
}

// ==================== 设备流量上报 ====================

/**
 * 上报车流数据（支持多路口）
 * @param {Object} data - 流量数据
 * @returns {Promise<Object>} 上报结果
 */
export function reportFlowData(data) {
  return api.post('/devices/flow-update', data)
}

// ==================== 设备通信日志 ====================

/**
 * 获取设备通信日志
 * @param {string} deviceId - 设备ID
 * @param {Object} params - 查询参数
 * @returns {Promise<Object>} 日志列表
 */
export function getDeviceLogs(deviceId, params = {}) {
  return api.get(`/devices/${deviceId}/logs`, { params })
}

// ==================== 设备控制 ====================

/**
 * 远程控制设备
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 控制命令
 * @returns {Promise<Object>} 控制结果
 */
export function controlDevice(deviceId, data) {
  return api.post(`/devices/${deviceId}/control`, data)
}

// ==================== OTA 升级 ====================

/**
 * OTA 固件升级
 * @param {Object} data - 升级数据
 * @returns {Promise<Object>} 升级任务
 */
export function otaUpdate(data) {
  return api.post('/devices/ota-update', data)
}

/**
 * 获取设备的OTA任务列表
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} OTA任务列表
 */
export function getDeviceOtaTasks(deviceId) {
  return api.get(`/devices/${deviceId}/ota-tasks`)
}

/**
 * 获取设备运行日志
 * @param {string} deviceId - 设备ID
 * @param {Object} params - 查询参数
 * @returns {Promise<Object>} 运行日志列表
 */
export function getDeviceRuntimeLogs(deviceId, params = {}) {
  return api.get(`/devices/${deviceId}/runtime-logs`, { params })
}

// ==================== 视频流 API ====================

/**
 * 获取所有视频流
 * @returns {Promise<Object>} 流列表
 */
export function getAllStreams() {
  return api.get('/video/streams')
}

/**
 * 获取流状态
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} 流状态
 */
export function getStreamStatus(streamId) {
  return api.get(`/video/streams/${streamId}/status`)
}

/**
 * 启动视频流
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} 启动结果
 */
export function startStream(streamId) {
  return api.post(`/video/streams/${streamId}/start`)
}

/**
 * 停止视频流
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} 停止结果
 */
export function stopStream(streamId) {
  return api.post(`/video/streams/${streamId}/stop`)
}

/**
 * 重启视频流
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} 重启结果
 */
export function restartStream(streamId) {
  return api.post(`/video/streams/${streamId}/restart`)
}

/**
 * 获取 HLS 流地址
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} HLS 地址
 */
export function getHlsUrl(streamId) {
  return api.get(`/video/streams/${streamId}/hls-url`)
}

/**
 * 获取 WebSocket 连接地址
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} WebSocket 地址
 */
export function getWebSocketUrl(streamId) {
  return api.get(`/video/streams/${streamId}/ws-url`)
}

/**
 * 批量启动流
 * @param {Array} streamIds - 流ID列表
 * @returns {Promise<Object>} 批量结果
 */
export function batchStartStreams(streamIds) {
  return api.post('/video/streams/batch-start', streamIds)
}

/**
 * 批量停止流
 * @param {Array} streamIds - 流ID列表
 * @returns {Promise<Object>} 批量结果
 */
export function batchStopStreams(streamIds) {
  return api.post('/video/streams/batch-stop', streamIds)
}

/**
 * 获取流缓冲区信息
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} 缓冲区信息
 */
export function getBufferInfo(streamId) {
  return api.get(`/video/streams/${streamId}/buffer`)
}

/**
 * 清空流缓冲区
 * @param {string} streamId - 流ID
 * @returns {Promise<Object>} 清空结果
 */
export function clearBuffer(streamId) {
  return api.delete(`/video/streams/${streamId}/buffer`)
}

/**
 * 获取视频流统计信息
 * @returns {Promise<Object>} 统计信息
 */
export function getVideoStatistics() {
  return api.get('/video/statistics')
}

// ==================== 设备道路映射 ====================

/**
 * 获取设备的道路映射列表
 * @param {string} deviceId - 设备ID
 * @param {string} intersectionId - 路口ID（可选）
 * @returns {Promise<Object>} 道路映射列表
 */
export function getDeviceRoadMappings(deviceId, intersectionId = null) {
  const params = intersectionId ? { intersection_id: intersectionId } : {}
  return api.get(`/devices/${deviceId}/road-mappings`, { params })
}

/**
 * 创建道路映射
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 映射数据
 * @returns {Promise<Object>} 创建结果
 */
export function createDeviceRoadMapping(deviceId, data) {
  return api.post(`/devices/${deviceId}/road-mappings`, data)
}

/**
 * 更新道路映射
 * @param {string} deviceId - 设备ID
 * @param {string} mappingId - 映射ID
 * @param {Object} data - 更新数据
 * @returns {Promise<Object>} 更新结果
 */
export function updateDeviceRoadMapping(deviceId, mappingId, data) {
  return api.put(`/devices/${deviceId}/road-mappings/${mappingId}`, data)
}

/**
 * 删除道路映射
 * @param {string} deviceId - 设备ID
 * @param {string} mappingId - 映射ID
 * @returns {Promise<Object>} 删除结果
 */
export function deleteDeviceRoadMapping(deviceId, mappingId) {
  return api.delete(`/devices/${deviceId}/road-mappings/${mappingId}`)
}

/**
 * 获取道路映射字典
 * @param {string} deviceId - 设备ID
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 映射字典 {device_road_key: road_id}
 */
export function getRoadMappingDictionary(deviceId, intersectionId) {
  return api.get(`/devices/${deviceId}/road-mappings/dictionary`, {
    params: { intersection_id: intersectionId }
  })
}

/**
 * 获取设备可绑定的道路列表
 * @param {string} deviceId - 设备ID
 * @param {string} intersectionId - 路口ID（可选）
 * @returns {Promise<Object>} 可绑定道路列表
 */
export function getAvailableRoadsForDevice(deviceId, intersectionId = null) {
  const params = intersectionId ? { intersection_id: intersectionId } : {}
  return api.get(`/devices/${deviceId}/available-roads`, { params })
}

/**
 * 下发事故示例检测命令到开发板
 * @param {string} deviceId - 设备ID
 * @param {Object} params - 命令参数
 * @param {string} [params.intersection_id] - 路口ID（不填则使用设备绑定的第一个路口）
 * @param {string} [params.incident_type='accident'] - 事故类型
 * @param {string} [params.severity='medium'] - 严重程度
 * @param {string} [params.road_id] - 道路ID
 * @param {string} [params.description] - 描述
 * @param {boolean} [params.capture_image=true] - 是否生成示例抓拍图
 * @param {number} [params.priority=7] - 命令优先级
 * @param {number} [params.expired_seconds=300] - 命令过期时间
 * @returns {Promise<Object>}
 */
export function createDemoIncidentDetectionCommand(deviceId, params = {}) {
  return api.post(`/devices/${deviceId}/commands/demo-incident-detection`, params)
}
