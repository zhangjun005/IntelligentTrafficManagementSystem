import AMapLoader from '@amap/amap-jsapi-loader'

// 配置安全密钥
window._AMapSecurityConfig = {
  securityJsCode: 'c3308bbc4f6d89b76359cf2690dfd83f',
}

export default function loadAMap() {
  return AMapLoader.load({
    key: 'fa65175f4cb1d55542d0477a5da56d2b', // 申请好的Web端开发者Key
    version: '2.0', // 指定要加载的 JSAPI 的版本
    plugins: ['AMap.GeometryUtil', 'AMap.ElasticMarker'], // 需要使用的的插件列表
  })
}
