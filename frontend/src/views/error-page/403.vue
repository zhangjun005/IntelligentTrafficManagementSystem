<template>
  <div class="error-page">
    <div class="content">
      <h1 class="title">403</h1>
      <div class="illustration">
        <svg viewBox="0 0 400 300" width="400" height="300">
          <text x="50%" y="50%" font-size="100" fill="#ddd" text-anchor="middle">403</text>
        </svg>
      </div>
      <p class="desc">抱歉，您没有访问该页面的权限</p>
      <el-button type="primary" @click="goHome">返回首页</el-button>
    </div>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
const router = useRouter()
const goHome = () => {
  router.push('/')
}
</script>

<style scoped>
.error-page {
  display: flex;
  justify-content: center;
  align-items: center;
  height: 100vh;
  background: #f0f2f5;
}
.content {
  text-align: center;
}
.title {
  font-size: 80px;
  color: #303133;
  margin-bottom: 20px;
}
.desc {
  font-size: 20px;
  color: #606266;
  margin-bottom: 30px;
}
</style>
