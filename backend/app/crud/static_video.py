"""
StaticVideo CRUD 操作
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.base import CRUDBase
from app.models.static_video import StaticVideo


class CRUDStaticVideo(CRUDBase):
    """StaticVideo 的 CRUD 操作类"""

    async def get_by_filename(self, db: AsyncSession, filename: str) -> Optional[StaticVideo]:
        """根据文件名查询"""
        from sqlalchemy import select
        result = await db.execute(
            select(StaticVideo).where(StaticVideo.filename == filename)
        )
        return result.scalars().first()


static_video = CRUDStaticVideo(StaticVideo)
