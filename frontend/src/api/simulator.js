/**
 * 模拟器管理 API
 */
import api from '@/utils/api'

/**
 * 获取模拟器配置列表
 * @param {Object} params - 查询参数
 * @param {boolean} params.is_active - 是否激活
 * @param {number} params.skip - 跳过记录数
 * @param {number} params.limit - 返回记录数限制
 * @returns {Promise<Array>} 模拟器配置列表
 */
export function getSimulatorConfigs(params = {}) {
  return api.get('/simulator/configs', { params })
}

/**
 * 获取单个模拟器配置详情
 * @param {string} configId - 配置ID
 * @returns {Promise<Object>} 配置详情
 */
export function getSimulatorConfig(configId) {
  return api.get(`/simulator/configs/${configId}`)
}

/**
 * 创建模拟器配置
 * @param {Object} data - 配置数据
 * @returns {Promise<Object>} 创建的配置
 */
export function createSimulatorConfig(data) {
  return api.post('/simulator/configs', data)
}

/**
 * 批量创建模拟器配置
 * @param {Array} configs - 配置数组
 * @returns {Promise<Array>} 创建的配置列表
 */
export function bulkCreateSimulatorConfigs(configs) {
  return api.post('/simulator/configs/bulk', { configs })
}

/**
 * 更新模拟器配置
 * @param {string} configId - 配置ID
 * @param {Object} data - 更新数据
 * @returns {Promise<Object>} 更新后的配置
 */
export function updateSimulatorConfig(configId, data) {
  return api.put(`/simulator/configs/${configId}`, data)
}

/**
 * 删除模拟器配置
 * @param {string} configId - 配置ID
 * @returns {Promise<Object>} 操作结果
 */
export function deleteSimulatorConfig(configId) {
  return api.delete(`/simulator/configs/${configId}`)
}

/**
 * 激活模拟器配置
 * @param {string} configId - 配置ID
 * @returns {Promise<Object>} 操作结果
 */
export function activateSimulatorConfig(configId) {
  return api.post(`/simulator/configs/${configId}/activate`)
}

/**
 * 停用模拟器配置
 * @param {string} configId - 配置ID
 * @returns {Promise<Object>} 操作结果
 */
export function deactivateSimulatorConfig(configId) {
  return api.post(`/simulator/configs/${configId}/deactivate`)
}

/**
 * 获取模拟器状态
 * @returns {Promise<Object>} 模拟器状态
 */
export function getSimulatorStatus() {
  return api.get('/simulator/status')
}

/**
 * 控制模拟器（启动/停止/重启）
 * @param {string} action - 操作 (start/stop/restart)
 * @param {number} intervalSeconds - 执行间隔（秒）
 * @returns {Promise<Object>} 操作结果
 */
export function controlSimulator(action, intervalSeconds = 300) {
  return api.post('/simulator/control', {
    action,
    interval_seconds: intervalSeconds
  })
}

/**
 * 立即触发一次模拟执行
 * @returns {Promise<Object>} 操作结果
 */
export function triggerSimulatorRun() {
  return api.post('/simulator/trigger')
}

/**
 * 重置模拟器统计数据
 * @returns {Promise<Object>} 操作结果
 */
export function resetSimulatorStats() {
  return api.post('/simulator/reset')
}

/**
 * 预览模拟数据
 * @param {string} configId - 配置ID
 * @returns {Promise<Object>} 预览数据
 */
export function previewSimulatorData(configId) {
  return api.get(`/simulator/preview/${configId}`)
}
