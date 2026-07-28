import { createRouter, createWebHistory } from 'vue-router'
import { asyncRoutes } from './asyncRoutes'

export const constantRoutes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    hidden: true,
    meta: { title: '登录' }
  },
  {
    path: '/m/login',
    name: 'MobileLogin',
    component: () => import('@/views/mobile/MobileLogin.vue'),
    hidden: true,
    meta: { title: '移动端登录' }
  },
  {
    path: '/screen',
    name: 'Screen',
    component: () => import('@/views/Screen.vue'),
    meta: { title: '指挥中心', sidebar: true, icon: 'Monitor' }
  },
  {
    path: '/404',
    name: 'NotFound',
    component: () => import('@/views/error-page/404.vue'),
    hidden: true
  },
  {
    path: '/',
    component: () => import('@/views/RootRedirect.vue'),
    hidden: true
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/404',
    hidden: true
  }
]

// 移动端路由
export const mobileRoutes = [
  {
    path: '/m',
    component: () => import('@/views/mobile/MobileLayout.vue'),
    redirect: '/m/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'MobileDashboard',
        component: () => import('@/views/mobile/MobileDashboard.vue'),
        meta: { title: '首页' }
      },
      {
        path: 'monitor',
        name: 'MobileMonitor',
        component: () => import('@/views/mobile/roleViews/MobileTrafficAgent.vue'),
        meta: { title: 'AI Agent' }
      },
      {
        path: 'alerts',
        name: 'MobileAlerts',
        component: () => import('@/views/mobile/MobileAlerts.vue'),
        meta: { title: '告警' }
      },
      {
        path: 'control',
        name: 'MobileControl',
        component: () => import('@/views/mobile/MobileControl.vue'),
        meta: { title: '控制' }
      },
      {
        path: 'settings',
        name: 'MobileSettings',
        component: () => import('@/views/mobile/MobileSettings.vue'),
        meta: { title: '设置' }
      },
      // 角色专属路由
      {
        path: 'coordinator',
        name: 'CoordinatorDashboard',
        component: () => import('@/views/mobile/roleViews/CoordinatorDashboard.vue'),
        meta: { title: '协调员工作台', roles: ['field_coordinator'] }
      },
      {
        path: 'operator',
        name: 'OperatorPanel',
        component: () => import('@/views/mobile/roleViews/OperatorPanel.vue'),
        meta: { title: '操作员面板', roles: ['operator'] }
      },
      {
        path: 'viewer',
        name: 'ViewerReport',
        component: () => import('@/views/mobile/roleViews/ViewerReport.vue'),
        meta: { title: '查看者报告', roles: ['viewer'] }
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes: [...constantRoutes, ...mobileRoutes, ...asyncRoutes]
})

export default router
