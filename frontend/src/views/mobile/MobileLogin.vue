<template>
  <div class="mobile-login-container">
    <div class="login-header">
      <h1>智能交通管理系统</h1>
      <p class="subtitle">移动端</p>
    </div>
    
    <div class="login-form">
      <div class="form-item">
        <span class="icon">👤</span>
        <input 
          v-model="loginForm.username"
          type="text" 
          placeholder="请输入用户名"
          @keyup.enter="handleLogin"
        />
      </div>
      
      <div class="form-item">
        <span class="icon">🔒</span>
        <input 
          v-model="loginForm.password"
          :type="showPassword ? 'text' : 'password'" 
          placeholder="请输入密码"
          @keyup.enter="handleLogin"
        />
        <span class="toggle-pwd" @click="showPassword = !showPassword">
          {{ showPassword ? '🙈' : '👁️' }}
        </span>
      </div>
      
      <div class="form-item">
        <button 
          class="login-btn" 
          :class="{ loading: loading }"
          @click="handleLogin"
          :disabled="loading"
        >
          {{ loading ? '登录中...' : '登录' }}
        </button>
      </div>
      
      <div class="quick-actions">
        <button class="guest-btn" @click="guestLogin">
          访客访问
        </button>
      </div>
    </div>
    
    <div class="device-info">
      <small>设备类型: {{ deviceType }}</small>
    </div>
  </div>
</template>

<script>
import { getDeviceType } from '@/utils/device'
import { useUserStore } from '@/stores/user'
import { ElMessage } from 'element-plus'

export default {
  name: 'MobileLogin',
  data() {
    return {
      loginForm: {
        username: 'admin',
        password: 'admin123'
      },
      showPassword: false,
      loading: false,
      deviceType: getDeviceType()
    }
  },
  methods: {
    async handleLogin() {
      if (!this.loginForm.username) {
        ElMessage.warning('请输入用户名')
        return
      }
      if (this.loginForm.password.length < 6) {
        ElMessage.warning('密码至少6位')
        return
      }
      
      this.loading = true
      const userStore = useUserStore()
      
      try {
        await userStore.login(this.loginForm)
        ElMessage.success('登录成功')
        // 跳转到移动端 dashboard
        this.$router.push('/m/dashboard')
      } catch (err) {
        ElMessage.error('登录失败: ' + (err.message || '未知错误'))
      } finally {
        this.loading = false
      }
    },
    async guestLogin() {
      this.loginForm.username = 'guest'
      this.loginForm.password = 'guest123'
      await this.handleLogin()
    }
  }
}
</script>

<style scoped>
.mobile-login-container {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  padding: 20px;
}

.login-header {
  text-align: center;
  margin-bottom: 40px;
  color: white;
}

.login-header h1 {
  font-size: 24px;
  margin-bottom: 10px;
}

.login-header .subtitle {
  font-size: 14px;
  opacity: 0.8;
}

.login-form {
  width: 100%;
  max-width: 320px;
  background: white;
  border-radius: 12px;
  padding: 30px 20px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
}

.form-item {
  margin-bottom: 20px;
  position: relative;
}

.form-item .icon {
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 18px;
}

.form-item input {
  width: 100%;
  padding: 12px 40px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 14px;
  outline: none;
  transition: border-color 0.3s;
}

.form-item input:focus {
  border-color: #667eea;
}

.toggle-pwd {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-50%);
  cursor: pointer;
  font-size: 16px;
}

.login-btn {
  width: 100%;
  padding: 14px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  border: none;
  border-radius: 8px;
  font-size: 16px;
  cursor: pointer;
  transition: opacity 0.3s;
}

.login-btn:hover {
  opacity: 0.9;
}

.login-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.quick-actions {
  text-align: center;
  margin-top: 20px;
}

.guest-btn {
  background: transparent;
  border: 1px solid #667eea;
  color: #667eea;
  padding: 8px 20px;
  border-radius: 20px;
  cursor: pointer;
  font-size: 12px;
}

.guest-btn:hover {
  background: #667eea;
  color: white;
}

.device-info {
  margin-top: 30px;
  color: rgba(255, 255, 255, 0.7);
  text-align: center;
}
</style>
