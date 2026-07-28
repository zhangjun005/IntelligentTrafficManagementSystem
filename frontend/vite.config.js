import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

export default defineConfig({
  plugins: [
    vue()
  ],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src')
    }
  },
  build: {
    // 只构建现代浏览器版本，显著减少编译代码量和内存占用
    target: 'es2020',
    cssTarget: 'chrome90',
    // 禁用 legacy 插件，避免生成双套代码
    rollupOptions: {
      output: {
        // 手动分块，优化加载
        manualChunks: {
          'echarts': ['echarts'],
          'element-plus': ['element-plus'],
          'video': ['hls.js', 'flv.js']
        }
      }
    },
    // 关闭 sourcemap 减少内存
    sourcemap: false,
    // 减小 chunk 大小警告阈值
    chunkSizeWarningLimit: 2000
  },
  // 生产构建时增加 Node.js 内存限制
  optimizeDeps: {
    include: ['vue', 'vue-router', 'pinia', 'echarts', 'element-plus']
  },
  // 开发服务器配置
  server: {
    port: 3000,
    host: '0.0.0.0',
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true
      },
      '/hls': {
        target: 'http://localhost:8000',
        changeOrigin: true
      },
      '/static-media': {
        target: 'http://localhost:8000',
        changeOrigin: true
      },
      '/live-hls': {
        target: 'http://localhost:8890',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/live-hls/, ''),
        configure: (proxy) => {
          proxy.on('proxyRes', (proxyRes) => {
            const location = proxyRes.headers.location
            if (typeof location === 'string' && location.startsWith('/')) {
              proxyRes.headers.location = `/live-hls${location}`
            }
          })
        }
      },
      '/webrtc': {
        target: 'http://localhost:8889',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/webrtc/, ''),
        configure: (proxy) => {
          proxy.on('proxyRes', (proxyRes) => {
            const location = proxyRes.headers.location
            if (typeof location === 'string' && location.startsWith('/')) {
              proxyRes.headers.location = `/webrtc${location}`
            }
          })
        }
      },
      '/ws': {
        target: 'ws://localhost:9999',
        ws: true,
        changeOrigin: true
      }
    }
  }
})
