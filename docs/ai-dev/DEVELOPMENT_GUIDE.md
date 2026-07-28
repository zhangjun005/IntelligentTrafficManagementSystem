# 智能交通管理系统 - AI开发指南

**文档版本**: 1.0  
**更新日期**: 2026-07-24

---

## 一、项目启动指南

### 1.1 启动后端服务

```bash
cd /root/backend

# 方式一: Docker Compose (推荐)
docker-compose up -d

# 方式二: 本地开发
# 1. 启动数据库和Redis
docker run -d --name postgres -p 5432:5432 \
  -e POSTGRES_DB=traffic_db \
  -e POSTGRES_USER=traffic_user \
  -e POSTGRES_PASSWORD=traffic_pass \
  postgres:14

docker run -d --name redis -p 6379:6379 redis:7-alpine

# 2. 初始化数据库
python init_db.py

# 3. 启动开发服务器
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 1.2 启动前端服务

```bash
cd /root/newFront

# 安装依赖
npm install

# 开发模式
npm run dev

# 生产构建
npm run build
```

### 1.3 启动设备模拟器

```bash
cd /root/backend/device-simulator

# 运行模拟器
python simulator.py
```

---

## 二、新增API端点流程

### 2.1 创建Endpoint文件

在 `app/api/api_v1/endpoints/` 创建新文件，例如 `example.py`:

```python
"""
示例API端点
"""
from typing import List, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.core import deps
from app import crud

router = APIRouter()


# ==================== Schema定义 ====================

class ExampleResponse(BaseModel):
    id: str
    name: str
    value: int
    
    class Config:
        from_attributes = True


class ExampleCreate(BaseModel):
    name: str
    value: int = 0


# ==================== API端点 ====================

