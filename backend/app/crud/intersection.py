"""
路口CRUD操作
"""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.crud.base import CRUDBase
from app.models.intersection import Intersection, Road, Lane, Camera
from app.schemas.intersection import (
    IntersectionCreate, IntersectionUpdate,
    RoadCreate, RoadUpdate,
    LaneCreate, LaneUpdate,
    CameraCreate, CameraUpdate
)
from app.utils.geo import calculate_road_length_auto


class CRUDIntersection(CRUDBase[Intersection, IntersectionCreate, IntersectionUpdate]):
    """
    路口CRUD类
    """

    async def get_by_type(self, db: AsyncSession, *, intersection_type: str, skip: int = 0, limit: int = 100) -> List[Intersection]:
        """
        根据类型获取路口列表
        """
        result = await db.execute(
            select(Intersection)
            .where(Intersection.type == intersection_type)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_active(self, db: AsyncSession, *, skip: int = 0, limit: int = 100) -> List[Intersection]:
        """
        获取活跃的路口
        """
        result = await db.execute(
            select(Intersection)
            .where(Intersection.status == "active")
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()


class CRUDRoad(CRUDBase[Road, RoadCreate, RoadUpdate]):
    """
    道路CRUD类
    """

    async def get_by_intersection(self, db: AsyncSession, *, intersection_id: str) -> List[Road]:
        """
        根据路口获取道路列表
        """
        result = await db.execute(
            select(Road)
            .where(
                (Road.start_intersection_id == intersection_id) |
                (Road.end_intersection_id == intersection_id)
            )
        )
        return result.scalars().all()

    async def get_by_type(self, db: AsyncSession, *, road_type: str, skip: int = 0, limit: int = 100) -> List[Road]:
        """
        根据类型获取道路列表
        """
        result = await db.execute(
            select(Road)
            .where(Road.type == road_type)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def update_congestion(self, db: AsyncSession, *, road_id: str, congestion_level: float) -> Optional[Road]:
        """
        更新道路拥堵程度
        """
        result = await db.execute(select(Road).where(Road.id == road_id))
        road = result.scalars().first()
        if road:
            road.congestion_level = congestion_level
            await db.commit()
            await db.refresh(road)
        return road

    async def _calculate_length_from_data(
        self,
        db: AsyncSession,
        coordinates: Optional[List[dict]],
        start_intersection_id: Optional[str],
        end_intersection_id: Optional[str]
    ) -> Optional[float]:
        """
        根据道路数据计算长度

        优先使用中间坐标点 + 端点路口坐标综合计算
        """
        # 获取端点路口坐标
        start_lat, start_lon = None, None
        end_lat, end_lon = None, None

        if start_intersection_id:
            result = await db.execute(select(Intersection).where(Intersection.id == start_intersection_id))
            start_intersection_obj = result.scalars().first()
            if start_intersection_obj and start_intersection_obj.latitude and start_intersection_obj.longitude:
                start_lat = float(start_intersection_obj.latitude)
                start_lon = float(start_intersection_obj.longitude)

        if end_intersection_id:
            result = await db.execute(select(Intersection).where(Intersection.id == end_intersection_id))
            end_intersection_obj = result.scalars().first()
            if end_intersection_obj and end_intersection_obj.latitude and end_intersection_obj.longitude:
                end_lat = float(end_intersection_obj.latitude)
                end_lon = float(end_intersection_obj.longitude)

        return calculate_road_length_auto(
            coordinates=coordinates,
            start_intersection={'latitude': start_lat, 'longitude': start_lon} if start_lat else None,
            end_intersection={'latitude': end_lat, 'longitude': end_lon} if end_lat else None
        )

    async def create(self, db: AsyncSession, *, obj_in: RoadCreate) -> Road:
        """
        创建道路时自动计算长度
        """
        obj_data = obj_in.model_dump()

        # 如果没有提供长度，尝试自动计算
        if not obj_data.get('length'):
            calculated_length = await self._calculate_length_from_data(
                db=db,
                coordinates=obj_data.get('coordinates'),
                start_intersection_id=obj_data.get('start_intersection_id'),
                end_intersection_id=obj_data.get('end_intersection_id')
            )
            if calculated_length:
                obj_data['length'] = calculated_length
                print(f"[CRUD] 自动计算道路 {obj_in.id} 长度: {calculated_length:.2f} 米")

        # coordinates 保持 list 格式，让 SQLAlchemy JSON 列自动处理
        road = Road(**obj_data)
        db.add(road)
        await db.commit()
        await db.refresh(road)
        return road

    async def update(self, db: AsyncSession, *, db_obj: Road, obj_in: RoadUpdate) -> Road:
        """
        更新道路时自动重新计算长度
        """
        update_data = obj_in.model_dump(exclude_unset=True)

        # 如果坐标或路口发生了变化，重新计算长度
        coords_changed = 'coordinates' in update_data
        start_changed = 'start_intersection_id' in update_data
        end_changed = 'end_intersection_id' in update_data

        if coords_changed or start_changed or end_changed:
            # 使用更新后的值计算长度
            new_coordinates = update_data.get('coordinates', db_obj.coordinates)
            new_start_id = update_data.get('start_intersection_id', db_obj.start_intersection_id)
            new_end_id = update_data.get('end_intersection_id', db_obj.end_intersection_id)

            # 解析 coordinates（如果是 JSON 字符串）
            if isinstance(new_coordinates, str):
                import json
                new_coordinates = json.loads(new_coordinates) if new_coordinates else None

            calculated_length = await self._calculate_length_from_data(
                db=db,
                coordinates=new_coordinates,
                start_intersection_id=new_start_id,
                end_intersection_id=new_end_id
            )

            if calculated_length and not update_data.get('length'):
                update_data['length'] = calculated_length
                print(f"[CRUD] 重新计算道路 {db_obj.id} 长度: {calculated_length:.2f} 米")

        # 调用父类的 update 方法处理其他字段更新
        return await super().update(db, db_obj=db_obj, obj_in=update_data)


class CRUDLane(CRUDBase[Lane, LaneCreate, LaneUpdate]):
    """
    车道CRUD类
    """

    async def get_by_road(self, db: AsyncSession, *, road_id: str) -> List[Lane]:
        """
        根据道路获取车道列表
        """
        result = await db.execute(
            select(Lane)
            .where(Lane.road_id == road_id)
            .order_by(Lane.lane_number)
        )
        return result.scalars().all()

    async def get_active_lanes(self, db: AsyncSession, *, road_id: str) -> List[Lane]:
        """
        获取道路的活跃车道
        """
        result = await db.execute(
            select(Lane)
            .where((Lane.road_id == road_id) & (Lane.is_active == True))
            .order_by(Lane.lane_number)
        )
        return result.scalars().all()


class CRUDCamera(CRUDBase[Camera, CameraCreate, CameraUpdate]):
    """
    摄像头CRUD类
    """

    async def get_by_intersection(self, db: AsyncSession, *, intersection_id: str) -> List[Camera]:
        """
        根据路口获取摄像头列表
        """
        result = await db.execute(
            select(Camera).where(Camera.intersection_id == intersection_id)
        )
        return result.scalars().all()

    async def get_by_road(self, db: AsyncSession, *, road_id: str) -> List[Camera]:
        """
        根据道路获取摄像头列表
        """
        result = await db.execute(
            select(Camera).where(Camera.road_id == road_id)
        )
        return result.scalars().all()

    async def get_online_cameras(self, db: AsyncSession, *, skip: int = 0, limit: int = 100) -> List[Camera]:
        """
        获取在线摄像头
        """
        result = await db.execute(
            select(Camera)
            .where(Camera.status == "online")
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def update_heartbeat(self, db: AsyncSession, *, camera_id: str) -> Optional[Camera]:
        """
        更新摄像头心跳时间
        """
        result = await db.execute(select(Camera).where(Camera.id == camera_id))
        camera = result.scalars().first()
        if camera:
            camera.last_heartbeat = datetime.now(timezone.utc)
            camera.status = "online"
            await db.commit()
            await db.refresh(camera)
        return camera

    async def mark_stale_offline(
        self,
        db: AsyncSession,
        cameras: List[Camera],
        timeout_seconds: int = 90,
    ) -> List[Camera]:
        """
        标记过期的摄像头（基于心跳超时）。

        注意：不再自动修改用户手动设置的状态。
        设备心跳会通过 /cameras/{camera_id}/heartbeat 接口自动更新状态。
        """
        now = datetime.now(timezone.utc)
        # 只标记内存中的对象，不提交到数据库
        for camera in cameras:
            heartbeat = camera.last_heartbeat
            if heartbeat and heartbeat.tzinfo is None:
                heartbeat = heartbeat.replace(tzinfo=timezone.utc)
            # 计算 stale 状态但不修改 camera.status
            stale = heartbeat is None or (now - heartbeat).total_seconds() > timeout_seconds
            # 如果需要使用 stale 状态，可以设置一个临时属性
            camera._stale = stale
        return cameras


# 创建CRUD实例
intersection = CRUDIntersection(Intersection)
road = CRUDRoad(Road)
lane = CRUDLane(Lane)
camera = CRUDCamera(Camera)
