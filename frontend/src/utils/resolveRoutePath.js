import { isExternal } from './validate'

/**
 * Resolve router path
 * @param {string} routePath
 * @param {string} basePath
 * @returns {string}
 */
export function resolvePath(routePath, basePath = '') {
  if (isExternal(routePath)) {
    return routePath
  }
  if (isExternal(basePath)) {
    return basePath
  }
  
  // Browser-compatible path joining
  if (!routePath) return basePath
  if (!basePath) return routePath
  
  const base = basePath.replace(/\/$/, '')
  const route = routePath.replace(/^\//, '')
  
  return `${base}/${route}`
}

/**
 * Check if route is external
 * @param {string} routePath
 * @returns {boolean}
 */
export function isExternal(routePath) {
  return /^(https?:|mailto:|tel:)/.test(routePath)
}