@router.get("/", response_model=List[ExampleResponse])
async def list_examples(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    """
    获取示例列表
    
    Args:
        skip: 分页偏移
        limit: 返回数量
        db: 数据库会话
        
    Returns:
        示例列表
    """
    examples = await crud.example.get_multi(db, skip=skip, limit=limit)
    return examples


@router.get("/{example_id}", response_model=ExampleResponse)
async def get_example(
    example_id: str,
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    """
    获取示例详情
    
    Args:
        example_id: 示例ID
        db: 数据库会话
        
    Returns:
        示例详情
    """
    example = await crud.example.get(db, id=example_id)
    if not example:
        raise HTTPException(status_code=404, detail="示例不存在")
    return example


@router.post("/", response_model=ExampleResponse, status_code=201)
async def create_example(
    example_in: ExampleCreate,
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    """
    创建示例
    
    Args:
        example_in: 创建数据
        db: 数据库会话
        
    Returns:
        创建的示例
    """
    example = await crud.example.create(db, obj_in=example_in)
    return example


@router.put("/{example_id}", response_model=ExampleResponse)
async def update_example(
    example_id: str,
    example_in: ExampleCreate,
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    """
    更新示例
    
    Args:
        example_id: 示例ID
        example_in: 更新数据
        db: 数据库会话
        
    Returns:
        更新后的示例
    """
    example = await crud.example.get(db, id=example_id)
    if not example:
        raise HTTPException(status_code=404, detail="示例不存在")
    example = await crud.example.update(db, db_obj=example, obj_in=example_in)
    return example


@router.delete("/{example_id}", status_code=204)
async def delete_example(
    example_id: str,
    db: AsyncSession = Depends(deps.get_db),
) -> None:
    """
    删除示例
    
    Args:
        example_id: 示例ID
        db: 数据库会话
    """
    example = await crud.example.get(db, id=example_id)
    if not example:
        raise HTTPException(status_code=404, detail="示例不存在")
    await crud.example.remove(db, id=example_id)
```

### 2.2 注册路由

在 `app/api/api_v1/api.py` 中添加路由:

```python
from app.api.api_v1.endpoints import (
    # ... 其他端点
    example  # 新增
)

api_router.include_router(example.router, prefix="/examples", tags=["examples"])
```

### 2.3 创建CRUD操作

在 `app/crud/` 创建 `crud_example.py`:

```python
"""
示例CRUD操作
"""
from typing import List, Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.crud.base import CRUDBase
from app.models.example import Example
from app.schemas.example import ExampleCreate, ExampleUpdate

class CRUDExample(CRUDBase[Example, ExampleCreate, ExampleUpdate]):
    async def get_multi(
        self,
        db: AsyncSession,
        *,
        skip: int = 0,
        limit: int = 100
    ) -> List[Example]:
        """获取多个示例"""
        result = await db.execute(
            select(Example).offset(skip).limit(limit)
        )
        return result.scalars().all()


example = CRUDExample(Example)
```

### 2.4 创建模型

在 `app/models/` 创建 `example.py`:

```python
"""
示例模型
"""
from sqlalchemy import Column, String, Integer, DateTime
from sqlalchemy.sql import func
from app.db.base import Base


class Example(Base):
    __tablename__ = "examples"
    
    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    value = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
```

### 2.5 创建Schema

在 `app/schemas/` 创建 `example.py`:

```python
"""
示例Schema
"""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel


class ExampleBase(BaseModel):
    name: str
    value: int = 0


class ExampleCreate(ExampleBase):
    pass


class ExampleUpdate(ExampleBase):
    pass


class ExampleResponse(ExampleBase):
    id: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True
```

---

## 三、新增前端页面流程

### 3.1 创建页面组件

在 `src/views/admin/` 创建新页面，例如 `ExamplePage.vue`:

```vue
<template>
  <div class="example-page">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>示例页面</span>
          <el-button type="primary" @click="handleCreate">
            新建
          </el-button>
        </div>
      </template>
      
      <el-table :data="tableData" stripe>
        <el-table-column prop="id" label="ID" width="200" />
        <el-table-column prop="name" label="名称" />
        <el-table-column prop="value" label="值" width="100" />
        <el-table-column label="操作" width="200">
          <template #default="{ row }">
            <el-button size="small" @click="handleEdit(row)">
              编辑
            </el-button>
            <el-button 
              size="small" 
              type="danger" 
              @click="handleDelete(row)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      
      <el-pagination
        v-model:current-page="currentPage"
        :page-size="pageSize"
        :total="total"
        layout="total, prev, pager, next"
        @current-change="fetchData"
      />
    </el-card>
    
    <!-- 编辑对话框 -->
    <el-dialog v-model="dialogVisible" title="编辑" width="500px">
      <el-form :model="formData" label-width="80px">
        <el-form-item label="名称">
          <el-input v-model="formData.name" />
        </el-form-item>
        <el-form-item label="值">
          <el-input-number v-model="formData.value" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getExamples, createExample, updateExample, deleteExample } from '@/api/example'

const tableData = ref([])
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)
const dialogVisible = ref(false)
const formData = ref({ id: null, name: '', value: 0 })

onMounted(() => {
  fetchData()
})

async function fetchData() {
  try {
    const { data } = await getExamples({
      skip: (currentPage.value - 1) * pageSize.value,
      limit: pageSize.value
    })
    tableData.value = data
    total.value = data.length
  } catch (error) {
    ElMessage.error('获取数据失败')
  }
}

function handleCreate() {
  formData.value = { id: null, name: '', value: 0 }
  dialogVisible.value = true
}

function handleEdit(row) {
  formData.value = { ...row }
  dialogVisible.value = true
}

async function handleSave() {
  try {
    if (formData.value.id) {
      await updateExample(formData.value.id, formData.value)
      ElMessage.success('更新成功')
    } else {
      await createExample(formData.value)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    fetchData()
  } catch (error) {
    ElMessage.error('保存失败')
  }
}

async function handleDelete(row) {
  try {
    await deleteExample(row.id)
    ElMessage.success('删除成功')
    fetchData()
  } catch (error) {
    ElMessage.error('删除失败')
  }
}
</script>

<style scoped>
.example-page {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>
```

### 3.2 创建API调用

在 `src/api/` 创建 `example.js`:

```javascript
import api from '@/utils/api'

export function getExamples(params) {
  return api.get('/examples/', { params })
}

export function getExample(id) {
  return api.get(`/examples/${id}`)
}

export function createExample(data) {
  return api.post('/examples/', data)
}

export function updateExample(id, data) {
  return api.put(`/examples/${id}`, data)
}

export function deleteExample(id) {
  return api.delete(`/examples/${id}`)
}
```

### 3.3 添加路由

在 `src/router/asyncRoutes.js` 中添加路由:

```javascript
{
  path: 'examples',
  name: 'Examples',
  component: () => import('@/views/admin/ExamplePage.vue'),
  meta: { title: '示例页面', icon: 'Document' }
}
```

---

## 四、新增服务流程

### 4.1 创建服务文件

在 `app/services/` 创建新服务，例如 `example_service.py`:

```python
"""
示例服务
"""
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class ExampleService:
    """示例服务"""
    
    def __init__(self):
        self._cache: Dict[str, Any] = {}
    
    async def get_data(self, key: str) -> Optional[Any]:
        """获取数据"""
        return self._cache.get(key)
    
    async def set_data(self, key: str, value: Any, ttl: int = 60) -> bool:
        """设置数据"""
        self._cache[key] = {
            "value": value,
            "expire_at": datetime.now().timestamp() + ttl
        }
        return True
    
    async def process(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """处理数据"""
        logger.info(f"Processing data: {data}")
        
        result = {
            "status": "success",
            "processed_at": datetime.now().isoformat(),
            "data": data
        }
        
        return result


# 单例实例
example_service = ExampleService()
```

### 4.2 在应用启动时初始化

在 `app/main.py` 的 `lifespan` 中添加初始化:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # ... 其他初始化
    
    # 初始化示例服务
    from app.services.example_service import example_service
    await example_service.initialize()
    
    yield
    
    # 清理
    await example_service.cleanup()
```

---

## 五、数据库迁移流程

### 5.1 创建表（通过SQL）

在 `app/main.py` 的 `lifespan` 中添加:

```python
await conn.execute(text("""
    CREATE TABLE IF NOT EXISTS examples (
        id VARCHAR(50) PRIMARY KEY,
        name VARCHAR(100) NOT NULL,
        value INTEGER DEFAULT 0,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP WITH TIME ZONE
    )
"""))

await conn.execute(text("""
    CREATE INDEX IF NOT EXISTS idx_examples_name ON examples(name)
"""))
```

### 5.2 添加索引

```python
# 在 existing tables 后面添加
await conn.execute(text("""
    CREATE INDEX IF NOT EXISTS idx_traffic_flow_intersection_time 
    ON traffic_flow_data(intersection_id, timestamp)
"""))
```

---

## 六、测试流程

### 6.1 单元测试

```python
# tests/test_example.py
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_create_example():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/examples/",
            json={"name": "test", "value": 10}
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "test"
        assert data["value"] == 10


@pytest.mark.asyncio
async def test_get_examples():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/examples/")
        assert response.status_code == 200
```

### 6.2 运行测试

```bash
# 运行所有测试
pytest

# 运行单个测试文件
pytest tests/test_example.py

# 运行并显示输出
pytest -v

# 运行带覆盖率
pytest --cov=app --cov-report=html
```

---

## 七、调试技巧

### 7.1 后端调试

```bash
# 启动带调试模式
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --log-level debug

# 查看日志
tail -f /root/backend/backend.log
```

### 7.2 API测试

```bash
# 健康检查
curl http://localhost:8000/health

# 设备列表
curl http://localhost:8000/api/v1/devices/list

# 车流数据
curl "http://localhost:8000/api/v1/traffic/flow?limit=10"
```

### 7.3 前端调试

```bash
# 开发模式带源码映射
npm run dev

# 生产构建分析
npm run build -- --analyze
```

---

## 八、常见问题解决

### 8.1 数据库连接问题

```bash
# 检查PostgreSQL是否运行
docker ps | grep postgres

# 重启PostgreSQL
docker restart postgres

# 检查连接
psql -h localhost -U traffic_user -d traffic_db
```

### 8.2 Redis连接问题

```bash
# 检查Redis
docker ps | grep redis

# 测试Redis
redis-cli ping
```

### 8.3 前端无法连接后端

检查 `vite.config.js` 代理配置:

```javascript
server: {
  proxy: {
    '/api': {
      target: 'http://localhost:8000',
      changeOrigin: true
    }
  }
}
```

---

## 九、代码规范

### 9.1 Python代码规范

- 使用类型注解
- 异步函数使用 `async/await`
- 异常处理使用 `try/except`
- 日志使用 `logging` 模块
- 遵循PEP 8

```python
from typing import List, Optional, Dict, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


async def process_data(
    data: Dict[str, Any],
    options: Optional[Dict[str, Any]] = None
) -> List[Dict[str, Any]]:
    """处理数据的函数
    
    Args:
        data: 输入数据
        options: 可选配置
        
    Returns:
        处理后的数据列表
        
    Raises:
        ValueError: 当数据格式错误时
    """
    try:
        result = []
        for item in data.get("items", []):
            processed = {
                "id": item["id"],
                "value": item.get("value", 0),
                "processed_at": datetime.now().isoformat()
            }
            result.append(processed)
        return result
    except Exception as e:
        logger.error(f"处理数据失败: {e}")
        raise ValueError(f"Invalid data format: {e}")
```

### 9.2 Vue代码规范

- 使用Composition API
- 组件文件使用 `.vue` 扩展名
- 样式使用 `scoped`
- API调用统一使用 `api/` 目录

```vue
<template>
  <div class="component-name">
    <!-- 模板内容 -->
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

const props = defineProps({
  title: {
    type: String,
    required: true
  }
})

const emit = defineEmits(['update', 'delete'])

const router = useRouter()
const loading = ref(false)
const data = ref(null)

const isEmpty = computed(() => !data.value)

onMounted(() => {
  fetchData()
})

async function fetchData() {
  loading.value = true
  try {
    // API调用
    data.value = await api.getData()
  } catch (error) {
    ElMessage.error('获取数据失败')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.component-name {
  padding: 20px;
}
</style>
```

---

## 十、文件速查表

| 操作 | 文件路径 |
|------|----------|
| 新增API端点 | `app/api/api_v1/endpoints/{name}.py` |
| 注册路由 | `app/api/api_v1/api.py` |
| 新增模型 | `app/models/{name}.py` |
| 新增Schema | `app/schemas/{name}.py` |
| 新增CRUD | `app/crud/{name}.py` |
| 新增服务 | `app/services/{name}.py` |
| 新增前端页面 | `src/views/admin/{Name}.vue` |
| 新增前端API | `src/api/{name}.js` |
| 添加菜单 | `src/router/asyncRoutes.js` |
| 配置管理 | `app/core/config.py` |
| 应用入口 | `app/main.py` |
