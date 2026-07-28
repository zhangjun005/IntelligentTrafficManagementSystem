import { defineStore } from 'pinia'
import { getToken, setToken, removeToken } from '@/utils/auth'
import { getInfo, login, logout } from '@/api/user'

export const useUserStore = defineStore('user', {
  state: () => ({
    token: getToken(),
    name: '',
    avatar: '',
    roles: []
  }),

  getters: {
    isAdmin: (state) => state.roles.includes('admin'),
    isLoggedIn: (state) => !!state.token
  },

  actions: {
    // Login
    async login(userInfo) {
      try {
        const response = await login(userInfo)
        const token = response?.access_token || response?.token
        if (token) {
          setToken(token)
          this.token = token
        } else {
          throw new Error('登录响应中没有访问令牌')
        }
        return response
      } catch (err) {
        return Promise.reject(err)
      }
    },

    // Get user info
    async getInfo() {
      try {
        const response = await getInfo()
        const userData = response.data || response
        if (!userData) {
          throw new Error('Verification failed, please Login again.')
        }
        const { username, avatar } = userData
        const roles = userData.roles || (userData.role ? [userData.role === 'super_admin' ? 'admin' : userData.role] : [])
        if (!roles || roles.length === 0) {
          throw new Error('getInfo: roles must be a non-empty array!')
        }
        this.name = username
        this.avatar = avatar || 'https://wpimg.wallstcn.com/f778738c-e4f8-4870-b634-56703b4acafe.gif'
        this.roles = roles
        return roles
      } catch (err) {
        return Promise.reject(err)
      }
    },

    // Logout
    async logout() {
      try {
        await logout()
      } catch (err) {
        console.error(err)
      } finally {
        this.resetToken()
      }
    },

    // Reset token
    resetToken() {
      return new Promise((resolve) => {
        removeToken()
        this.token = ''
        this.name = ''
        this.avatar = ''
        this.roles = []
        resolve()
      })
    }
  }
})
