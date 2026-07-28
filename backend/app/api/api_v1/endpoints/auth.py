"""
认证API路由
"""
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud, models, schemas
from app.core import security
from app.core.config import settings
from app.core.deps import get_current_active_user, get_current_user
from app.db.session import get_db

router = APIRouter()


@router.post("/access-token", response_model=schemas.Token)
async def login_access_token(
    db: AsyncSession = Depends(get_db), form_data: OAuth2PasswordRequestForm = Depends()
) -> Any:
    """
    OAuth2兼容的令牌登录，获取访问令牌
    """
    user = await crud.user.authenticate(
        db, username=form_data.username, password=form_data.password
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect username or password"
        )
    elif not crud.user.is_active(user):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )

    # 更新最后登录时间
    user.last_login = await crud.user.update(
        db, db_obj=user, obj_in={"last_login": None}  # 会自动设置为当前时间
    )

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return {
        "access_token": security.create_access_token(
            user.username, expires_delta=access_token_expires
        ),
        "token_type": "bearer",
    }


@router.post("/login", response_model=schemas.Token)
async def login(
    *,
    db: AsyncSession = Depends(get_db),
    login_data: schemas.LoginRequest
) -> Any:
    """
    用户登录
    """
    user = await crud.user.authenticate(
        db, username=login_data.username, password=login_data.password
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect username or password"
        )
    elif not crud.user.is_active(user):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )

    # 更新最后登录时间
    await crud.user.update(db, db_obj=user, obj_in={"last_login": None})

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return {
        "access_token": security.create_access_token(
            user.username, expires_delta=access_token_expires
        ),
        "token_type": "bearer",
    }


@router.post("/logout")
async def logout(current_user: models.User = Depends(get_current_user)) -> Any:
    """
    用户登出
    """
    # 在JWT无状态认证中，登出通常在客户端处理
    # 这里可以添加一些清理逻辑，如撤销令牌等
    return {"message": "Successfully logged out"}


@router.get("/me", response_model=schemas.User)
async def read_users_me(current_user: models.User = Depends(get_current_user)) -> Any:
    """
    获取当前用户信息
    """
    return current_user


@router.post("/test-token", response_model=schemas.User)
async def test_token(current_user: models.User = Depends(get_current_user)) -> Any:
    """
    测试访问令牌
    """
    return current_user
