"""
路口数据来源CRUD操作
"""
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_

from app.crud.base import CRUDBase
from app.models.intersection_data_source import IntersectionDataSource
from app.schemas.intersection_data_source import (
    IntersectionDataSourceCreate,
    IntersectionDataSourceUpdate
)


class CRUDIntersectionDataSource(CRUDBase[IntersectionDataSource, IntersectionDataSourceCreate, IntersectionDataSourceUpdate]):
    """
    路口数据来源CRUD类
    """

    async def get_by_intersection(
        self, db: AsyncSession, *, intersection_id: str
    ) -> Optional[IntersectionDataSource]:
        """
        根据路口ID获取数据来源配置
        """
        result = await db.execute(
            select(IntersectionDataSource).where(
                IntersectionDataSource.intersection_id == intersection_id
            )
        )
        return result.scalars().first()

    async def get_by_type(
        self, db: AsyncSession, *, source_type: str, skip: int = 0, limit: int = 100
    ) -> List[IntersectionDataSource]:
        """
        根据数据来源类型获取路口列表
        """
        result = await db.execute(
            select(IntersectionDataSource)
            .where(IntersectionDataSource.data_source_type == source_type)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_real_intersections(self, db: AsyncSession) -> List[str]:
        """
        获取所有真实路口ID列表
        """
        result = await db.execute(
            select(IntersectionDataSource.intersection_id).where(
                IntersectionDataSource.data_source_type == "real"
            )
        )
        return result.scalars().all()

    async def get_simulation_intersections(self, db: AsyncSession) -> List[str]:
        """
        获取所有模拟路口ID列表
        """
        result = await db.execute(
            select(IntersectionDataSource.intersection_id).where(
                IntersectionDataSource.data_source_type == "simulation"
            )
        )
        return result.scalars().all()

    async def get_active_intersections(
        self, db: AsyncSession, *, source_type: Optional[str] = None
    ) -> List[IntersectionDataSource]:
        """
        获取所有启用的路口数据来源
        """
        query = select(IntersectionDataSource).where(
            IntersectionDataSource.is_active == True
        )
        if source_type:
            query = query.where(
                IntersectionDataSource.data_source_type == source_type
            )
        result = await db.execute(query)
        return result.scalars().all()

    async def update_type(
        self, db: AsyncSession, *, intersection_id: str, source_type: str
    ) -> Optional[IntersectionDataSource]:
        """
        更新路口的数据来源类型
        """
        source = await self.get_by_intersection(db, intersection_id=intersection_id)
        if source:
            source.data_source_type = source_type
            await db.commit()
            await db.refresh(source)
        return source

    async def bind_device(
        self, db: AsyncSession, *, intersection_id: str, device_id: str
    ) -> Optional[IntersectionDataSource]:
        """
        绑定设备到路口
        """
        source = await self.get_by_intersection(db, intersection_id=intersection_id)
        if source:
            source.device_id = device_id
            await db.commit()
            await db.refresh(source)
        return source


# 创建CRUD实例
intersection_data_source = CRUDIntersectionDataSource(IntersectionDataSource)
