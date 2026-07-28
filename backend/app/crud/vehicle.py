"""
车辆CRUD操作
"""
from datetime import datetime
from typing import Dict, List, Optional
from app.utils.time import beijing_now
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_, or_, func

from app.crud.base import CRUDBase
from app.models.vehicle import Vehicle, TrafficFlowData, VehiclePassage
from app.schemas.vehicle import (
    VehicleCreate, VehicleUpdate,
    TrafficFlowDataCreate,
    VehiclePassageCreate
)


class CRUDVehicle(CRUDBase[Vehicle, VehicleCreate, VehicleUpdate]):
    """
    车辆CRUD类
    """

    async def get_by_license_plate(self, db: AsyncSession, *, license_plate: str) -> Optional[Vehicle]:
        """
        根据车牌号获取车辆
        """
        result = await db.execute(
            select(Vehicle).where(Vehicle.license_plate == license_plate)
        )
        return result.scalars().first()

    async def get_by_type(self, db: AsyncSession, *, vehicle_type: str, skip: int = 0, limit: int = 100) -> List[Vehicle]:
        """
        根据车辆类型获取车辆列表
        """
        result = await db.execute(
            select(Vehicle)
            .where(Vehicle.type == vehicle_type)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_dangerous_vehicles(self, db: AsyncSession, *, skip: int = 0, limit: int = 100) -> List[Vehicle]:
        """
        获取危险品车辆
        """
        result = await db.execute(
            select(Vehicle)
            .where(Vehicle.is_dangerous == True)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_high_priority_vehicles(self, db: AsyncSession, *, min_priority: int = 8, skip: int = 0, limit: int = 100) -> List[Vehicle]:
        """
        获取高优先级车辆
        """
        result = await db.execute(
            select(Vehicle)
            .where(Vehicle.priority_level >= min_priority)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def update_last_seen(self, db: AsyncSession, *, vehicle_id: UUID) -> Optional[Vehicle]:
        """
        更新车辆最后出现时间
        """
        from datetime import datetime
        result = await db.execute(select(Vehicle).where(Vehicle.id == vehicle_id))
        vehicle = result.scalars().first()
        if vehicle:
            vehicle.last_seen = datetime.now()
            await db.commit()
            await db.refresh(vehicle)
        return vehicle

    async def increment_violation_count(self, db: AsyncSession, *, vehicle_id: UUID) -> Optional[Vehicle]:
        """
        增加车辆违章次数
        """
        result = await db.execute(select(Vehicle).where(Vehicle.id == vehicle_id))
        vehicle = result.scalars().first()
        if vehicle:
            vehicle.violation_count += 1
            await db.commit()
            await db.refresh(vehicle)
        return vehicle


class CRUDTrafficFlowData(CRUDBase[TrafficFlowData, TrafficFlowDataCreate, dict]):
    """
    车流数据CRUD类
    """

    async def get_by_intersection(self, db: AsyncSession, *, intersection_id: str, skip: int = 0, limit: int = 100) -> List[TrafficFlowData]:
        """
        根据路口获取车流数据
        """
        result = await db.execute(
            select(TrafficFlowData)
            .where(TrafficFlowData.intersection_id == intersection_id)
            .order_by(TrafficFlowData.timestamp.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_by_camera(self, db: AsyncSession, *, camera_id: str, skip: int = 0, limit: int = 100) -> List[TrafficFlowData]:
        """
        根据摄像头获取车流数据
        """
        result = await db.execute(
            select(TrafficFlowData)
            .where(TrafficFlowData.camera_id == camera_id)
            .order_by(TrafficFlowData.timestamp.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_recent_data(self, db: AsyncSession, *, intersection_id: str, hours: int = 24) -> List[TrafficFlowData]:
        """
        获取最近几小时的车流数据
        """
        from datetime import timedelta, timezone
        # 获取北京时间范围，转换为 UTC 进行查询
        start_time_beijing = beijing_now() - timedelta(hours=hours)
        start_time = start_time_beijing.astimezone(timezone.utc)

        result = await db.execute(
            select(TrafficFlowData)
            .where(
                and_(
                    TrafficFlowData.intersection_id == intersection_id,
                    TrafficFlowData.timestamp >= start_time
                )
            )
            .order_by(TrafficFlowData.timestamp.desc())
        )
        return result.scalars().all()

    async def get_all_recent_data(self, db: AsyncSession, *, hours: int = 24) -> List[TrafficFlowData]:
        """
        获取最近几小时的所有车流数据（用于全局模型训练）
        """
        from datetime import timedelta, timezone
        # 获取北京时间范围，转换为 UTC 进行查询
        start_time_beijing = beijing_now() - timedelta(hours=hours)
        start_time = start_time_beijing.astimezone(timezone.utc)

        result = await db.execute(
            select(TrafficFlowData)
            .where(TrafficFlowData.timestamp >= start_time)
            .order_by(TrafficFlowData.timestamp.asc())
        )
        return result.scalars().all()

    async def get_average_flow(self, db: AsyncSession, *, intersection_id: str, start_time: datetime, end_time: datetime) -> Optional[float]:
        """
        获取时间段内的平均车流量
        """
        result = await db.execute(
            select(func.avg(func.cast(TrafficFlowData.detection_data['total_count'], type_=func.INTEGER)))
            .where(
                and_(
                    TrafficFlowData.intersection_id == intersection_id,
                    TrafficFlowData.timestamp.between(start_time, end_time)
                )
            )
        )
        return result.scalar()

    async def get_by_intersections_and_timerange(
        self, db: AsyncSession, *, intersection_ids: List[str], start_time: datetime, end_time: datetime
    ) -> List[TrafficFlowData]:
        """
        根据多个路口ID和时间范围获取车流数据
        """
        result = await db.execute(
            select(TrafficFlowData)
            .where(
                and_(
                    TrafficFlowData.intersection_id.in_(intersection_ids),
                    TrafficFlowData.timestamp.between(start_time, end_time)
                )
            )
            .order_by(TrafficFlowData.timestamp.asc())
        )
        return result.scalars().all()


class CRUDVehiclePassage(CRUDBase[VehiclePassage, VehiclePassageCreate, dict]):
    """
    车辆通行记录CRUD类
    """

    async def get_by_vehicle(self, db: AsyncSession, *, vehicle_id: UUID, skip: int = 0, limit: int = 100) -> List[VehiclePassage]:
        """
        根据车辆获取通行记录
        """
        result = await db.execute(
            select(VehiclePassage)
            .where(VehiclePassage.vehicle_id == vehicle_id)
            .order_by(VehiclePassage.timestamp.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_by_intersection(self, db: AsyncSession, *, intersection_id: str, skip: int = 0, limit: int = 100) -> List[VehiclePassage]:
        """
        根据路口获取通行记录
        """
        result = await db.execute(
            select(VehiclePassage)
            .where(VehiclePassage.intersection_id == intersection_id)
            .order_by(VehiclePassage.timestamp.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_recent_passages(self, db: AsyncSession, *, vehicle_id: UUID, hours: int = 24) -> List[VehiclePassage]:
        """
        获取车辆最近几小时的通行记录
        """
        from datetime import datetime, timedelta
        start_time = datetime.now() - timedelta(hours=hours)

        result = await db.execute(
            select(VehiclePassage)
            .where(
                and_(
                    VehiclePassage.vehicle_id == vehicle_id,
                    VehiclePassage.timestamp >= start_time
                )
            )
            .order_by(VehiclePassage.timestamp.desc())
        )
        return result.scalars().all()

    async def get_by_track_id(self, db: AsyncSession, *, track_id: str) -> List[VehiclePassage]:
        """
        根据轨迹ID获取通行记录
        """
        result = await db.execute(
            select(VehiclePassage)
            .where(VehiclePassage.track_id == track_id)
            .order_by(VehiclePassage.sequence.asc())
        )
        return result.scalars().all()

    async def get_vehicle_tracks(self, db: AsyncSession, *, vehicle_id: UUID, limit: int = 20) -> List[Dict]:
        """
        获取车辆的所有轨迹（一次出行 = 一个track）
        """
        # 获取所有唯一的 track_id，按最新时间排序
        result = await db.execute(
            select(
                VehiclePassage.track_id,
                func.max(VehiclePassage.timestamp).label("latest_time")
            )
            .where(
                and_(
                    VehiclePassage.vehicle_id == vehicle_id,
                    VehiclePassage.track_id.isnot(None)
                )
            )
            .group_by(VehiclePassage.track_id)
            .order_by(func.max(VehiclePassage.timestamp).desc())
            .limit(limit)
        )
        rows = result.all()
        track_ids = [row[0] for row in rows if row[0]]

        tracks = []
        for tid in track_ids:
            passages = await self.get_by_track_id(db, track_id=tid)
            if passages:
                tracks.append({
                    'track_id': tid,
                    'passages': passages,
                    'start_time': passages[0].timestamp,
                    'end_time': passages[-1].timestamp,
                    'point_count': len(passages),
                    'start_intersection_id': passages[0].intersection_id,
                    'end_intersection_id': passages[-1].intersection_id,
                })

        return tracks

    async def get_tracks_by_intersection_pair(
        self, db: AsyncSession, *,
        start_intersection_id: str,
        end_intersection_id: str,
        hours: int = 24
    ) -> List[Dict]:
        """
        获取特定起终点路口的轨迹（OD分析用）
        """
        from datetime import timedelta

        start_time = datetime.now() - timedelta(hours=hours)

        # 子查询：找到所有起点在 start_intersection_id 的 track_id
        result = await db.execute(
            select(VehiclePassage.track_id)
            .where(
                and_(
                    VehiclePassage.intersection_id == start_intersection_id,
                    VehiclePassage.sequence == 1,
                    VehiclePassage.timestamp >= start_time
                )
            )
        )
        start_track_ids = [row[0] for row in result.all() if row[0]]

        # 对于每个 track_id，找到终点
        tracks = []
        for tid in start_track_ids:
            passages = await self.get_by_track_id(db, track_id=tid)
            if passages and passages[-1].intersection_id == end_intersection_id:
                tracks.append({
                    'track_id': tid,
                    'passages': passages,
                    'duration': (passages[-1].timestamp - passages[0].timestamp).total_seconds(),
                    'point_count': len(passages)
                })

        return tracks

    async def get_active_tracks(self, db: AsyncSession, *, hours: int = 1) -> List[Dict]:
        """
        获取当前活跃的轨迹（最近N小时有更新的）
        """
        from datetime import timedelta
        from sqlalchemy import distinct

        start_time = datetime.now() - timedelta(hours=hours)

        # 获取最近更新的 track_id
        result = await db.execute(
            select(VehiclePassage.track_id, func.max(VehiclePassage.timestamp))
            .where(
                and_(
                    VehiclePassage.track_id.isnot(None),
                    VehiclePassage.timestamp >= start_time
                )
            )
            .group_by(VehiclePassage.track_id)
            .order_by(func.max(VehiclePassage.timestamp).desc())
        )

        active_tracks = []
        for row in result.all():
            track_id = row[0]
            last_update = row[1]
            passages = await self.get_by_track_id(db, track_id=track_id)
            if passages:
                active_tracks.append({
                    'track_id': track_id,
                    'vehicle_id': str(passages[0].vehicle_id),
                    'last_update': last_update,
                    'point_count': len(passages),
                    'current_intersection': passages[-1].intersection_id,
                    'start_intersection': passages[0].intersection_id,
                })

        return active_tracks

    async def create_passage_and_update_vehicle(self, db: AsyncSession, *, obj_in: VehiclePassageCreate) -> VehiclePassage:
        """
        创建通行记录并更新车辆最后出现时间
        """
        # 创建通行记录
        passage = await self.create(db, obj_in=obj_in)

        # 更新车辆最后出现时间
        await vehicle.update_last_seen(db, vehicle_id=obj_in.vehicle_id)

        return passage


# 创建CRUD实例
vehicle = CRUDVehicle(Vehicle)
traffic_flow_data = CRUDTrafficFlowData(TrafficFlowData)
vehicle_passage = CRUDVehiclePassage(VehiclePassage)
