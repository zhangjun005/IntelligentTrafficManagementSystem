/**
 * 信号控制和事故管理 API
 */
import api from '@/utils/api'

// ==================== 事故管理 API ====================

/**
 * 创建事故记录
 * @param {Object} data - 事故数据
 * @returns {Promise<Object>} 创建的事故记录
 */
export function createIncident(data) {
  return api.post('/incidents/', data)
}

/**
 * 获取活跃事故列表
 * @param {string} intersectionId - 路口ID（可选）
 * @returns {Promise<Array>} 活跃事故列表
 */
export function getActiveIncidents(intersectionId = null) {
  return api.get('/incidents/active', {
    params: intersectionId ? { intersection_id: intersectionId } : {}
  })
}

/**
 * 获取事故详情
 * @param {string} incidentId - 事故ID
 * @returns {Promise<Object>} 事故详情
 */
export function getIncident(incidentId) {
  return api.get(`/incidents/${incidentId}`)
}

/**
 * 解决事故
 * @param {string} incidentId - 事故ID
 * @param {string} notes - 解决备注（可选）
 * @returns {Promise<Object>} 解决结果
 */
export function resolveIncident(incidentId, notes = null) {
  return api.patch(`/incidents/${incidentId}/resolve`, { notes })
}

/**
 * 更新事故状态
 * @param {string} incidentId - 事故ID
 * @param {string} status - 新状态 (active, acknowledged, resolving, resolved)
 * @returns {Promise<Object>} 更新结果
 */
export function updateIncidentStatus(incidentId, status) {
  return api.patch(`/incidents/${incidentId}/status?status=${status}`)
}

// ==================== 信号控制 API ====================

/**
 * 信号方向枚举（开发板内部约定）
 * 后端透传，开发板固件转换为 STM32 接口参数
 */
export const SIGNAL_DIRECTIONS = Object.freeze({
  EAST: 0,  // 0=东（东西向, 主路方向）
  WEST: 1,  // 1=西
  SOUTH: 2, // 2=南
  NORTH: 3, // 3=北
})
export const SIGNAL_DIRECTION_LABELS = ['东', '西', '南', '北']

/**
 * 信号动作枚举 (8 态)
 * 0=保持(默认) 1=延长绿灯 2=强制红灯 3=强制绿灯 4=强制黄灯 5=黄闪 6=全红 7=关灯
 * 后端只校验范围不解释含义；UI 上按下表显示
 */
export const ADJUST_SIGNAL = Object.freeze({
  KEEP_CURRENT: 0,
  EXTEND_GREEN: 1,
  FORCE_RED: 2,
  FORCE_GREEN: 3,
  FORCE_YELLOW: 4,
  FLASH_YELLOW: 5,
  ALL_RED: 6,
  LIGHTS_OFF: 7,
})
export const ADJUST_SIGNAL_LABELS = [
  '保持当前',   // 0
  '延长绿灯',   // 1
  '强制红灯',   // 2
  '强制绿灯',   // 3
  '强制黄灯',   // 4
  '黄闪',       // 5
  '全红清场',   // 6
  '关闭维护',   // 7
]

/**
 * 发送信号指令
 * @param {Object} data - 信号指令数据
 * @param {string} data.intersection_id - 路口ID
 * @param {number} [data.road_id=0] - 方向 0=东 1=西 2=南 3=北 (开发板内部约定)
 * @param {number} [data.adjust_signal=0] - 动作 0-7 (含义见 ADJUST_SIGNAL)
 * @param {string} [data.congestion_reason] - 原因
 * @param {string} [data.source='manual'] - 来源
 * @param {number} [data.priority=5] - 优先级 (1-10)
 * @param {number} [data.valid_seconds=300] - 有效期秒数
 * @returns {Promise<Object>} 发送结果
 */
export function sendSignalCommand(data) {
  return api.post('/signal/send', {
    intersection_id: data.intersection_id,
    road_id: data.road_id ?? 0,
    adjust_signal: data.adjust_signal ?? 0,
    congestion_reason: data.congestion_reason || data.reason || data.source,
    source: data.source || 'manual',
    priority: data.priority || 5,
    valid_seconds: data.valid_seconds || 300
  })
}

/**
 * 获取信号决策建议
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 信号决策建议，包含 decisions 数组
 */
export function getSignalDecisions(intersectionId) {
  return api.get(`/signal/decisions/${intersectionId}`)
}

/**
 * 获取信号指令历史
 * @param {string} intersectionId - 路口ID
 * @param {number} skip - 跳过记录数
 * @param {number} limit - 返回记录数限制
 * @returns {Promise<Array>} 信号指令历史
 */
export function getSignalCommands(intersectionId, skip = 0, limit = 50) {
  return api.get('/signal/commands', {
    params: { intersection_id: intersectionId, skip, limit }
  })
}

