"""
HTTP 设备命令服务

统一负责将设备控制请求落到 device_commands 队列，供开发板通过 HTTP 轮询获取。
"""
import logging
import os
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core.config import settings
from app.models.device import Device, DeviceIntersection
from app.schemas.device import DeviceCommandAckRequest, DeviceCommandCreate
from app.services.signal_decision import SignalCommand

logger = logging.getLogger(__name__)


class DeviceCommandService:
    """统一的 HTTP 命令入队服务"""

    async def create_command(
        self,
        db: AsyncSession,
        *,
        device_id: str,
        command: str,
        params: Optional[Dict[str, Any]] = None,
        priority: int = 5,
        expired_seconds: int = 300,
        log_result: str = "queued"
    ):
        device = await crud.device.get(db, device_id=device_id)
        if not device:
            raise ValueError(f"设备不存在: {device_id}")

        command_obj = await crud.device_command.create(
            db,
            obj_in=DeviceCommandCreate(
                device_id=device_id,
                command=command,
                params=params or {},
                priority=priority,
                expired_seconds=expired_seconds,
            )
        )

        await crud.device.log_communication(
            db,
            device_id=device_id,
            log_type="control",
            direction="downlink",
            command=command,
            payload={
                "command_id": command_obj.id,
                "command": command,
                "params": params or {},
                "priority": priority,
                "expired_seconds": expired_seconds,
            },
            result=log_result,
        )
        return command_obj

    async def create_signal_command(
        self,
        db: AsyncSession,
        *,
        signal_command: SignalCommand,
        log_result: str = "queued"
    ):
        device = await self.get_active_device_by_intersection(
            db,
            intersection_id=signal_command.intersection_id,
        )
        if not device:
            raise ValueError(f"未找到管理路口 {signal_command.intersection_id} 的活跃设备")

        valid_seconds = signal_command.valid_seconds or 300
        priority = signal_command.priority or 5

        params = {
            "intersection_id": signal_command.intersection_id,
            "road_id": signal_command.road_id,
            "adjust_signal": signal_command.adjust_signal,
            "reason": signal_command.reason,
            "priority": priority,
            "valid_seconds": valid_seconds,
            "source": signal_command.source,
        }
        if signal_command.extra:
            params.update(signal_command.extra)

        return await self.create_command(
            db,
            device_id=device.id,
            command="adjust_signal",
            params=params,
            priority=priority,
            expired_seconds=valid_seconds,
            log_result=log_result,
        )

    async def create_clear_signal_command(
        self,
        db: AsyncSession,
        *,
        intersection_id: str,
        road_id: str,
        priority: int = 1,
        expired_seconds: int = 60,
    ):
        return await self.create_command_for_intersection(
            db,
            intersection_id=intersection_id,
            command="clear_signal",
            params={
                "intersection_id": intersection_id,
                "road_id": road_id,
                "adjust_signal": 0,
            },
            priority=priority,
            expired_seconds=expired_seconds,
        )

    async def create_command_for_intersection(
        self,
        db: AsyncSession,
        *,
        intersection_id: str,
        command: str,
        params: Optional[Dict[str, Any]] = None,
        priority: int = 5,
        expired_seconds: int = 300,
        log_result: str = "queued"
    ):
        device = await self.get_active_device_by_intersection(db, intersection_id=intersection_id)
        if not device:
            raise ValueError(f"未找到管理路口 {intersection_id} 的活跃设备")

        return await self.create_command(
            db,
            device_id=device.id,
            command=command,
            params=params,
            priority=priority,
            expired_seconds=expired_seconds,
            log_result=log_result,
        )

    async def get_active_device_by_intersection(self, db: AsyncSession, *, intersection_id: str) -> Optional[Device]:
        """
        查找路口下的主控设备（支持多设备绑定场景）

        选择策略:
        1. 优先 is_primary=True 的 active 绑定
        2. 否则取 bind_time 最早的 active 绑定
        3. 都找不到返回 None
        """
        control_intersection = settings.SC171_CONTROL_INTERSECTION_ID
        control_device_id = settings.SC171_CONTROL_DEVICE_ID
        if intersection_id == control_intersection:
            preferred = await crud.device.get(db, device_id=control_device_id)
            if preferred:
                return preferred

        result = await db.execute(
            select(Device)
            .join(DeviceIntersection, Device.id == DeviceIntersection.device_id)
            .where(DeviceIntersection.intersection_id == intersection_id)
            .where(DeviceIntersection.status == "active")
            .order_by(DeviceIntersection.is_primary.desc(), DeviceIntersection.bind_time.asc())
        )
        devices = result.scalars().all()
        return devices[0] if devices else None

    async def list_pending_commands(self, db: AsyncSession, *, device_id: str, limit: int = 10):
        return await crud.device_command.get_pending_commands(db, device_id=device_id, limit=limit)

    async def acknowledge_command(
        self,
        db: AsyncSession,
        *,
        device_id: str,
        command_id: str,
        ack: DeviceCommandAckRequest,
    ):
        command = await crud.device_command.get_command(db, command_id=command_id)
        if not command:
            raise ValueError("命令不存在")
        if command.device_id != device_id:
            raise PermissionError("命令不属于该设备")

        result_str = None if ack.result is None else __import__("json").dumps(ack.result, ensure_ascii=False)
        updated = await crud.device_command.ack_command(
            db,
            command_id=command_id,
            status=ack.status,
            result=result_str,
            error_message=ack.error_message,
        )

        await crud.device.log_communication(
            db,
            device_id=device_id,
            log_type="control",
            direction="uplink",
            command=command.command,
            payload={
                "command_id": command_id,
                "status": ack.status,
                "result": ack.result,
            },
            result=ack.status,
            error_message=ack.error_message,
        )
        return updated


device_command_service = DeviceCommandService()
