import { defineStore } from 'pinia'
import { constantRoutes } from '@/router'
import { asyncRoutes } from '@/router/asyncRoutes'

export { asyncRoutes }

function hasPermission(roles, route) {
  if (route.meta && route.meta.roles) {
    return roles.some(role => route.meta.roles.includes(role))
  }
  return true
}

export function filterAsyncRoutes(routes, roles) {
  const res = []
  routes.forEach(route => {
    const tmp = { ...route }
    if (hasPermission(roles, tmp)) {
      if (tmp.children) {
        tmp.children = filterAsyncRoutes(tmp.children, roles)
      }
      res.push(tmp)
    }
  })
  return res
}

export const usePermissionStore = defineStore('permission', {
  state: () => ({
    routes: [],
    dynamicRoutes: []
  }),

  actions: {
    generateRoutes(roles) {
      return new Promise((resolve) => {
        let accessedRoutes
        if (roles.includes('admin')) {
          accessedRoutes = asyncRoutes || []
        } else {
          accessedRoutes = filterAsyncRoutes(asyncRoutes, roles)
        }
        this.dynamicRoutes = accessedRoutes
        this.routes = [...constantRoutes, ...accessedRoutes]
        resolve(accessedRoutes)
      })
    }
  }
})
