"""
用户Pydantic模式
"""
from datetime import datetime
from typing import Optional, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserBase(BaseModel):
    """
    用户基础模式
    """
    username: str
    role: str  # super_admin, field_coordinator, operator, viewer
    real_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None
    is_active: bool = True


class UserCreate(UserBase):
    """
    用户创建模式
    """
    password: str = Field(..., min_length=1)


class UserUpdate(UserBase):
    """
    用户更新模式
    """
    password: Optional[str] = None


class UserInDBBase(UserBase):
    """
    数据库中的用户基础模式
    """
    id: UUID
    created_at: datetime
    last_login: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator('id', mode='before')
    @classmethod
    def parse_uuid(cls, v):
        if isinstance(v, UUID):
            return str(v)
        return v


class User(UserInDBBase):
    """
    用户模式（不包含密码）
    """
    pass


class UserInDB(UserInDBBase):
    """
    数据库中的用户模式（包含密码哈希）
    """
    password_hash: str


# 认证相关模式
class Token(BaseModel):
    """
    令牌模式
    """
    access_token: str
    token_type: str


class TokenData(BaseModel):
    """
    令牌数据模式
    """
    username: Optional[str] = None


class LoginRequest(BaseModel):
    """
    登录请求模式
    """
    username: str
    password: str
