"""
语音播报 API 端点
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core import deps
from app.schemas.broadcast import (
    BroadcastCreate,
    BroadcastRecordResponse,
    BroadcastSendResponse,
)
from app.services.device_command_service import device_command_service

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/send", response_model=BroadcastSendResponse)
async def send_broadcast(
    broadcast_data: BroadcastCreate,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    发送语音播报到设备

    通过 HTTP 命令系统（device_command_service）下发到管理指定路口的设备。
    """
    try:
        # 1. 创建播报记录
        record = await crud.broadcast.create(db, obj_in=broadcast_data)

        # 2. 通过 HTTP 命令系统下发 text_to_speech 命令
        try:
            command = await device_command_service.create_command_for_intersection(
                db,
                intersection_id=broadcast_data.intersection_id,
                command="text_to_speech",
                params={
                    "intersection_id": broadcast_data.intersection_id,
                    "text": broadcast_data.text,
                    "volume": broadcast_data.volume,
                    "repeat": broadcast_data.repeat,
                },
                priority=5,
                expired_seconds=300,
                log_result="queued",
            )
        except ValueError as e:
            # 设备未找到
            await crud.broadcast.update_status(
                db, record.id, "failed", str(e)
            )
            return BroadcastSendResponse(
                success=False,
                record_id=record.id,
                message=str(e)
            )

        # 3. 更新播报记录：关联命令 ID，标记已发送
        from app.models.broadcast import BroadcastRecord
        record.command_id = command.id
        record.status = "sent"
        record.sent_at = datetime.now(timezone.utc)
        await db.commit()

        logger.info(f"[Broadcast] 播报已发送: {record.id} -> cmd={command.id}")
        return BroadcastSendResponse(
            success=True,
            record_id=record.id,
            device_id=command.device_id,
            message="播报发送成功"
        )
            
    except Exception as e:
        logger.error(f"[Broadcast] 发送播报异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"发送播报失败: {str(e)}")


@router.get("/history", response_model=list[BroadcastRecordResponse])
async def get_broadcast_history(
    intersection_id: str = Query(..., description="路口ID"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取路口的播报历史记录
    """
    records = await crud.broadcast.get_by_intersection(
        db, intersection_id=intersection_id, skip=skip, limit=limit
    )
    return records


@router.get("/status/{record_id}", response_model=BroadcastRecordResponse)
async def get_broadcast_status(
    record_id: UUID,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取播报记录状态
    """
    record = await crud.broadcast.get(db, id=record_id)
    if not record:
        raise HTTPException(status_code=404, detail="播报记录不存在")
    return record


@router.patch("/status/{record_id}", response_model=BroadcastRecordResponse)
async def update_broadcast_status(
    record_id: UUID,
    status: str = Query(..., description="状态: pending/sent/failed"),
    error_message: Optional[str] = None,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    更新播报记录状态（设备回调使用）
    """
    record = await crud.broadcast.update_status(
        db, record_id, status, error_message
    )
    if not record:
        raise HTTPException(status_code=404, detail="播报记录不存在")
    return record
