/**
 * 设备检测工具函数
 */

/**
 * 检测是否为移动设备
 * @returns {boolean}
 */
export function isMobile() {
  return /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent)
}

/**
 * 检测是否为 iOS 设备
 * @returns {boolean}
 */
export function isIOS() {
  return /iPhone|iPad|iPod/i.test(navigator.userAgent)
}

/**
 * 检测是否为 Android 设备
 * @returns {boolean}
 */
export function isAndroid() {
  return /Android/i.test(navigator.userAgent)
}

/**
 * 获取设备类型
 * @returns {'ios' | 'android' | 'desktop'}
 */
export function getDeviceType() {
  const ua = navigator.userAgent
  if (/(iPhone|iPad|iPod|iOS)/i.test(ua)) return 'ios'
  if (/Android/i.test(ua)) return 'android'
  return 'desktop'
}

/**
 * 获取浏览器信息
 * @returns {object}
 */
export function getBrowserInfo() {
  const ua = navigator.userAgent
  const isChrome = /Chrome/i.test(ua)
  const isSafari = /Safari/i.test(ua) && !isChrome
  const isFirefox = /Firefox/i.test(ua)
  const isEdge = /Edg/i.test(ua)
  
  return {
    isChrome,
    isSafari,
    isFirefox,
    isEdge,
    userAgent: ua
  }
}
