<template>
  <div class="login-container">
    <el-form
      ref="loginForm"
      :model="loginForm"
      :rules="loginRules"
      class="login-form"
      autocomplete="on"
      label-position="left"
    >
      <div class="title-container">
        <h3 class="title">智能交通管理系统</h3>
      </div>

      <el-form-item prop="username">
        <el-input
          ref="username"
          v-model="loginForm.username"
          placeholder="用户名"
          name="username"
          type="text"
          tabindex="1"
          autocomplete="on"
          prefix-icon="User"
          size="large"
        />
      </el-form-item>

      <el-form-item prop="password">
        <el-input
          :key="passwordType"
          ref="password"
          v-model="loginForm.password"
          :type="passwordType"
          placeholder="密码"
          name="password"
          tabindex="2"
          autocomplete="on"
          prefix-icon="Lock"
          size="large"
          @keyup.enter="handleLogin"
        />
        <span class="show-pwd" @click="showPwd">
          <el-icon><component :is="passwordType === 'password' ? 'Eye' : 'EyeOpened'" /></el-icon>
        </span>
      </el-form-item>

      <el-button
        :loading="loading"
        type="primary"
        class="login-btn"
        size="large"
        @click="handleLogin"
      >
        登录
      </el-button>

      <el-button
        type="primary"
        class="register-btn"
        size="large"
        @click="goToRegister"
      >
        注册
      </el-button>
    </el-form>
  </div>
</template>

<script>
import { validUsername } from '@/utils/validate'
import { useUserStore } from '@/stores/user'
import { ElMessage } from 'element-plus'

export default {
  name: 'Login',
  data() {
    const validateUsername = (rule, value, callback) => {
      if (!validUsername(value)) {
        callback(new Error('Please enter the correct user name'))
      } else {
        callback()
      }
    }
    const validatePassword = (rule, value, callback) => {
      if (value.length < 6) {
        callback(new Error('The password can not be less than 6 digits'))
      } else {
        callback()
      }
    }
    return {
      loginForm: {
        username: 'admin',
        password: 'admin123'
      },
      loginRules: {
        username: [{ required: true, trigger: 'blur', validator: validateUsername }],
        password: [{ required: true, trigger: 'blur', validator: validatePassword }]
      },
      passwordType: 'password',
      loading: false,
      redirect: undefined,
      otherQuery: {}
    }
  },
  watch: {
    $route: {
      handler: function(route) {
        const query = route.query
        if (query) {
          this.redirect = query.redirect
          this.otherQuery = this.getOtherQuery(query)
        }
      },
      immediate: true
    }
  },
  mounted() {
    if (this.loginForm.username === '') {
      this.$refs.username.focus()
    } else if (this.loginForm.password === '') {
      this.$refs.password.focus()
    }
  },
  methods: {
    showPwd() {
      this.passwordType = this.passwordType === 'password' ? 'text' : 'password'
      this.$nextTick(() => {
        this.$refs.password.focus()
      })
    },
    async handleLogin() {
      const valid = await this.$refs.loginForm.validate().catch(() => false)
      if (!valid) return

      this.loading = true
      const userStore = useUserStore()

      try {
        await userStore.login(this.loginForm)
        ElMessage.success('登录成功')
        // Use the redirected path or default to dashboard
        const target = this.redirect || '/admin/dashboard'
        this.$router.push(target).catch(err => {
          console.warn('Navigation error (maybe duplicate nav):', err)
        })
      } catch (err) {
        ElMessage.error('登录失败: ' + (err.message || '未知错误'))
      } finally {
        this.loading = false
      }
    },
    getOtherQuery(query) {
      return Object.keys(query).reduce((acc, cur) => {
        if (cur !== 'redirect') {
          acc[cur] = query[cur]
        }
        return acc
      }, {})
    },
    goToRegister() {
      ElMessage.info('注册功能暂未开放')
    }
  }
}
</script>

<style lang="scss" scoped>
/* 定义全局配色变量 */
$primary-color: #3498db; // 主色调蓝色
$bg-color: #f5f6fa;      // 背景色
$card-bg: #ffffff;       // 卡片背景
$input-border: #dcdfe6;  // 输入框边框色
$text-color: #2f3640;    // 主要文字颜色

.login-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  width: 100%;
  background: $bg-color;
  padding: 20px;
  background-image: url('@/assets/imgs/bg2.png');
  background-size: cover;
  background-position: center;

  .login-form {
    width: 100%;
    max-width: 400px;
    background: $card-bg;
    padding: 40px 30px;
    border-radius: 8px;
    box-shadow: 0 4px 8px rgba(0, 0, 0, 0.1);

    .title-container {
      text-align: center;
      margin-bottom: 30px;
      .title {
        font-size: 24px;
        color: #000 !important;
        margin: 0;
        font-weight: bold;
      }
    }

    .el-form-item {
      margin-bottom: 24px;

      .show-pwd {
        position: absolute;
        top: 50%;
        right: 12px;
        transform: translateY(-50%);
        cursor: pointer;
        font-size: 18px;
        color: $primary-color;
      }
    }

    .el-button {
      width: 100%;
      margin-bottom: 15px;
      border-radius: 4px;
      font-size: 16px;
      height: 45px;
      display: block;
    }

    .login-btn {
      background-color: #409EFF;
      border-color: #409EFF;
      margin: 0 auto 15px;
      width: 100%;
    }

    .register-btn {
      background-color: #67C23A;
      border-color: #67C23A;
      color: #fff;
      margin: 0 auto;
      width: 100%;
    }

    .tips {
      font-size: 13px;
      color: #7f8c8d;
      text-align: center;
      margin-top: 10px;
    }
  }
}
</style>
