"""
用户CRUD操作
"""
from typing import Any, Dict, Optional, Union

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.security import get_password_hash, verify_password
from app.crud.base import CRUDBase
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


class CRUDUser(CRUDBase[User, UserCreate, UserUpdate]):
    """
    用户CRUD类
    """

    async def get_by_username(self, db: AsyncSession, *, username: str) -> Optional[User]:
        """
        根据用户名获取用户
        """
        result = await db.execute(select(User).where(User.username == username))
        return result.scalars().first()

    async def get_by_email(self, db: AsyncSession, *, email: str) -> Optional[User]:
        """
        根据邮箱获取用户
        """
        result = await db.execute(select(User).where(User.email == email))
        return result.scalars().first()

    async def create(self, db: AsyncSession, *, obj_in: UserCreate) -> User:
        """
        创建用户，自动哈希密码
        """
        db_obj = User(
            username=obj_in.username,
            password_hash=get_password_hash(obj_in.password),
            role=obj_in.role,
            real_name=obj_in.real_name,
            phone=obj_in.phone,
            email=obj_in.email,
            is_active=obj_in.is_active,
        )
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def update(
        self, db: AsyncSession, *, db_obj: User, obj_in: Union[UserUpdate, Dict[str, Any]]
    ) -> User:
        """
        更新用户，如果包含密码则哈希处理
        """
        if isinstance(obj_in, dict):
            update_data = obj_in
        else:
            update_data = obj_in.model_dump(exclude_unset=True)

        if "password" in update_data:
            hashed_password = get_password_hash(update_data["password"])
            del update_data["password"]
            update_data["password_hash"] = hashed_password

        return await super().update(db, db_obj=db_obj, obj_in=update_data)

    async def authenticate(self, db: AsyncSession, *, username: str, password: str) -> Optional[User]:
        """
        验证用户凭据
        """
        user = await self.get_by_username(db, username=username)
        if not user:
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user

    def is_active(self, user: User) -> bool:
        """
        检查用户是否活跃
        """
        return user.is_active

    def is_superuser(self, user: User) -> bool:
        """
        检查用户是否为超级管理员
        """
        return user.role == "super_admin"


# 创建用户CRUD实例
user = CRUDUser(User)
