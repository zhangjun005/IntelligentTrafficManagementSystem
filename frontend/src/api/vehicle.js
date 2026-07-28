/**
 * 车辆管理 API
 */
import api from '@/utils/api'

/**
 * 车辆列表 + 最近抓拍图 + 路口过滤（增强版）
 * @param {Object} params
 * @param {number} [params.skip=0]
 * @param {number} [params.limit=20]
 * @param {string} [params.search] - 车牌号/车主模糊
 * @param {string} [params.vehicle_type] - 车辆类型
 * @param {boolean} [params.is_dangerous]
 * @param {string} [params.intersection_id] - 路口过滤（最近 hours 小时内出现过）
 * @param {number} [params.hours=72] - 路口过滤时间窗口
 * @param {string} [params.sort_by]
 * @param {string} [params.sort_order]
 * @returns {Promise<{items: any[], total: number, page: number, page_size: number, pages: number, intersection_id: string|null}>}
 */
export function getVehiclesWithImages(params = {}) {
  return api.get('/vehicles/with-images', { params })
}