/**
 * 获取信号控制配置
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 信号控制配置
 */
export function getSignalConfig(intersectionId) {
  return api.get(`/signal/config/${intersectionId}`)
}

/**
 * 创建/更新信号控制配置
 * @param {Object} data - 配置数据
 * @returns {Promise<Object>} 配置结果
 */
export function createOrUpdateSignalConfig(data) {
  return api.post('/signal/config', data)
}

/**
 * 更新信号控制配置
 * @param {string} intersectionId - 路口ID
 * @param {Object} data - 更新数据
 * @returns {Promise<Object>} 更新结果
 */
export function updateSignalConfig(intersectionId, data) {
  return api.patch(`/signal/config/${intersectionId}`, data)
}

/**
 * 获取设备状态
 * @returns {Promise<Object>} 设备状态 {status, mode, ...}
 */
export function getDeviceStatus(intersectionId = null) {
  return api.get('/signal/device-status', {
    params: intersectionId ? { intersection_id: intersectionId } : {}
  })
}

// ==================== 事故图片 API ====================

/**
 * 获取事故关联的图片列表
 * @param {string} incidentId - 事故ID
 * @returns {Promise<Array>} 图片列表
 */
export function getIncidentImages(incidentId) {
  return api.get('/incidents/images', {
    params: { incident_id: incidentId }
  })
}

/**
 * 上传事故图片
 * @param {string} incidentId - 事故ID
 * @param {File} file - 图片文件
 * @param {string} [cameraId] - 摄像头ID
 * @returns {Promise<Object>} 上传结果
 */
export function uploadIncidentImage(incidentId, file, cameraId = null) {
  const formData = new FormData()
  formData.append('file', file)
  if (incidentId) {
    formData.append('incident_id', incidentId)
  }
  if (cameraId) {
    formData.append('camera_id', cameraId)
  }
  return api.post('/device-data/image-upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

// ==================== 语音播报 API ====================

/**
 * 发送语音播报
 * @param {Object} data - 播报数据
 * @param {string} data.intersection_id - 路口ID
 * @param {string} data.text - 播报文本
 * @param {number} [data.volume] - 音量 (0-100)
 * @param {number} [data.repeat] - 重复次数
 * @returns {Promise<Object>} 发送结果
 */
export function sendBroadcast(data) {
  return api.post('/broadcast/send', {
    intersection_id: data.intersection_id,
    text: data.text,
    volume: data.volume || 80,
    repeat: data.repeat || 1
  })
}

/**
 * 获取播报历史记录
 * @param {string} intersectionId - 路口ID
 * @param {number} skip - 跳过记录数
 * @param {number} limit - 返回记录数限制
 * @returns {Promise<Array>} 播报历史列表
 */
export function getBroadcastHistory(intersectionId, skip = 0, limit = 50) {
  return api.get('/broadcast/history', {
    params: { intersection_id: intersectionId, skip, limit }
  })
}

/**
 * 获取播报记录状态
 * @param {string} recordId - 播报记录ID
 * @returns {Promise<Object>} 播报记录详情
 */
export function getBroadcastStatus(recordId) {
  return api.get(`/broadcast/status/${recordId}`)
}

// ==================== 设备数据 API（开发板上报） ====================

/**
 * 设备流量上报
 * @param {Object} data - 流量数据
 * @param {string} data.device_id - 设备ID
 * @param {string} data.intersection_id - 路口ID
 * @param {string} [data.camera_id] - 摄像头ID
 * @param {Object} data.detection_data - 检测数据
 * @param {number} data.detection_data.total_count - 总车流量
 * @param {number} data.detection_data.avg_speed - 平均速度
 * @param {number} data.detection_data.congestion_level - 拥堵等级 (0-1)
 * @param {Object} data.detection_data.vehicle_types - 车型分布
 * @param {Object} [data.detection_data.per_road] - 各道路流量
 * @returns {Promise<Object>} 上报结果
 */
export function deviceFlowUpdate(data) {
  return api.post('/device/flow-update', data)
}

/**
 * 设备事故报警
 * @param {Object} data - 报警数据
 * @param {string} data.device_id - 设备ID
 * @param {string} data.intersection_id - 路口ID
 * @param {string} [data.road_id] - 道路ID
 * @param {string} data.incident_type - 事故类型
 * @param {string} [data.severity] - 严重程度
 * @returns {Promise<Object>} 处理结果
 */
export function deviceIncidentAlert(data) {
  return api.post('/device/incident-alert', data)
}

/**
 * 设备健康检查
 * @returns {Promise<Object>} 健康状态
 */
export function deviceHealthCheck() {
  return api.get('/device/health')
}
