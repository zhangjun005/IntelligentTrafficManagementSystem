import NProgress from 'nprogress'
import 'nprogress/nprogress.css'
import { isMobile } from '@/utils/device'

NProgress.configure({ showSpinner: false })

// 白名单：不需要登录即可访问的路由
const whiteList = ['/login', '/m/login', '/404', '/screen']

// 根据设备类型获取登录页面路径
function getLoginPath() {
  return isMobile() ? '/m/login' : '/login'
}

// 根据设备类型获取登录后的重定向路径
function getRedirectPath() {
  return isMobile() ? '/m/dashboard' : '/admin/dashboard'
}

export function setupPermissionGuard(routerInstance) {
  routerInstance.beforeEach(async (to, from) => {
    NProgress.start()
    document.title = to.meta.title ? `${to.meta.title} - 智能交通` : '智能交通管理系统'

    const hasToken = localStorage.getItem('access_token')

    // 初始化用户信息和权限
    if (hasToken) {
      const { useUserStore } = await import('@/stores/user')
      const userStore = useUserStore()
      try {
        const { usePermissionStore } = await import('@/stores/permission')
        const permissionStore = usePermissionStore()
        
        // 每次导航时都检查路由是否已生成
        if (permissionStore.routes.length === 0) {
          let roles = userStore.roles
          if (!roles || roles.length === 0) {
            roles = await userStore.getInfo()
          }
          if (roles) {
            await permissionStore.generateRoutes(roles)
          }
        }
      } catch (error) {
        console.error('Permission guard init error:', error)
        if (error?.response?.status === 401 || error?.response?.status === 403) {
          await userStore.resetToken()
          if (whiteList.includes(to.path)) return true
          return {
            path: getLoginPath(),
            query: { redirect: to.fullPath },
            replace: true
          }
        }
      }
    }

    // 如果访问登录页且已登录，跳转到首页
    if (hasToken && (to.path === '/login' || to.path === '/m/login')) {
      return { path: getRedirectPath(), replace: true }
    }
    
    // 如果访问白名单页面，直接通过
    if (whiteList.indexOf(to.path) !== -1) {
      return true
    }

    // 如果未登录，跳转到登录页
    if (!hasToken) {
      // 如果是移动端页面，跳转到移动端登录页
      if (to.path.startsWith('/m/')) {
        return { path: `/m/login?redirect=${to.path}`, replace: true }
      }
      return { path: `/login?redirect=${to.path}`, replace: true }
    }

    // 其他情况，允许访问
    return true
  })

  routerInstance.afterEach(() => {
    NProgress.done()
  })
}
