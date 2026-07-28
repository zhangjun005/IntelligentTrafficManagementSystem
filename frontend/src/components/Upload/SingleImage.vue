<template>
  <div class="upload-container">
    <el-upload
      class="image-upload"
      :show-file-list="false"
      :on-change="handleChange"
      :before-upload="beforeUpload"
      :http-request="uploadImage"
      drag
      action="https://httpbin.org/post"
      multiple
    >
      <img v-if="imageUrl" :src="imageUrl" class="uploaded-image" />
      <div v-else class="upload-placeholder">
        <el-icon class="upload-icon"><Plus /></el-icon>
        <div class="upload-text">Click or drag to upload</div>
      </div>
    </el-upload>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'

const imageUrl = ref('')
const base64 = ref('')

const handleChange = (file) => {
  const reader = new FileReader()
  reader.onload = (e) => {
    imageUrl.value = e.target.result
    base64.value = e.target.result
    // You can emit the base64 string to parent component
    // emit('upload', base64.value)
  }
  reader.readAsDataURL(file.raw)
}

const beforeUpload = (file) => {
  const isJPG = file.type === 'image/jpeg' || file.type === 'image/png'
  const isLt2M = file.size / 1024 / 1024 < 2

  if (!isJPG) {
    ElMessage.error('Only JPG/PNG files are allowed!')
    return false
  }
  if (!isLt2M) {
    ElMessage.error('File size cannot exceed 2MB!')
    return false
  }
  return true
}

const uploadImage = (params) => {
  // Implement your actual upload logic here
  console.log('Uploading image...', params.file)
}
</script>

<style scoped>
.upload-container {
  width: 100%;
  position: relative;
}

.image-upload {
  width: 100%;
  height: 100%;
}

:deep(.el-upload) {
  width: 100%;
  height: 200px;
  border: 1px dashed #d9d9d9;
  border-radius: 6px;
  cursor: pointer;
  position: relative;
  overflow: hidden;
  transition: border-color 0.2s;
}

:deep(.el-upload:hover) {
  border-color: #409EFF;
}

.upload-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  color: #999;
}

.upload-icon {
  font-size: 32px;
  margin-bottom: 10px;
}

.uploaded-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
</style>
