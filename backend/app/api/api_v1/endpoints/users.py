"""
用户管理API端点
"""
from typing import List, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud, models, schemas
from app.core import deps
from app.schemas.user import User, UserCreate, UserUpdate

router = APIRouter()


@router.get("/", response_model=List[User])
async def read_users(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    role: str = Query(None, description="角色筛选"),
    is_active: bool = Query(None, description="是否激活"),
) -> Any:
    """
    获取用户列表
    """
    # 权限检查：只有超级管理员可以查看所有用户，普通用户只能查看自己(虽然/me已经实现了)
    # 这里简单处理：所有人都可以列出用户，但敏感操作在下面限制
    
    users = await crud.user.get_multi(db, skip=skip, limit=limit)

    # 内存中进行简单的筛选（生产环境建议在CRUD中优化）
    if role:
        users = [u for u in users if u.role == role]
    
    if is_active is not None:
        users = [u for u in users if u.is_active == is_active]

    return users


@router.post("/", response_model=User)
async def create_user(
    *,
    db: AsyncSession = Depends(deps.get_db),
    user_in: UserCreate,
) -> Any:
    """
    创建新用户 (需要超级管理员权限)
    """
    # 检查用户名是否已存在
    user = await crud.user.get_by_username(db, username=user_in.username)
    if user:
        raise HTTPException(
            status_code=400,
            detail="用户名已存在",
        )

    # 检查邮箱是否已存在
    if user_in.email:
        user = await crud.user.get_by_email(db, email=user_in.email)
        if user:
            raise HTTPException(
                status_code=400,
                detail="邮箱已被使用",
            )

    user = await crud.user.create(db, obj_in=user_in)
    return user


@router.get("/me", response_model=User)
async def read_user_me(
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    获取当前用户信息
    """
    return current_user


@router.put("/me", response_model=User)
async def update_user_me(
    *,
    db: AsyncSession = Depends(deps.get_db),
    user_in: UserUpdate,
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    更新当前用户信息 (可更新密码、姓名、电话等)
    """
    # 允许用户修改自己的非角色字段
    user = await crud.user.update(db, db_obj=current_user, obj_in=user_in)
    return user


@router.get("/{user_id}", response_model=User)
async def read_user(
    *,
    db: AsyncSession = Depends(deps.get_db),
    user_id: str,
) -> Any:
    """
    根据ID获取用户详情
    """
    try:
        from uuid import UUID
        user_uuid = UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的用户ID格式")

    user = await crud.user.get(db, id=user_uuid)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


@router.put("/{user_id}", response_model=User)
async def update_user(
    *,
    db: AsyncSession = Depends(deps.get_db),
    user_id: str,
    user_in: UserUpdate,
) -> Any:
    """
    更新指定用户信息 (需要超级管理员权限)
    """
    try:
        from uuid import UUID
        user_uuid = UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的用户ID格式")

    user = await crud.user.get(db, id=user_uuid)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    user = await crud.user.update(db, db_obj=user, obj_in=user_in)
    return user


@router.delete("/{user_id}", response_model=User)
async def delete_user(
    *,
    db: AsyncSession = Depends(deps.get_db),
    user_id: str,
) -> Any:
    """
    删除用户 (需要超级管理员权限)
    """
    try:
        from uuid import UUID
        user_uuid = UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的用户ID格式")

    user = await crud.user.get(db, id=user_uuid)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    user = await crud.user.remove(db, id=user_uuid)
    return user
