"""
事故管理 API 端点
"""
import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core import deps
from app.models.incident import Incident, IncidentImage
from app.models.signal_control import SignalCommand
from app.schemas.incident import IncidentCreate, IncidentResolve, IncidentResponse
from app.services.signal_decision import SignalDecisionService

router = APIRouter()


def _public_media_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    marker = "/api/v1/"
    index = url.find(marker)
    return url[index:] if index >= 0 else url


logger = logging.getLogger(__name__)


class DeviceIncidentAlert(BaseModel):
    """设备事故报警"""
    device_id: str
    intersection_id: str
    road_id: Optional[str] = None
    incident_type: str
    severity: str = "medium"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    description: Optional[str] = None


@router.post("/", response_model=IncidentResponse)
async def create_incident(
    incident: IncidentCreate,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    创建事故记录
    """
    db_incident = Incident(
        intersection_id=incident.intersection_id,
        road_id=incident.road_id,
        incident_type=incident.incident_type,
        severity=incident.severity,
        latitude=incident.latitude,
        longitude=incident.longitude,
        description=incident.description,
        source=incident.source or "manual",
        estimated_duration=incident.estimated_duration,
        status="active",
        start_time=datetime.now()
    )
    db.add(db_incident)
    await db.commit()
    await db.refresh(db_incident)
    
    return db_incident


@router.get("/active")
async def get_active_incidents(
    intersection_id: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(deps.get_db),
):
    """获取活跃事故列表"""
    if intersection_id:
        incidents = await crud.incident.get_active_by_intersection(db, intersection_id)
    else:
        incidents = await crud.incident.get_all_active(db, skip=skip, limit=limit)

    return incidents


@router.get("/images")
async def get_incident_images(
    # 修复 (2026-07-17): 之前把 incident_id 强类型为 UUID,
    # FastAPI 对 query 参数会做严格校验, 当 DB 里实际存的是 str 复合键时会 422,
    # 前端 Promise.allSettled 静默吃掉错误, 导致 LiveDemo "事故检测" 永远显示占位图。
    incident_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """获取事故关联的图片列表"""
    from sqlalchemy import select

    try:
        incident_uuid = UUID(incident_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="incident_id 格式错误")

    stmt = select(IncidentImage).where(IncidentImage.incident_id == incident_uuid)
    result = await db.execute(stmt)
    images = result.scalars().all()

    return [
        {
            "id": str(img.id),
            "incident_id": str(img.incident_id) if img.incident_id else None,
            "file_name": img.file_name,
            "file_path": img.file_path,
            "file_url": _public_media_url(img.file_url),
            "file_size": img.file_size,
            "mime_type": img.mime_type,
            "camera_id": img.camera_id,
            "capture_time": img.capture_time.isoformat() if img.capture_time else None,
            "created_at": img.created_at.isoformat() if img.created_at else None,
        }
        for img in images
    ]


@router.get("/{incident_id}")
async def get_incident(
    incident_id: UUID,
    db: AsyncSession = Depends(deps.get_db),
):
    """获取事故详情"""
    incident = await db.get(Incident, incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="事故不存在")
    return incident


@router.patch("/{incident_id}/resolve")
async def resolve_incident(
    incident_id: UUID,
    resolve_data: IncidentResolve,
    db: AsyncSession = Depends(deps.get_db),
):
    """标记事故已解决"""
    incident = await crud.incident.resolve(
        db, incident_id, notes=resolve_data.notes
    )
    if not incident:
        raise HTTPException(status_code=404, detail="事故不存在")
    
    return {"status": "resolved", "incident_id": str(incident_id)}


@router.patch("/{incident_id}/status")
async def update_incident_status(
    incident_id: UUID,
    status: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """更新事故状态"""
    incident = await crud.incident.update_status(db, incident_id, status)
    if not incident:
        raise HTTPException(status_code=404, detail="事故不存在")
    
    return {"status": incident.status, "incident_id": str(incident_id)}


@router.post("/device-alert")
async def receive_device_alert(
    alert: DeviceIncidentAlert,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    接收设备上报的事故报警
    """
    incident = Incident(
        intersection_id=alert.intersection_id,
        road_id=alert.road_id,
        incident_type=alert.incident_type,
        severity=alert.severity,
        latitude=alert.latitude,
        longitude=alert.longitude,
        description=alert.description,
        source="device",
        start_time=datetime.now()
    )
    db.add(incident)
    await db.commit()
    await db.refresh(incident)
    
    return {
        "status": "ok",
        "incident_id": str(incident.id),
        "message": "事故已记录"
    }
