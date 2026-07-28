"""
语音播报CRUD操作
"""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.crud.base import CRUDBase
from app.models.broadcast import BroadcastRecord
from app.schemas.broadcast import BroadcastCreate, BroadcastUpdate


class CRUDBroadcast(CRUDBase[BroadcastRecord, BroadcastCreate, BroadcastUpdate]):
    """
    播报CRUD类
    """

    async def get_by_intersection(
        self,
        db: AsyncSession,
        intersection_id: str,
        skip: int = 0,
        limit: int = 50
    ) -> List[BroadcastRecord]:
        """
        获取路口的播报记录
        """
        result = await db.execute(
            select(BroadcastRecord)
            .where(BroadcastRecord.intersection_id == intersection_id)
            .order_by(BroadcastRecord.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_by_device(
        self,
        db: AsyncSession,
        device_id: str,
        skip: int = 0,
        limit: int = 50
    ) -> List[BroadcastRecord]:
        """
        获取设备的播报记录
        """
        result = await db.execute(
            select(BroadcastRecord)
            .where(BroadcastRecord.device_id == device_id)
            .order_by(BroadcastRecord.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def count_by_intersection(
        self,
        db: AsyncSession,
        intersection_id: str
    ) -> int:
        """
        统计路口的播报记录数量
        """
        result = await db.execute(
            select(BroadcastRecord)
            .where(BroadcastRecord.intersection_id == intersection_id)
        )
        records = result.scalars().all()
        return len(records)

    async def update_status(
        self,
        db: AsyncSession,
        record_id: UUID,
        status: str,
        error_message: Optional[str] = None
    ) -> Optional[BroadcastRecord]:
        """
        更新播报状态
        """
        result = await db.execute(
            select(BroadcastRecord).where(BroadcastRecord.id == record_id)
        )
        record = result.scalars().first()

        if record:
            record.status = status
            if status == "sent":
                record.sent_at = datetime.now()
            if error_message:
                record.error_message = error_message
            await db.commit()
            await db.refresh(record)

        return record


broadcast = CRUDBroadcast(BroadcastRecord)
