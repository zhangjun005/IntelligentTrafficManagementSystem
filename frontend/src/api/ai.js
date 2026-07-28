import request from '@/utils/api'

export function aiQuery(query, intersectionId = null) {
  return request({
    url: '/ai/query',
    method: 'post',
    timeout: 60000,  // 60秒超时
    data: {
      query,
      intersection_id: intersectionId
    }
  })
}

export function generateReport(reportType, params = {}) {
  return request({
    url: '/ai/report',
    method: 'post',
    timeout: 120000,  // 120秒超时
    data: {
      report_type: reportType,
      intersection_id: params.intersectionId || null,
      start_date: params.startDate || null,
      end_date: params.endDate || null,
      include_forecast: params.includeForecast !== false
    }
  })
}

export function getAISettings() {
  return request({
    url: '/ai/settings',
    method: 'get'
  })
}

export function aiSpeech(text) {
  return request({
    url: '/ai/speech',
    method: 'post',
    timeout: 60000,
    responseType: 'blob',
    data: { text }
  })
}

export function aiVision(image, prompt) {
  const data = new FormData()
  data.append('image', image)
  data.append('prompt', prompt || '请分析这张交通现场图片')
  return request({
    url: '/ai/vision',
    method: 'post',
    timeout: 120000,
    data
  })
}
