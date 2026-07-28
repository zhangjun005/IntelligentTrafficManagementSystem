import axios from 'axios'

const service = axios.create({
  baseURL: '/api/v1',
  timeout: 30000
})

// ==================== 请求缓存 ====================
// 暂时禁用缓存以避免问题
const requestCache = new Map() // 存储请求缓存
const CACHE_ENABLED = false // 临时禁用缓存

// 生成请求唯一标识
const generateRequestKey = (config) => {
  const { method, url, params, data } = config
  return `${method}:${url}:${JSON.stringify(params || {})}:${JSON.stringify(data || {})}`
}

// 缓存配置
const CACHE_TTL = 5 * 60 * 1000 // 缓存有效期：5分钟
const MAX_CACHE_SIZE = 100 // 最大缓存条目数

// 清理过期缓存
const cleanExpiredCache = () => {
  if (!CACHE_ENABLED) return
  const now = Date.now()
  for (const [key, value] of requestCache.entries()) {
    if (now - value.timestamp > CACHE_TTL) {
      requestCache.delete(key)
    }
  }
  // 限制缓存大小
  if (requestCache.size > MAX_CACHE_SIZE) {
    const oldestKeys = Array.from(requestCache.keys()).slice(0, requestCache.size - MAX_CACHE_SIZE)
    oldestKeys.forEach(key => requestCache.delete(key))
  }
}

// Request interceptor
service.interceptors.request.use(
  config => {
    const token = localStorage.getItem('access_token')
    if (token) {
      config.headers['Authorization'] = 'Bearer ' + token
    }

    // 暂时禁用缓存，直接发送请求
    return config
  },
  error => {
    console.log(error)
    return Promise.reject(error)
  }
)

// Response interceptor
service.interceptors.response.use(
  response => {
    const res = response.data

    // If there is a 'code' field, check it; otherwise treat as success (backwards compatibility)
    if (res.code !== undefined && res.code !== 20000) {
      console.error('[API Error]', res.message || 'Error')
      return Promise.reject(new Error(res.message || 'Error'))
    }
    return res
  },
  error => {
    console.error('err' + error)
    let { message } = error
    if (message === 'Network Error') {
      message = 'Network connection failed. Please check your network.'
    } else if (message.includes('timeout')) {
      message = 'Request timed out. Please try again.'
    }
    // 422 通常是请求体验证失败，打印详情方便调试
    if (error.response?.status === 422) {
      console.error('[422 Validation Error]', error.response?.data)
    }
    if (window.__ELEMENT_PLUS__) {
       // Optional: Show global notification
    }
    return Promise.reject(error)
  }
)

// 导出清除缓存的方法
export const clearApiCache = () => {
  requestCache.clear()
}

export default service
