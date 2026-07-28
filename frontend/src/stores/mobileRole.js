/**
 * 移动端角色管理 Store
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

/**
 * 用户角色枚举
 */
export const UserRole = {
  SUPER_ADMIN: 'super_admin',
  FIELD_COORDINATOR: 'field_coordinator',
  OPERATOR: 'operator',
  VIEWER: 'viewer'
}

/**
 * 角色信息映射
 */
export const RoleInfo = {
  [UserRole.SUPER_ADMIN]: {
    label: '最高管理员',
    icon: '👑',
    color: '#e74c3c',
    permissions: ['all']
  },
  [UserRole.FIELD_COORDINATOR]: {
    label: '实地协调员',
    icon: '👷',
    color: '#3498db',
    permissions: ['coordinate', 'monitor']
  },
  [UserRole.OPERATOR]: {
    label: '操作员',
    icon: '🎛️',
    color: '#2ecc71',
    permissions: ['operate', 'monitor']
  },
  [UserRole.VIEWER]: {
    label: '查看者',
    icon: '👁️',
    color: '#95a5a6',
    permissions: ['view']
  }
}

/**
 * 获取所有角色列表
 */
export function getRoleList() {
  return Object.entries(RoleInfo).map(([value, info]) => ({
    value,
    ...info
  }))
}

export const useMobileRoleStore = defineStore('mobileRole', () => {
  // 当前选中的角色
  const currentRole = ref(localStorage.getItem('mobile_role') || UserRole.VIEWER)
  
  // 计算当前角色信息
  const currentRoleInfo = computed(() => {
    return RoleInfo[currentRole.value] || RoleInfo[UserRole.VIEWER]
  })
  
  // 设置当前角色
  function setRole(role) {
    if (RoleInfo[role]) {
      currentRole.value = role
      localStorage.setItem('mobile_role', role)
    }
  }
  
  // 重置角色
  function resetRole() {
    currentRole.value = UserRole.VIEWER
    localStorage.removeItem('mobile_role')
  }
  
  // 检查角色权限
  function hasPermission(permission) {
    const roleInfo = RoleInfo[currentRole.value]
    if (!roleInfo) return false
    if (roleInfo.permissions.includes('all')) return true
    return roleInfo.permissions.includes(permission)
  }
  
  return {
    currentRole,
    currentRoleInfo,
    setRole,
    resetRole,
    hasPermission
  }
})
