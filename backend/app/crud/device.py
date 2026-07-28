"""
设备 CRUD 操作

提供设备的增删改查功能，支持多路口管理和RTSP流配置。
"""
import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from urllib.parse import urlparse
from uuid import UUID, uuid4
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, or_
from sqlalchemy.orm import selectinload

from app.models.device import (
    Device, DeviceIntersection, DeviceRTSPStream, 
    DeviceCommunicationLog, DeviceStatus, IntersectionRole,
    DeviceRoadMapping, DeviceCommand
)
from app.schemas.device import (
    DeviceCreate, DeviceUpdate, DeviceStatusUpdate,
    DeviceIntersectionCreate, DeviceIntersectionUpdate,
    RTSPStreamCreate, RTSPStreamUpdate,
    DeviceRegisterRequest, DeviceHeartbeatRequest,
    ManagedIntersection, RTSPStreamBase,
    DeviceRoadMappingCreate, DeviceRoadMappingUpdate,
    DeviceCommandCreate, DeviceCommandStatus, DeviceCommandAckStatus
)

logger = logging.getLogger(__name__)


def _normalize_rtsp_url(rtsp_url: Optional[str]) -> Optional[str]:
    if rtsp_url is None:
        return None
    normalized = rtsp_url.strip()
    return normalized or None


def _extract_stream_name_from_rtsp_url(rtsp_url: Optional[str]) -> Optional[str]:
    normalized = _normalize_rtsp_url(rtsp_url)
    if not normalized:
        return None

    try:
        parsed = urlparse(normalized)
    except ValueError:
        return None

    path_segments = [segment.strip() for segment in parsed.path.split("/") if segment.strip()]
    if not path_segments:
        return None

    return path_segments[-1]


