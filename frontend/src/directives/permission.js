import { useUserStore } from '@/stores/user'

export function hasPermission(roles, route) {
  if (route.meta && route.meta.roles) {
    return roles.some(role => route.meta.roles.includes(role))
  }
  return true
}

export default {
  mounted(el, binding, vnode) {
    const { value } = binding
    const roles = useUserStore().roles

    if (value && value instanceof Array && value.length > 0) {
      const hasPermissionValue = roles.some(role => value.includes(role))
      if (!hasPermissionValue) {
        el.parentNode && el.parentNode.removeChild(el)
      }
    } else {
      throw new Error('Permissions are needed! Like v-permission="[\'admin\', \'editor\']"')
    }
  }
}
