"""
紧急车辆 API 端点
"""
import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core import deps
from app.schemas.emergency_vehicle import (
    EmergencyVehicle,
    EmergencyVehicleCreate,
    EmergencyVehicleUpdate
)

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/", response_model=EmergencyVehicle)
async def create_emergency_vehicle(
    vehicle: EmergencyVehicleCreate,
    db: AsyncSession = Depends(deps.get_db)
):
    """
    创建紧急车辆记录
    当紧急车辆接近路口时调用此接口
    """
    # 检查是否已有相同车牌在接近中
    if vehicle.plate_number:
        existing = await crud.emergency_vehicle.get_by_plate(
            db, vehicle.plate_number
        )
        if existing:
            raise HTTPException(
                status_code=400,
                detail=f"车辆 {vehicle.plate_number} 已在接近中"
            )
    
    # 创建记录
    db_vehicle = await crud.emergency_vehicle.create(
        db, obj_in=vehicle, detected_at=datetime.now()
    )
    
    logger.info(
        f"紧急车辆录入: type={vehicle.vehicle_type}, "
        f"intersection={vehicle.intersection_id}, "
        f"road={vehicle.road_id}"
    )
    
    return db_vehicle


@router.get("/", response_model=List[EmergencyVehicle])
async def list_emergency_vehicles(
    intersection_id: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(deps.get_db)
):
    """
    获取紧急车辆列表
    - 不传 intersection_id: 获取所有接近中的紧急车辆
    - 传 intersection_id: 获取指定路口的接近中紧急车辆
    """
    if intersection_id:
        vehicles = await crud.emergency_vehicle.get_approaching(
            db, intersection_id
        )
        return vehicles[skip:skip+limit] if vehicles else []
    else:
        vehicles = await crud.emergency_vehicle.get_all_approaching(
            db, skip=skip, limit=limit
        )
        return vehicles


@router.get("/approaching")
async def get_approaching_vehicles(
    intersection_id: str,
    db: AsyncSession = Depends(deps.get_db)
):
    """
    获取接近指定路口的紧急车辆
    用于信号决策时查询
    """
    vehicles = await crud.emergency_vehicle.get_approaching(
        db, intersection_id
    )
    
    return {
        "intersection_id": intersection_id,
        "count": len(vehicles),
        "vehicles": [
            {
                "id": str(v.id),
                "vehicle_type": v.vehicle_type,
                "road_id": v.road_id,
                "eta_seconds": v.eta_seconds,
                "priority_level": v.priority_level,
                "require_green_corridor": v.require_green_corridor
            }
            for v in vehicles
        ]
    }


@router.get("/{vehicle_id}", response_model=EmergencyVehicle)
async def get_emergency_vehicle(
    vehicle_id: UUID,
    db: AsyncSession = Depends(deps.get_db)
):
    """获取指定紧急车辆详情"""
    vehicle = await crud.emergency_vehicle.get(db, id=vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="紧急车辆不存在")
    return vehicle


@router.patch("/{vehicle_id}/status")
async def update_vehicle_status(
    vehicle_id: UUID,
    update: EmergencyVehicleUpdate,
    db: AsyncSession = Depends(deps.get_db)
):
    """
    更新紧急车辆状态
    - approaching: 接近中
    - at_intersection: 已到达路口
    - passed: 已通过
    - cancelled: 已取消
    """
    if update.status not in ["approaching", "at_intersection", "passed", "cancelled"]:
        raise HTTPException(
            status_code=400,
            detail="状态必须为: approaching, at_intersection, passed, cancelled"
        )
    
    vehicle = await crud.emergency_vehicle.update_status(
        db, vehicle_id=vehicle_id, status=update.status
    )
    
    if not vehicle:
        raise HTTPException(status_code=404, detail="紧急车辆不存在")
    
    logger.info(
        f"紧急车辆状态更新: id={vehicle_id}, status={update.status}"
    )
    
    return {"success": True, "vehicle_id": str(vehicle_id), "status": update.status}


@router.delete("/{vehicle_id}")
async def delete_emergency_vehicle(
    vehicle_id: UUID,
    db: AsyncSession = Depends(deps.get_db)
):
    """
    删除紧急车辆记录
    通常用于清除已通过或取消的记录
    """
    vehicle = await crud.emergency_vehicle.get(db, id=vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="紧急车辆不存在")
    
    await crud.emergency_vehicle.remove(db, id=vehicle_id)
    
    logger.info(f"紧急车辆已删除: id={vehicle_id}")
    
    return {"success": True, "message": "删除成功"}
