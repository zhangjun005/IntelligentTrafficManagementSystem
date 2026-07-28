"""
事故CRUD操作
"""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.crud.base import CRUDBase
from app.models.incident import Incident
from app.schemas.incident import IncidentCreate, IncidentUpdate


class CRUDIncident(CRUDBase[Incident, IncidentCreate, IncidentUpdate]):
    """
    事故CRUD类
    """

    async def get_active_by_intersection(
        self,
        db: AsyncSession,
        intersection_id: str
    ) -> List[Incident]:
        """
        获取路口的活跃事故
        """
        result = await db.execute(
            select(Incident)
            .where(
                Incident.intersection_id == intersection_id,
                Incident.status == "active"
            )
            .order_by(Incident.start_time.desc())
        )
        return result.scalars().all()

    async def get_all_active(
        self,
        db: AsyncSession,
        skip: int = 0,
        limit: int = 100
    ) -> List[Incident]:
        """
        获取所有活跃事故
        """
        result = await db.execute(
            select(Incident)
            .where(Incident.status == "active")
            .order_by(Incident.start_time.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_by_severity(
        self,
        db: AsyncSession,
        severity: str,
        active_only: bool = True
    ) -> List[Incident]:
        """
        按严重程度获取事故
        """
        query = select(Incident).where(Incident.severity == severity)
        if active_only:
            query = query.where(Incident.status == "active")
        
        result = await db.execute(query)
        return result.scalars().all()

    async def resolve(
        self,
        db: AsyncSession,
        incident_id: UUID,
        notes: Optional[str] = None
    ) -> Optional[Incident]:
        """
        解决事故
        """
        result = await db.execute(
            select(Incident).where(Incident.id == incident_id)
        )
        incident = result.scalars().first()
        
        if incident:
            incident.status = "resolved"
            incident.end_time = datetime.now()
            if notes:
                incident.description = (incident.description or "") + f"\n[解决备注] {notes}"
            await db.commit()
            await db.refresh(incident)
        
        return incident

    async def update_status(
        self,
        db: AsyncSession,
        incident_id: UUID,
        status: str
    ) -> Optional[Incident]:
        """
        更新事故状态
        """
        result = await db.execute(
            select(Incident).where(Incident.id == incident_id)
        )
        incident = result.scalars().first()
        
        if incident:
            incident.status = status
            if status == "resolved":
                incident.end_time = datetime.now()
            await db.commit()
            await db.refresh(incident)
        
        return incident


incident = CRUDIncident(Incident)
