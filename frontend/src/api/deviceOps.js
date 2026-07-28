/**
 * 设备运维 API
 */
import api from '@/utils/api'

/**
 * 获取设备健康报告
 * @param {Object} params - 查询参数
 * @param {number} params.skip - 跳过数量
 * @param {number} params.limit - 返回数量
 * @param {string} params.status - 状态筛选
 * @returns {Promise<Object>} 健康报告
 */
export function getDeviceHealthReport(params = {}) {
  return api.get('/device-ops/health', { params })
}

/**
 * 获取设备运维状态
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} 设备运维状态
 */
export function getDeviceOpsStatus(deviceId) {
  return api.get(`/device-ops/${deviceId}/status`)
}

/**
 * 获取设备健康评分
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} 健康评分
 */
export function getDeviceHealth(deviceId) {
  return api.get(`/device-ops/${deviceId}/health`)
}

/**
 * 获取可用运维操作列表
 * @returns {Promise<Array>} 操作列表
 */
export function getAvailableOperations() {
  return api.get('/device-ops/operations')
}

/**
 * 执行运维操作
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 操作数据
 * @param {string} data.operation - 操作类型
 * @param {Object} data.params - 操作参数
 * @returns {Promise<Object>} 操作响应
 */
export function operateDevice(deviceId, data) {
  return api.post(`/device-ops/${deviceId}/operate`, data)
}

/**
 * 获取设备运维任务列表
 * @param {string} deviceId - 设备ID
 * @param {number} limit - 返回数量
 * @returns {Promise<Array>} 任务列表
 */
export function getDeviceOperationTasks(deviceId, limit = 10) {
  return api.get(`/device-ops/${deviceId}/operations/tasks`, { params: { limit } })
}

/**
 * 获取运维任务状态
 * @param {string} taskId - 任务ID
 * @returns {Promise<Object>} 任务状态
 */
export function getTaskStatus(taskId) {
  return api.get(`/device-ops/tasks/${taskId}`)
}

/**
 * 获取设备日志
 * @param {string} deviceId - 设备ID
 * @param {Object} params - 查询参数
 * @returns {Promise<Object>} 日志响应
 */
export function getDeviceLogs(deviceId, params = {}) {
  return api.get(`/device-ops/${deviceId}/logs`, { params })
}

/**
 * 批量执行运维操作
 * @param {Object} data - 批量操作数据
 * @param {Array<string>} data.device_ids - 设备ID列表
 * @param {string} data.operation - 操作类型
 * @param {Object} data.params - 操作参数
 * @returns {Promise<Object>} 批量操作响应
 */
export function batchOperateDevices(data) {
  return api.post('/device-ops/operations/batch', data)
}

/**
 * 获取固件版本列表
 * @returns {Promise<Array>} 固件版本列表
 */
export function getFirmwareVersions() {
  return api.get('/device-ops/firmware/versions')
}

/**
 * 升级设备固件
 * @param {string} deviceId - 设备ID
 * @param {Object} data - 升级数据
 * @returns {Promise<Object>} 升级响应
 */
export function upgradeDevice(deviceId, data) {
  return api.post(`/device-ops/${deviceId}/upgrade`, data)
}
