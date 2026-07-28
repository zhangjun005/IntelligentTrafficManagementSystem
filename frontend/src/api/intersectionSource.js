/**
 * 路口数据来源管理 API
 */
import api from '@/utils/api'

/**
 * 获取路口数据来源列表
 * @param {Object} params - 查询参数
 * @param {string} params.source_type - 数据来源类型筛选 (real | simulation)
 * @param {boolean} params.is_active - 是否启用筛选
 * @param {number} params.skip - 跳过记录数
 * @param {number} params.limit - 返回记录数限制
 * @returns {Promise<Array>} 路口数据来源列表
 */
export function getIntersectionSources(params = {}) {
  return api.get('/intersection-sources/', { params })
}

/**
 * 获取路口数据来源统计摘要
 * @returns {Promise<Object>} 统计数据
 */
export function getIntersectionSourceSummary() {
  return api.get('/intersection-sources/summary')
}

/**
 * 获取指定路口的数据来源详情
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 路口数据来源详情
 */
export function getIntersectionSource(intersectionId) {
  return api.get(`/intersection-sources/${intersectionId}`)
}

/**
 * 创建路口数据来源配置
 * @param {Object} data - 配置数据
 * @param {string} data.intersection_id - 路口ID
 * @param {string} data.data_source_type - 数据来源类型 (real | simulation)
 * @param {string} data.device_id - 设备ID（可选）
 * @param {string} data.notes - 备注（可选）
 * @param {boolean} data.is_active - 是否启用
 * @returns {Promise<Object>} 创建的配置
 */
export function createIntersectionSource(data) {
  return api.post('/intersection-sources/', data)
}

/**
 * 更新路口数据来源配置
 * @param {string} intersectionId - 路口ID
 * @param {Object} data - 更新数据
 * @returns {Promise<Object>} 更新后的配置
 */
export function updateIntersectionSource(intersectionId, data) {
  return api.put(`/intersection-sources/${intersectionId}`, data)
}

/**
 * 快速更新路口的数据来源类型
 * @param {string} intersectionId - 路口ID
 * @param {string} sourceType - 数据来源类型 (real | simulation)
 * @returns {Promise<Object>} 操作结果
 */
export function updateSourceType(intersectionId, sourceType) {
  return api.put(`/intersection-sources/${intersectionId}/type`, null, {
    params: { source_type: sourceType }
  })
}

/**
 * 绑定设备到路口
 * @param {string} intersectionId - 路口ID
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} 操作结果
 */
export function bindDevice(intersectionId, deviceId) {
  return api.put(`/intersection-sources/${intersectionId}/bind-device`, null, {
    params: { device_id: deviceId }
  })
}

/**
 * 解除设备绑定
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 操作结果
 */
export function unbindDevice(intersectionId) {
  return api.delete(`/intersection-sources/${intersectionId}/bind-device`)
}

/**
 * 删除路口数据来源配置
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 操作结果
 */
export function deleteIntersectionSource(intersectionId) {
  return api.delete(`/intersection-sources/${intersectionId}`)
}

/**
 * 按类型获取路口列表
 * @param {string} sourceType - 数据来源类型 (real | simulation)
 * @returns {Promise<Object>} 路口列表及统计
 */
export function getIntersectionsByType(sourceType) {
  return api.get('/intersection-sources/type/list', {
    params: { source_type: sourceType }
  })
}
