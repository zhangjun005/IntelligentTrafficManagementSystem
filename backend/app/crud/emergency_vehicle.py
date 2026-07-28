"""
紧急车辆CRUD操作
"""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.crud.base import CRUDBase
from app.models.emergency_vehicle import EmergencyVehicle
from app.schemas.emergency_vehicle import EmergencyVehicleCreate, EmergencyVehicleUpdate


class CRUDEmergencyVehicle(CRUDBase[EmergencyVehicle, EmergencyVehicleCreate, EmergencyVehicleUpdate]):
    """
    紧急车辆CRUD类
    """

    async def get_approaching(
        self,
        db: AsyncSession,
        intersection_id: str
    ) -> List[EmergencyVehicle]:
        """
        获取接近路口的紧急车辆
        """
        result = await db.execute(
            select(EmergencyVehicle)
            .where(
                EmergencyVehicle.intersection_id == intersection_id,
                EmergencyVehicle.status.in_(["approaching", "at_intersection"])
            )
            .order_by(EmergencyVehicle.priority_level.desc())
        )
        return result.scalars().all()

    async def get_all_approaching(
        self,
        db: AsyncSession,
        skip: int = 0,
        limit: int = 100
    ) -> List[EmergencyVehicle]:
        """
        获取所有接近中的紧急车辆
        """
        result = await db.execute(
            select(EmergencyVehicle)
            .where(EmergencyVehicle.status.in_(["approaching", "at_intersection"]))
            .order_by(EmergencyVehicle.priority_level.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def update_status(
        self,
        db: AsyncSession,
        vehicle_id: UUID,
        status: str
    ) -> Optional[EmergencyVehicle]:
        """
        更新紧急车辆状态
        """
        result = await db.execute(
            select(EmergencyVehicle).where(EmergencyVehicle.id == vehicle_id)
        )
        vehicle = result.scalars().first()
        
        if vehicle:
            vehicle.status = status
            if status in ["passed", "cancelled"]:
                vehicle.cleared_at = datetime.now()
            await db.commit()
            await db.refresh(vehicle)
        
        return vehicle

    async def get_by_plate(
        self,
        db: AsyncSession,
        plate_number: str
    ) -> Optional[EmergencyVehicle]:
        """
        根据车牌号获取紧急车辆
        """
        result = await db.execute(
            select(EmergencyVehicle)
            .where(
                EmergencyVehicle.plate_number == plate_number,
                EmergencyVehicle.status.in_(["approaching", "at_intersection"])
            )
        )
        return result.scalars().first()


emergency_vehicle = CRUDEmergencyVehicle(EmergencyVehicle)
