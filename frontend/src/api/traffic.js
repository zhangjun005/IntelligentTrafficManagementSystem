/**
 * 车流数据统计 API
 */
import api from '@/utils/api'

/**
 * 获取车流数据列表
 * @param {Object} params - 查询参数
 * @param {string} params.intersection_id - 路口ID筛选
 * @param {string} params.camera_id - 摄像头ID筛选
 * @param {number} params.skip - 跳过记录数
 * @param {number} params.limit - 返回记录数限制
 * @returns {Promise<Array>} 车流数据列表
 */
export function getTrafficFlows(params = {}) {
  return api.get('/traffic/flow', { params })
}

/**
 * 获取最近的车流数据
 * @param {string} intersectionId - 路口ID
 * @param {number} hours - 最近几小时（默认24）
 * @returns {Promise<Array>} 最近的车流数据列表
 */
export function getRecentTrafficFlow(intersectionId, hours = 24) {
  return api.get('/traffic/flow/recent', {
    params: { intersection_id: intersectionId, hours }
  })
}

/**
 * 获取所有路口最近的车流数据（批量接口，一次获取）
 * @param {number} hours - 最近几小时（默认24）
 * @param {string} intersectionId - 可选，筛选特定路口ID
 * @returns {Promise<Array>} 所有路口的车流数据列表
 */
export function getAllRecentTrafficFlow(hours = 24, intersectionId = null) {
  return api.get('/traffic/flow/recent-all', {
    params: { hours, intersection_id: intersectionId }
  })
}

/**
 * 获取路口列表
 * @param {Object} params - 查询参数
 * @param {string} params.intersection_type - 路口类型筛选
 * @param {number} params.skip - 跳过记录数
 * @param {number} params.limit - 返回记录数限制
 * @returns {Promise<Array>} 路口列表
 */
export function getIntersections(params = {}) {
  return api.get('/intersections/', { params })
}

/**
 * 获取模拟器配置列表
 * @param {Object} params - 查询参数
 * @param {boolean} params.is_active - 是否激活
 * @returns {Promise<Array>} 模拟器配置列表
 */
export function getSimulatorConfigs(params = {}) {
  return api.get('/simulator/configs', { params })
}

// ==================== 优化后的聚合 API ====================

/**
 * 获取聚合后的车流统计数据（优化版）
 * 直接返回统计结果，避免返回全量原始数据
 * @param {Object} params - 查询参数
 * @param {string} params.intersection_id - 路口ID筛选（可选）
 * @param {number} params.hours - 查询时间范围（小时），与 start_time/end_time 互斥
 * @param {string} params.start_time - 查询开始时间（ISO 8601格式，如 2024-01-01T00:00:00），与 hours 互斥
 * @param {string} params.end_time - 查询结束时间（ISO 8601格式，如 2024-01-15T23:59:59），与 hours 互斥
 * @param {string} params.group_by - 分组方式: hour/day/hour_of_day
 * @param {boolean} params.use_cache - 是否使用缓存（默认true）
 * @param {boolean} params.fill_gaps - 是否对recent_data补全缺失窗口（默认false）
 * @param {boolean} params.fill_gaps_timeseries - 是否对time_series补全缺失时间点（默认false）
 * @returns {Promise<Object>} 聚合统计数据
 */
export function getAggregatedTrafficStats(params = {}) {
  return api.get('/traffic/flow/aggregated', {
    params: {
      intersection_id: params.intersection_id || null,
      hours: params.hours || null,
      start_time: params.start_time || null,
      end_time: params.end_time || null,
      group_by: params.group_by || 'hour',
      use_cache: params.use_cache !== false,
      fill_gaps: params.fill_gaps || false,
      fill_gaps_timeseries: params.fill_gaps_timeseries || false
    }
  })
}

// ==================== 预测相关 API ====================

/**
 * 获取指定路口的"历史+预测"统一时间轴（推荐用于前端图表）
 *
 * 设计：以"当前时间"为锚点，前后各看一段时间；超出 max_points 自动降采样。
 * 默认 past_hours=2, future_hours=0.5（共 24 个历史点 + 6 个预测点 = 30 个点）。
 *
 * 返回结构：
 * {
 *   intersection_id: string,
 *   anchor_time: string,            // ISO UTC，5 分钟对齐
 *   window_start: string,           // ISO UTC
 *   window_end: string,             // ISO UTC
 *   history: [{ timestamp, actual_flow, avg_speed, congestion_level, is_filled, fill_method, is_aggregated }],
 *   predictions: [{ timestamp, predicted_flow, congestion_level, is_default, prediction_type }],
 *   metadata: {
 *     history_count, history_filled_count, history_aggregated,
 *     prediction_type, prediction_count, alerts, from_cache, params
 *   }
 * }
 *
 * @param {string} intersectionId - 路口ID（必填）
 * @param {Object} [opts]
 * @param {number} [opts.pastHours=2] - 当前时间往回看多少小时（历史窗口）
 * @param {number} [opts.futureHours=0.5] - 当前时间往后看多少小时（预测窗口，每 5 分钟一期）
 * @param {number} [opts.maxPoints=60] - 历史最大点数，超过则按平均降采样
 * @param {boolean} [opts.fillGaps=true] - 是否补全历史缺失的5分钟窗口
 * @param {boolean} [opts.useCache=true] - 是否使用 30s 服务端缓存（仅历史部分）
 * @returns {Promise<Object>}
 */