class CRUDDevice:
    """设备 CRUD 操作类"""

    # ==================== 设备基础操作 ====================

    async def expire_stale_devices(self, db: AsyncSession, timeout_seconds: int = 90) -> int:
        cutoff = datetime.utcnow() - timedelta(seconds=timeout_seconds)
        result = await db.execute(
            update(Device)
            .where(Device.status == DeviceStatus.ONLINE.value)
            .where(or_(Device.last_heartbeat.is_(None), Device.last_heartbeat < cutoff))
            .values(status=DeviceStatus.OFFLINE.value)
        )
        if result.rowcount:
            await db.commit()
        return result.rowcount or 0

    async def create(self, db: AsyncSession, *, obj_in: DeviceCreate) -> Device:
        """创建设备"""
        db_obj = Device(
            id=obj_in.id,
            device_name=obj_in.device_name,
            device_type=obj_in.device_type,
            firmware_version=obj_in.firmware_version,
            hardware_info=obj_in.hardware_info,
            communication_mode=obj_in.communication_mode,
            mqtt_broker_url=obj_in.mqtt_broker_url,
            mqtt_topic_prefix=obj_in.mqtt_topic_prefix,
            ip_address=obj_in.ip_address,
            mac_address=obj_in.mac_address,
            latitude=obj_in.latitude,
            longitude=obj_in.longitude,
            address=obj_in.address,
            status=DeviceStatus.OFFLINE.value,
            registered_at=datetime.now()
        )
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        logger.info(f"创建设备: {obj_in.id}")
        return db_obj

    async def get(self, db: AsyncSession, *, device_id: str) -> Optional[Device]:
        """获取设备"""
        result = await db.execute(
            select(Device)
            .options(
                selectinload(Device.managed_intersections),
                selectinload(Device.rtsp_streams)
            )
            .where(Device.id == device_id)
        )
        return result.scalar_one_or_none()

    async def get_multi(
        self, db: AsyncSession, *, skip: int = 0, limit: int = 100,
        status: Optional[str] = None, device_type: Optional[str] = None
    ) -> List[Device]:
        """获取设备列表"""
        query = select(Device).options(
            selectinload(Device.managed_intersections),
            selectinload(Device.rtsp_streams)
        )

        if status:
            query = query.where(Device.status == status)
        if device_type:
            query = query.where(Device.device_type == device_type)

        query = query.offset(skip).limit(limit).order_by(Device.created_at.desc())
        result = await db.execute(query)
        return result.scalars().all()

    async def get_multi_by_ids(
        self, db: AsyncSession, *, ids: List[str],
        skip: int = 0, limit: int = 100,
        status: Optional[str] = None, device_type: Optional[str] = None
    ) -> List[Device]:
        """根据设备 ID 列表获取设备（用于按路口过滤场景）"""
        if not ids:
            return []
        query = select(Device).where(Device.id.in_(ids)).options(
            selectinload(Device.managed_intersections),
            selectinload(Device.rtsp_streams)
        )
        if status:
            query = query.where(Device.status == status)
        if device_type:
            query = query.where(Device.device_type == device_type)
        query = query.offset(skip).limit(limit).order_by(Device.created_at.desc())
        result = await db.execute(query)
        return result.scalars().all()

    async def update(
        self, db: AsyncSession, *, device_id: str, obj_in: DeviceUpdate
    ) -> Optional[Device]:
        """更新设备"""
        device = await self.get(db, device_id=device_id)
        if not device:
            return None
        
        update_data = obj_in.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(device, key, value)
        
        await db.commit()
        await db.refresh(device)
        logger.info(f"更新设备: {device_id}")
        return device

    async def delete(self, db: AsyncSession, *, device_id: str) -> bool:
        """删除设备（级联清理子表：streams / intersections / logs / road_mappings）"""
        # 先拉一次保证走 ORM 级联（cascade="all, delete-orphan" 在 model 上已配）
        from app.services.config_cache import config_cache
        device = await self.get(db, device_id=device_id)
        if not device:
            return False
        await db.delete(device)
        await db.commit()

        # 清理运行时缓存
        try:
            await config_cache.invalidate_devices()
        except Exception:
            pass

        logger.info(f"删除设备: {device_id}")
        return True

    async def update_status(
        self, db: AsyncSession, *, device_id: str, status_update: DeviceStatusUpdate
    ) -> Optional[Device]:
        """更新设备状态（心跳）"""
        device = await self.get(db, device_id=device_id)
        if not device:
            return None
        
        update_data = status_update.model_dump(exclude_unset=True)
        update_data['last_heartbeat'] = datetime.now()
        update_data['status'] = DeviceStatus.ONLINE.value
        
        # 处理路口状态更新
        if 'managed_intersections_status' in update_data:
            intersections_status = update_data.pop('managed_intersections_status')
            for status_info in intersections_status:
                await self.update_intersection_status(
                    db, device_id, status_info['intersection_id'], status_info
                )
        
        for key, value in update_data.items():
            setattr(device, key, value)
        
        # 更新设备状态为在线
        device.status = DeviceStatus.ONLINE.value
        
        await db.commit()
        await db.refresh(device)
        return device

    async def get_by_status(
        self, db: AsyncSession, *, status: str, skip: int = 0, limit: int = 100
    ) -> List[Device]:
        """按状态获取设备"""
        result = await db.execute(
            select(Device)
            .where(Device.status == status)
            .offset(skip).limit(limit)
        )
        return result.scalars().all()

    async def get_statistics(self, db: AsyncSession) -> Dict[str, int]:
        """获取设备统计"""
        result = await db.execute(
            select(
                func.count(Device.id).label('total'),
                func.count(Device.id).filter(Device.status == DeviceStatus.ONLINE.value).label('online'),
                func.count(Device.id).filter(Device.status == DeviceStatus.OFFLINE.value).label('offline'),
                func.count(Device.id).filter(Device.status == DeviceStatus.ERROR.value).label('error')
            )
        )
        row = result.one()
        return {
            'total': row.total or 0,
            'online': row.online or 0,
            'offline': row.offline or 0,
            'error': row.error or 0
        }

    # ==================== 设备注册 ====================

    async def register(
        self, db: AsyncSession, *, register_data: DeviceRegisterRequest
    ) -> Device:
        """设备注册（创建或更新）"""
        device = await self.get(db, device_id=register_data.device_id)
        
        if device:
            # 更新现有设备
            device.device_name = register_data.device_name or device.device_name
            device.device_type = register_data.device_type
            device.firmware_version = register_data.firmware_version or device.firmware_version
            if register_data.hardware_info:
                device.hardware_info = register_data.hardware_info.model_dump()
            if register_data.network:
                device.ip_address = register_data.network.ip
                device.mac_address = register_data.network.mac
                device.signal_strength = register_data.network.signal_strength
            if register_data.location:
                device.latitude = register_data.location.latitude
                device.longitude = register_data.location.longitude
                device.address = register_data.location.address
            device.status = DeviceStatus.ONLINE.value
            device.last_heartbeat = datetime.now()
        else:
            # 创建新设备
            # 将 Pydantic 模型转换为字典
            hardware_info_dict = register_data.hardware_info.model_dump() if register_data.hardware_info else None
            
            device = Device(
                id=register_data.device_id,
                device_name=register_data.device_name,
                device_type=register_data.device_type,
                firmware_version=register_data.firmware_version,
                hardware_info=hardware_info_dict,
                ip_address=register_data.network.ip if register_data.network else None,
                mac_address=register_data.network.mac if register_data.network else None,
                signal_strength=register_data.network.signal_strength if register_data.network else None,
                latitude=register_data.location.latitude if register_data.location else None,
                longitude=register_data.location.longitude if register_data.location else None,
                address=register_data.location.address if register_data.location else None,
                status=DeviceStatus.ONLINE.value,
                registered_at=datetime.now(),
                last_heartbeat=datetime.now()
            )
            db.add(device)
        
        await db.flush()
        
        # 路口绑定由管理界面单独处理，设备注册时不处理 managed_intersections
        # 设备查询自己绑定的路口应调用 GET /api/v1/devices/self/intersections
        
        # 处理RTSP流配置
        for stream in register_data.rtsp_streams:
            await self.create_or_update_stream(
                db, device_id=device.id,
                stream_data=stream
            )
        
        await db.commit()
        await db.refresh(device)
        logger.info(f"设备注册: {register_data.device_id}")
        return device

    # ==================== 设备路口关联操作 ====================

    async def bind_intersection(
        self, db: AsyncSession, *, device_id: str, intersection_id: str,
        role: str = IntersectionRole.PRIMARY.value,
        intersection_name: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None
    ) -> DeviceIntersection:
        """绑定路口到设备"""
        # 如果未提供路口名称，自动从路口表获取
        if not intersection_name:
            from app.models.intersection import Intersection
            result = await db.execute(
                select(Intersection).where(Intersection.id == intersection_id)
            )
            intersection_record = result.scalar_one_or_none()
            if intersection_record:
                intersection_name = intersection_record.name
        
        # 检查是否已存在
        result = await db.execute(
            select(DeviceIntersection)
            .where(
                DeviceIntersection.device_id == device_id,
                DeviceIntersection.intersection_id == intersection_id
            )
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            existing.role = role
            existing.intersection_name = intersection_name
            existing.status = "active"
            existing.last_active_time = datetime.now()
            if config:
                existing.extra_config = config
            await db.commit()
            await db.refresh(existing)
            return existing
        
        # 创建新绑定
        binding = DeviceIntersection(
            id=str(uuid4()),
            device_id=device_id,
            intersection_id=intersection_id,
            role=role,
            is_primary=(role == IntersectionRole.PRIMARY.value),
            intersection_name=intersection_name,
            status="active",
            extra_config=config
        )
        db.add(binding)
        await db.flush()
        await db.commit()
        await db.refresh(binding)
        logger.info(f"绑定路口: device={device_id}, intersection={intersection_id}, role={role}")
        return binding

    async def unbind_intersection(
        self, db: AsyncSession, *, device_id: str, intersection_id: str
    ) -> bool:
        """解绑路口"""
        result = await db.execute(
            delete(DeviceIntersection)
            .where(
                DeviceIntersection.device_id == device_id,
                DeviceIntersection.intersection_id == intersection_id
            )
        )
        await db.commit()
        if result.rowcount > 0:
            logger.info(f"解绑路口: device={device_id}, intersection={intersection_id}")
            return True
        return False

    async def get_device_intersections(
        self, db: AsyncSession, *, device_id: str
    ) -> List[DeviceIntersection]:
        """获取设备管理的路口列表"""
        result = await db.execute(
            select(DeviceIntersection)
            .where(DeviceIntersection.device_id == device_id)
            .where(DeviceIntersection.status == "active")
        )
        return result.scalars().all()

    async def get_intersection_devices(
        self, db: AsyncSession, *, intersection_id: str
    ) -> List[Device]:
        """获取管理指定路口的设备列表"""
        result = await db.execute(
            select(Device)
            .join(DeviceIntersection)
            .where(DeviceIntersection.intersection_id == intersection_id)
            .where(DeviceIntersection.status == "active")
        )
        return result.scalars().all()

    async def update_intersection_status(
        self, db: AsyncSession, device_id: str, intersection_id: str, status_data: Dict
    ) -> Optional[DeviceIntersection]:
        """更新路口状态"""
        result = await db.execute(
            select(DeviceIntersection)
            .where(
                DeviceIntersection.device_id == device_id,
                DeviceIntersection.intersection_id == intersection_id
            )
        )
        binding = result.scalar_one_or_none()
        
        if binding:
            binding.signal_status = status_data.get('signal_status')
            binding.camera_online = status_data.get('camera_online', True)
            binding.last_detection = status_data.get('last_detection')
            binding.last_active_time = datetime.now()
            await db.flush()
        
        return binding

    # ==================== RTSP流操作 ====================

    async def create_or_update_stream(
        self, db: AsyncSession, *, device_id: str, stream_data: RTSPStreamBase
    ) -> DeviceRTSPStream:
        """创建或更新RTSP流配置"""
        normalized_rtsp_url = _normalize_rtsp_url(stream_data.rtsp_url)
        resolved_stream_name = (stream_data.stream_name or _extract_stream_name_from_rtsp_url(normalized_rtsp_url))
        result = await db.execute(
            select(DeviceRTSPStream)
            .where(
                DeviceRTSPStream.device_id == device_id,
                DeviceRTSPStream.stream_id == stream_data.stream_id
            )
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            existing.stream_name = resolved_stream_name
            existing.intersection_id = stream_data.intersection_id
            existing.position = stream_data.position
            existing.rtsp_url = normalized_rtsp_url
            existing.resolution = stream_data.resolution
            existing.fps = stream_data.fps
            existing.status = "inactive"
            await db.flush()
            return existing
        
        stream = DeviceRTSPStream(
            id=str(uuid4()),
            device_id=device_id,
            stream_id=stream_data.stream_id,
            stream_name=resolved_stream_name,
            intersection_id=stream_data.intersection_id,
            position=stream_data.position,
            rtsp_url=normalized_rtsp_url,
            resolution=stream_data.resolution,
            fps=stream_data.fps,
            status="inactive"
        )
        db.add(stream)
        await db.flush()
        logger.info(f"创建RTSP流: device={device_id}, stream={stream_data.stream_id}")
        return stream

    async def get_stream(
        self, db: AsyncSession, *, stream_id: str, device_id: Optional[str] = None
    ) -> Optional[DeviceRTSPStream]:
        """获取RTSP流"""
        query = select(DeviceRTSPStream).where(DeviceRTSPStream.stream_id == stream_id)
        if device_id:
            query = query.where(DeviceRTSPStream.device_id == device_id)
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_device_streams(
        self, db: AsyncSession, *, device_id: str
    ) -> List[DeviceRTSPStream]:
        """获取设备的所有RTSP流"""
        result = await db.execute(
            select(DeviceRTSPStream)
            .where(DeviceRTSPStream.device_id == device_id)
            .order_by(DeviceRTSPStream.created_at)
        )
        return result.scalars().all()

    async def update_stream(
        self, db: AsyncSession, *, stream_id: str, device_id: str, obj_in: RTSPStreamUpdate
    ) -> Optional[DeviceRTSPStream]:
        """更新RTSP流"""
        stream = await self.get_stream(db, stream_id=stream_id, device_id=device_id)
        if not stream:
            return None
        
        update_data = obj_in.model_dump(exclude_unset=True)
        if "rtsp_url" in update_data and isinstance(update_data["rtsp_url"], str):
            update_data["rtsp_url"] = update_data["rtsp_url"].strip()
        if not update_data.get("stream_name") and update_data.get("rtsp_url"):
            update_data["stream_name"] = _extract_stream_name_from_rtsp_url(update_data["rtsp_url"])
        for key, value in update_data.items():
            setattr(stream, key, value)
        
        await db.commit()
        await db.refresh(stream)
        logger.info(f"更新RTSP流: stream_id={stream_id}")
        return stream

    async def update_stream_status(
        self, db: AsyncSession, *, stream_id: str, device_id: str,
        status: str, error_message: Optional[str] = None
    ) -> Optional[DeviceRTSPStream]:
        """更新流状态"""
        stream = await self.get_stream(db, stream_id=stream_id, device_id=device_id)
        if not stream:
            return None
        
        stream.status = status
        stream.error_message = error_message
        stream.last_frame_time = datetime.now()
        
        if status == "active":
            stream.frame_count += 1
        elif status == "error":
            stream.error_count += 1
        
        await db.commit()
        return stream

    async def delete_stream(
        self, db: AsyncSession, *, stream_id: str, device_id: str
    ) -> bool:
        """删除RTSP流"""
        result = await db.execute(
            delete(DeviceRTSPStream)
            .where(
                DeviceRTSPStream.stream_id == stream_id,
                DeviceRTSPStream.device_id == device_id
            )
        )
        await db.commit()
        if result.rowcount > 0:
            logger.info(f"删除RTSP流: stream_id={stream_id}")
            return True
        return False

    # ==================== 通信日志操作 ====================

    async def log_communication(
        self, db: AsyncSession, *, device_id: str,
        log_type: str, direction: str, command: Optional[str] = None,
        payload: Optional[Dict] = None, result: Optional[str] = None,
        error_message: Optional[str] = None, ip_address: Optional[str] = None,
        response_time_ms: Optional[int] = None
    ) -> DeviceCommunicationLog:
        """记录通信日志"""
        log = DeviceCommunicationLog(
            id=str(uuid4()),
            device_id=device_id,
            log_type=log_type,
            direction=direction,
            command=command,
            payload=payload,
            result=result,
            error_message=error_message,
            ip_address=ip_address,
            response_time_ms=response_time_ms
        )
        db.add(log)
        await db.commit()
        return log

    async def get_communication_logs(
        self, db: AsyncSession, *, device_id: str,
        log_type: Optional[str] = None, skip: int = 0, limit: int = 100
    ) -> List[DeviceCommunicationLog]:
        """获取通信日志"""
        query = select(DeviceCommunicationLog)
        
        filters = [DeviceCommunicationLog.device_id == device_id]
        if log_type:
            filters.append(DeviceCommunicationLog.log_type == log_type)
        
        query = query.where(*filters).order_by(DeviceCommunicationLog.timestamp.desc())
        query = query.offset(skip).limit(limit)
        
        result = await db.execute(query)
        return result.scalars().all()

    # ==================== 道路映射操作 ====================

    async def create_road_mapping(
        self, db: AsyncSession, *, obj_in: DeviceRoadMappingCreate
    ) -> DeviceRoadMapping:
        """创建道路映射"""
        mapping = DeviceRoadMapping(
            id=str(uuid4()),
            device_id=obj_in.device_id,
            intersection_id=obj_in.intersection_id,
            road_id=obj_in.road_id,
            device_road_key=obj_in.device_road_key,
            direction=obj_in.direction,
            description=obj_in.description,
            extra_config=obj_in.extra_config,
            status="active"
        )
        db.add(mapping)
        await db.commit()
        await db.refresh(mapping)
        logger.info(
            f"创建道路映射: device={obj_in.device_id}, "
            f"road={obj_in.road_id}, key={obj_in.device_road_key}"
        )
        return mapping

    async def get_road_mapping(
        self, db: AsyncSession, *, mapping_id: str
    ) -> Optional[DeviceRoadMapping]:
        """获取道路映射"""
        result = await db.execute(
            select(DeviceRoadMapping)
            .where(DeviceRoadMapping.id == mapping_id)
        )
        return result.scalar_one_or_none()

    async def get_road_mappings(
        self, db: AsyncSession, *, device_id: str, intersection_id: Optional[str] = None
    ) -> List[DeviceRoadMapping]:
        """获取设备的所有道路映射"""
        query = select(DeviceRoadMapping).where(
            DeviceRoadMapping.device_id == device_id
        )
        if intersection_id:
            query = query.where(DeviceRoadMapping.intersection_id == intersection_id)
        query = query.order_by(DeviceRoadMapping.created_at.desc())
        
        result = await db.execute(query)
        return result.scalars().all()

    async def get_device_road_key_to_system_mapping(
        self, db: AsyncSession, *, device_id: str, intersection_id: str
    ) -> Dict[str, str]:
        """获取设备道路标识到系统道路ID的映射字典
        
        Returns:
            Dict[str, str]: {device_road_key: road_id}
        """
        mappings = await self.get_road_mappings(
            db, device_id=device_id, intersection_id=intersection_id
        )
        return {m.device_road_key: m.road_id for m in mappings}

    async def update_road_mapping(
        self, db: AsyncSession, *, mapping_id: str, obj_in: DeviceRoadMappingUpdate
    ) -> Optional[DeviceRoadMapping]:
        """更新道路映射"""
        result = await db.execute(
            select(DeviceRoadMapping)
            .where(DeviceRoadMapping.id == mapping_id)
        )
        mapping = result.scalar_one_or_none()
        
        if mapping:
            update_data = obj_in.model_dump(exclude_unset=True)
            for field, value in update_data.items():
                setattr(mapping, field, value)
            mapping.updated_at = datetime.now()
            await db.commit()
            await db.refresh(mapping)
            logger.info(f"更新道路映射: id={mapping_id}")
        
        return mapping

    async def delete_road_mapping(
        self, db: AsyncSession, *, mapping_id: str
    ) -> bool:
        """删除道路映射"""
        result = await db.execute(
            delete(DeviceRoadMapping)
            .where(DeviceRoadMapping.id == mapping_id)
        )
        await db.commit()
        if result.rowcount > 0:
            logger.info(f"删除道路映射: id={mapping_id}")
            return True
        return False

    async def bind_road_to_device(
        self, db: AsyncSession, *, device_id: str, intersection_id: str,
        road_id: str, device_road_key: str, direction: Optional[str] = None
    ) -> DeviceRoadMapping:
        """绑定道路到设备"""
        # 检查是否已存在
        result = await db.execute(
            select(DeviceRoadMapping)
            .where(
                DeviceRoadMapping.device_id == device_id,
                DeviceRoadMapping.intersection_id == intersection_id,
                DeviceRoadMapping.road_id == road_id
            )
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            # 更新现有映射
            existing.device_road_key = device_road_key
            existing.direction = direction
            existing.status = "active"
            existing.updated_at = datetime.now()
            await db.commit()
            await db.refresh(existing)
            return existing
        
        # 创建新映射
        mapping = DeviceRoadMapping(
            id=str(uuid4()),
            device_id=device_id,
            intersection_id=intersection_id,
            road_id=road_id,
            device_road_key=device_road_key,
            direction=direction,
            status="active"
        )
        db.add(mapping)
        await db.commit()
        await db.refresh(mapping)
        logger.info(
            f"绑定道路: device={device_id}, intersection={intersection_id}, "
            f"road={road_id}, key={device_road_key}"
        )
        return mapping

    async def unbind_road_from_device(
        self, db: AsyncSession, *, device_id: str, road_id: str, intersection_id: str
    ) -> bool:
        """解绑道路"""
        result = await db.execute(
            delete(DeviceRoadMapping)
            .where(
                DeviceRoadMapping.device_id == device_id,
                DeviceRoadMapping.intersection_id == intersection_id,
                DeviceRoadMapping.road_id == road_id
            )
        )
        await db.commit()
        if result.rowcount > 0:
            logger.info(f"解绑道路: device={device_id}, road={road_id}")
            return True
        return False


# 创建 CRUD 实例
device_crud = CRUDDevice()


# ==================== 设备命令 CRUD ====================

class CRUDDeviceCommand:
    """设备命令 CRUD 操作类"""

    TERMINAL_STATUSES = {"executed", "failed", "expired", "cancelled"}
    ACKABLE_STATUSES = {"pending", "acked"}

    async def create_command(
        self, db: AsyncSession, *, device_id: str, command: str,
        params: Optional[Dict[str, Any]] = None, priority: int = 5,
        expired_seconds: int = 300
    ) -> DeviceCommand:
        """创建设备命令"""
        cmd = DeviceCommand(
            id=str(uuid4()),
            device_id=device_id,
            command=command,
            params=params or {},
            priority=priority,
            status="pending",
            expired_at=datetime.now() + timedelta(seconds=expired_seconds)
        )
        db.add(cmd)
        await db.commit()
        await db.refresh(cmd)
        logger.info(f"创建命令: device={device_id}, command={command}, id={cmd.id}")
        return cmd

    async def expire_pending_commands(self, db: AsyncSession, *, device_id: Optional[str] = None) -> int:
        """将已过期的待执行命令标记为 expired"""
        query = (
            update(DeviceCommand)
            .where(
                DeviceCommand.status.in_(["pending", "acked"]),
                DeviceCommand.expired_at.is_not(None),
                DeviceCommand.expired_at < datetime.now()
            )
            .values(status="expired")
        )
        if device_id:
            query = query.where(DeviceCommand.device_id == device_id)

        result = await db.execute(query)
        await db.commit()
        return result.rowcount or 0

    async def get_pending_commands(
        self, db: AsyncSession, *, device_id: str, limit: int = 10
    ) -> List[DeviceCommand]:
        """获取设备待执行的命令"""
        await self.expire_pending_commands(db, device_id=device_id)

        result = await db.execute(
            select(DeviceCommand)
            .where(
                DeviceCommand.device_id == device_id,
                DeviceCommand.status == "pending"
            )
            .order_by(DeviceCommand.priority.desc(), DeviceCommand.created_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_command(self, db: AsyncSession, *, command_id: str) -> Optional[DeviceCommand]:
        """获取单个命令"""
        result = await db.execute(
            select(DeviceCommand).where(DeviceCommand.id == command_id)
        )
        return result.scalar_one_or_none()

    async def ack_command(
        self, db: AsyncSession, *, command_id: str,
        status: DeviceCommandAckStatus, result: Optional[str] = None, error_message: Optional[str] = None
    ) -> Optional[DeviceCommand]:
        """确认命令执行结果，支持 ACK 幂等处理"""
        command = await self.get_command(db, command_id=command_id)
        if not command:
            return None

        if command.status in self.TERMINAL_STATUSES:
            return command

        now = datetime.now()
        update_data: Dict[str, Any] = {
            "status": status,
            "executed_at": now
        }
        if result is not None:
            update_data["result"] = result
        if error_message is not None:
            update_data["error_message"] = error_message

        if command.status == status:
            if result is not None and command.result != result:
                await db.execute(
                    update(DeviceCommand)
                    .where(DeviceCommand.id == command_id)
                    .values(**update_data)
                )
                await db.commit()
                return await self.get_command(db, command_id=command_id)
            return command

        if command.status not in self.ACKABLE_STATUSES:
            return command

        if command.status == "acked" and status == "acked":
            return command

        await db.execute(
            update(DeviceCommand)
            .where(DeviceCommand.id == command_id)
            .values(**update_data)
        )
        await db.commit()

        return await self.get_command(db, command_id=command_id)

    async def cancel_command(self, db: AsyncSession, *, command_id: str) -> Optional[DeviceCommand]:
        """取消未完成命令"""
        command = await self.get_command(db, command_id=command_id)
        if not command or command.status in self.TERMINAL_STATUSES:
            return command

        await db.execute(
            update(DeviceCommand)
            .where(DeviceCommand.id == command_id)
            .values(status="cancelled", executed_at=datetime.now())
        )
        await db.commit()
        return await self.get_command(db, command_id=command_id)

    async def create(
        self, db: AsyncSession, *, obj_in: DeviceCommandCreate
    ) -> DeviceCommand:
        """创建设备命令（Schema版本）"""
        return await self.create_command(
            db,
            device_id=obj_in.device_id,
            command=obj_in.command,
            params=obj_in.params,
            priority=obj_in.priority,
            expired_seconds=obj_in.expired_seconds
        )


# 创建 CRUD 实例
device_command_crud = CRUDDeviceCommand()
