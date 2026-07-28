<template>
  <div class="user-manage-container">
    <!-- 页面标题和标签切换 -->
    <div class="page-header">
      <h2>用户管理</h2>
      <el-radio-group v-model="activeTab" size="large">
        <el-radio-button label="list">
          <el-icon><component :is="'User'" /></el-icon>
          用户列表
        </el-radio-button>
        <el-radio-button label="scale">
          <el-icon><component :is="'DataAnalysis'" /></el-icon>
          用户规模
        </el-radio-button>
      </el-radio-group>
    </div>

    <!-- 子页面内容 -->
    <div class="page-content">
      <!-- 用户列表 -->
      <div v-show="activeTab === 'list'" class="user-list-panel">
        <div class="toolbar">
          <el-button type="primary" @click="handleAdd">新增用户</el-button>
        </div>

        <el-table :data="users" border style="width: 100%">
          <el-table-column prop="id" label="ID" width="220" />
          <el-table-column prop="username" label="用户名" width="150" />
          <el-table-column prop="role" label="角色" width="150">
            <template #default="scope">
              <el-tag>{{ scope.row.role }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="real_name" label="真实姓名" width="150" />
          <el-table-column prop="email" label="邮箱" width="200" />
          <el-table-column prop="is_active" label="状态" width="80">
            <template #default="scope">
              <el-tag :type="scope.row.is_active ? 'success' : 'danger'">
                {{ scope.row.is_active ? '激活' : '禁用' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" fixed="right" width="180">
            <template #default="scope">
              <el-button size="small" @click="handleEdit(scope.row)">编辑</el-button>
              <el-button size="small" type="danger" @click="handleDelete(scope.row.id)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>

        <!-- 编辑/新增对话框 -->
        <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑用户' : '新增用户'" width="500px">
          <el-form ref="formRef" :model="form" :rules="rules" label-width="80px">
            <el-form-item label="用户名" prop="username">
              <el-input v-model="form.username" :disabled="isEdit" />
            </el-form-item>
            <el-form-item label="密码" prop="password" v-if="!isEdit">
              <el-input v-model="form.password" type="password" />
            </el-form-item>
            <el-form-item label="角色" prop="role">
              <el-select v-model="form.role" placeholder="请选择角色">
                <el-option label="超级管理员" value="super_admin" />
                <el-option label="现场协调员" value="field_coordinator" />
                <el-option label="操作员" value="operator" />
                <el-option label="查看者" value="viewer" />
              </el-select>
            </el-form-item>
            <el-form-item label="真实姓名">
              <el-input v-model="form.real_name" />
            </el-form-item>
            <el-form-item label="邮箱">
              <el-input v-model="form.email" />
            </el-form-item>
            <el-form-item label="手机">
              <el-input v-model="form.phone" />
            </el-form-item>
            <el-form-item label="激活">
              <el-switch v-model="form.is_active" />
            </el-form-item>
          </el-form>
          <template #footer>
            <span class="dialog-footer">
              <el-button @click="dialogVisible = false">取消</el-button>
              <el-button type="primary" @click="submitForm">确定</el-button>
            </span>
          </template>
        </el-dialog>
      </div>

      <!-- 用户规模 -->
      <UserScale v-show="activeTab === 'scale'" />
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, toRaw } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '@/utils/api'
import UserScale from './UserScale.vue'

// 当前激活的标签页
const activeTab = ref('list')

const users = ref([])
const dialogVisible = ref(false)
const isEdit = ref(false)
const formRef = ref(null)
const form = ref({
  username: '',
  password: '',
  role: 'viewer',
  real_name: '',
  email: '',
  phone: '',
  is_active: true
})

const rules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' }
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' }
  ],
  role: [
    { required: true, message: '请选择角色', trigger: 'change' }
  ]
}

const fetchUsers = async () => {
  try {
    users.value = await api.get('/users/')
  } catch (error) {
    console.error('获取用户列表失败', error)
    ElMessage.error('获取用户列表失败')
  }
}

const handleAdd = () => {
  form.value = {
    username: '',
    password: '',
    role: 'viewer',
    real_name: '',
    email: '',
    phone: '',
    is_active: true
  }
  isEdit.value = false
  dialogVisible.value = true
}

const handleEdit = (row) => {
  // 使用 toRaw 断开响应式连接，防止直接修改表格数据
  const { password, ...rest } = toRaw(row)
  form.value = { ...rest, password: '' }
  isEdit.value = true
  dialogVisible.value = true
}

const handleDelete = async (id) => {
  try {
    await ElMessageBox.confirm('确认删除该用户吗?', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    await api.delete(`/users/${id}`)
    ElMessage.success('删除成功')
    fetchUsers()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除失败')
    }
  }
}

const submitForm = async () => {
  if (!formRef.value) return
  await formRef.value.validate(async (valid) => {
    if (!valid) {
      ElMessage.error('请检查输入')
      return
    }
    try {
      // 构造请求数据
      const data = { ...form.value }
      if (isEdit.value) {
        // 更新时如果密码为空，不提交密码
        if (!data.password) delete data.password
        await api.put(`/users/${data.id}`, data)
        ElMessage.success('更新成功')
      } else {
        // 如果没有填写密码（虽然规则会检查，但以防万一）
        if (!data.password) {
          ElMessage.warning('请输入密码')
          return
        }
        await api.post('/users/', data)
        ElMessage.success('创建成功')
      }
      dialogVisible.value = false
      fetchUsers()
    } catch (error) {
      ElMessage.error('操作失败')
    }
  })
}

onMounted(() => {
  fetchUsers()
})
</script>

<style scoped>
.user-manage-container {
  padding: 20px;
  background-color: #f0f2f5;
  min-height: calc(100vh - 130px);
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.page-header h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: #303133;
}

.page-header .el-radio-group {
  display: flex;
  gap: 10px;
}

.page-header .el-radio-button__content {
  display: flex;
  align-items: center;
  gap: 6px;
}

.page-content {
  min-height: 500px;
}

.user-list-panel {
  background: #fff;
  padding: 20px;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.toolbar {
  margin-bottom: 20px;
}

:deep(.el-radio-button__inner) {
  padding: 12px 24px;
  font-size: 14px;
}

:deep(.el-radio-button__original-radio:checked + .el-radio-button__inner) {
  background-color: #409EFF;
  border-color: #409EFF;
}
</style>