export function getTrafficTimeline(intersectionId, opts = {}) {
  const {
    pastHours = 2,
    futureHours = 0.5,
    maxPoints = 60,
    fillGaps = true,
    useCache = true,
  } = opts
  return api.get('/traffic/timeline', {
    params: {
      intersection_id: intersectionId,
      past_hours: pastHours,
      future_hours: futureHours,
      max_points: maxPoints,
      fill_gaps: fillGaps,
      use_cache: useCache,
    },
  })
}

/**
 * 获取车流预测
 * @param {string} intersectionId - 路口ID
 * @param {number} periods - 预测周期数（默认6）
 * @param {boolean} useFallback - 数据不足时是否使用回退策略
 * @returns {Promise<Object>} 预测结果
 */
export function getTrafficForecast(intersectionId, periods = 6, useFallback = true) {
  return api.post('/predict/forecast', {
    intersection_id: intersectionId,
    periods: periods,
    use_fallback: useFallback
  })
}

/**
 * 获取 FlowBuffer 缓存窗口状态 (MQTT 路线)
 * @param {string} intersectionId - 路口ID（可选，不指定则获取全局状态）
 * @returns {Promise<Object>} 缓存窗口状态
 */
export function getFlowBufferStatus(intersectionId = null) {
  return api.get('/traffic/flow/buffer-status', {
    params: intersectionId ? { intersection_id: intersectionId } : {}
  })
}

/**
 * 获取路口 HTTP 缓存状态
 * 通过路口ID查找关联的设备，然后查询该设备的缓存状态
 * @param {string} intersectionId - 路口ID
 * @returns {Promise<Object>} 路口缓存状态
 */
export function getIntersectionBufferStatus(intersectionId) {
  return api.get('/flow/intersection-buffer-status', {
    params: { intersection_id: intersectionId }
  })
}

/**
 * 获取指定设备的缓存队列原始条目
 * @param {string} deviceId - 设备ID
 * @returns {Promise<Object>} 队列详情
 */
export function getDeviceQueue(deviceId) {
  return api.get(`/flow/${encodeURIComponent(deviceId)}/queue`)
}

/**
 * 获取最近上传的车牌记录
 * @param {Object} params - 查询参数
 * @param {string} params.intersection_id - 路口ID筛选
 * @param {number} params.minutes - 最近多少分钟
 * @param {number} params.limit - 返回数量
 * @returns {Promise<Object>} 车牌列表
 */
export function getRecentPlates(params = {}) {
  return api.get('/plates/recent', { params })
}

/**
 * 训练预测模型
 * @param {string} intersectionId - 路口ID
 * @param {number} days - 训练数据天数
 * @returns {Promise<Object>} 训练结果
 */
export function trainPredictionModel(intersectionId, days = 7) {
  const payload = {
    intersection_id: intersectionId,
    days: days
  }
  console.log('trainPredictionModel payload:', payload)
  return api.post('/predict/train', payload)
}

/**
 * 训练全局预测模型
 * @param {number} days - 训练数据天数
 * @returns {Promise<Object>} 训练结果
 */
export function trainGlobalPredictionModel(days = 7) {
  return api.post('/predict/train-global', {
    days: days
  })
}

/**
 * 获取预测器状态
 * @param {string} intersectionId - 路口ID（可选）
 * @returns {Promise<Object>} 预测器状态
 */
export function getPredictorStatus(intersectionId = null) {
  return api.get('/predict/status', {
    params: intersectionId ? { intersection_id: intersectionId } : {}
  })
}

/**
 * 获取预测调度器状态
 * @returns {Promise<Object>} 调度器状态
 */
export function getSchedulerStatus() {
  return api.get('/predict/scheduler/status')
}

/**
 * 手动触发单个路口模型训练
 * @param {string} intersectionId - 路口ID
 * @param {number} days - 训练数据天数
 * @returns {Promise<Object>} 训练结果
 */
export function triggerTraining(intersectionId, days = 3) {
  return api.post('/predict/scheduler/trigger-training', {
    intersection_id: intersectionId,
    days: days
  })
}

/**
 * 手动触发所有路口模型训练
 * @returns {Promise<Object>} 触发结果
 */
export function triggerAllTraining() {
  return api.post('/predict/scheduler/trigger-all-training')
}

/**
 * 获取训练任务状态
 * @returns {Promise<Object>} 训练状态
 */
export function getTrainingStatus() {
  return api.get('/predict/scheduler/training-status').then(res => {
    // 确保返回的数据是有效数字
    if (res && typeof res === 'object') {
      return {
        ...res,
        progress: Number(res.progress) || 0,
        total: Number(res.total) || 0,
        trained: Number(res.trained) || 0,
        failed: Number(res.failed) || 0,
      }
    }
    return res
  })
}

/**
 * 获取预测准确度统计
 * @param {Object} params - 查询参数
 * @param {string} params.intersection_id - 路口ID（可选）
 * @param {number} params.hours - 统计时间范围（小时，默认24）
 * @returns {Promise<Object>} 预测准确度统计
 */
export function getPredictionAccuracy(params = {}) {
  return api.get('/predict/accuracy', {
    params: {
      intersection_id: params.intersection_id || null,
      hours: params.hours || 24
    }
  })
}

/**
 * 获取预警分析与疏导建议
 * @param {Object} params - 查询参数
 * @param {string} params.intersection_id - 路口ID（可选）
 * @param {number} params.hours - 分析时间范围（小时，默认1）
 * @returns {Promise<Object>} 预警分析结果
 */
export function getAlertAnalysis(params = {}) {
  return api.get('/predict/alerts/analysis', {
    params: {
      intersection_id: params.intersection_id || null,
      hours: params.hours || 1
    }
  })
}
