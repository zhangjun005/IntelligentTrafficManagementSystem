"""
设备管理 API 端点

提供完整的设备管理功能，包括：
- 设备注册与认证
- 设备 CRUD 操作
- 多路口管理
- RTSP 流配置
- 设备心跳与状态监控
- 命令轮询 (HTTP模式)
"""
import json
import logging
import os
from datetime import datetime, timezone
from typing import Optional, List, Dict
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core import deps
from app.models.vehicle import TrafficFlowData
from app.models.incident import Incident
from app.models.signal_control import SignalCommand
from app.models.device import DeviceIntersection
from app.models import Camera as CameraModel
from app.services.signal_decision import SignalDecisionService, SignalCommand as SignalCmd
from app.services.device_communication import DeviceCommunicationService
from app.utils.time import beijing_now
from app.schemas.device import (
    DeviceResponse, DeviceListResponse, DeviceCreate, DeviceUpdate,
    DeviceStatusUpdate, DeviceRegisterRequest, DeviceHeartbeatRequest,
    DeviceIntersectionCreate, DeviceIntersectionUpdate, DeviceIntersectionResponse,
    RTSPStreamCreate, RTSPStreamUpdate, RTSPStreamResponse,
    DeviceFlowUpdateRequest, DetectionData, SingleDetection,
    DeviceCommunicationLogResponse, DeviceControlCommand, DeviceControlResponse,
    OTAUpdateRequest, OTAUpdateResponse,
    DeviceRoadMappingCreate, DeviceRoadMappingUpdate,
    DeviceCommandCreate, DeviceCommandAckRequest, DeviceCommandResponse, DevicePollResponse,
    DeviceProjectTreeCommandRequest, DeviceProjectFileCommandRequest
)
from app.services.device_command_service import device_command_service
from app.services.device_command_registry import device_command_registry
from app.services.config_cache import config_cache

router = APIRouter()
logger = logging.getLogger(__name__)


# ==================== 设备注册与心跳 ====================

@router.post("/register")
async def register_device(
    register_data: DeviceRegisterRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    设备注册接口
    
    设备开机时调用此接口进行注册，上报设备信息和管理的路口列表。
    支持创建或更新设备信息。
    """
    device = await crud.device.register(db, register_data=register_data)
    
    # 获取完整的设备信息
    full_device = await crud.device.get(db, device_id=device.id)
    
    # 失效设备缓存
    await config_cache.invalidate_devices()
    
    return {
        "status": "ok",
        "device_id": device.id,
        "registered_at": device.registered_at.isoformat() if device.registered_at else None,
        "device": full_device
    }


@router.post("/heartbeat")
async def device_heartbeat(
    heartbeat: DeviceHeartbeatRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    设备心跳接口
    
    设备定期调用此接口上报状态，服务器更新设备的最后心跳时间。
    同时自动更新该设备绑定路口的摄像头状态（设为在线）。
    """
    device = await crud.device.get(db, device_id=heartbeat.device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    # 更新设备状态
    status_update = DeviceStatusUpdate(
        uptime_seconds=heartbeat.uptime,
        cpu_temp=heartbeat.cpu_temp,
        cpu_usage=heartbeat.cpu_usage,
        memory_usage=heartbeat.memory_usage,
        disk_usage=heartbeat.disk_usage,
        signal_strength=heartbeat.signal_strength,
        power_status=heartbeat.power_status,
        managed_intersections_status=[
            status.model_dump() for status in heartbeat.managed_intersections_status
        ]
    )
    
    updated_device = await crud.device.update_status(
        db, device_id=heartbeat.device_id, status_update=status_update
    )

    # 获取设备绑定的路口 ID 列表
    bind_result = await db.execute(
        select(DeviceIntersection)
        .where(DeviceIntersection.device_id == heartbeat.device_id)
        .where(DeviceIntersection.status == "active")
    )
    bindings = bind_result.scalars().all()
    intersection_ids = [b.intersection_id for b in bindings]

    # 更新这些路口下所有摄像头的状态为在线
    if intersection_ids:
        now = datetime.now(timezone.utc)
        camera_result = await db.execute(
            select(CameraModel)
            .where(CameraModel.intersection_id.in_(intersection_ids))
        )
        cameras = camera_result.scalars().all()
        for camera in cameras:
            camera.last_heartbeat = now
            camera.status = "online"
        if cameras:
            await db.commit()
            logger.debug(f"Updated {len(cameras)} cameras to online for device {heartbeat.device_id}")

    # 失效设备缓存（心跳更新设备状态）
    await config_cache.invalidate_devices()
    
    return {
        "status": "ok",
        "device_id": heartbeat.device_id,
        "timestamp": beijing_now().isoformat(),
        "server_time": beijing_now().isoformat()
    }


# ==================== 设备 CRUD ====================

@router.get("/list", response_model=DeviceListResponse)
async def list_devices(
    skip: int = Query(0, ge=0, description="跳过数量"),
    limit: int = Query(100, ge=1, le=500, description="返回数量"),
    status: Optional[str] = Query(None, description="按状态筛选"),
    device_type: Optional[str] = Query(None, description="按类型筛选"),
    intersection_id: Optional[str] = Query(None, description="按路口ID筛选（只返回管理该路口的设备）"),
    use_cache: bool = Query(True, description="是否使用缓存（默认True）"),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取设备列表

    支持按状态、类型、路口筛选，返回设备统计信息。
    - intersection_id 过滤时缓存被跳过（绑定关系变更频繁）
    - 不传 intersection_id 时结果会被缓存 2 分钟
    """
    expired_count = await crud.device.expire_stale_devices(db)
    if expired_count:
        await config_cache.invalidate_devices()

    # 按路口过滤时跳过缓存（绑定关系变更频繁）
    if intersection_id:
        use_cache = False

    # 尝试从缓存获取
    if use_cache:
        cached = await config_cache.get_devices(
            skip=skip,
            limit=limit,
            status=status,
            device_type=device_type
        )
        if cached:
            return DeviceListResponse(**cached)

    if intersection_id:
        # 通过 binding 表查到该路口下的设备 ID 列表，再按设备过滤
        bind_result = await db.execute(
            select(DeviceIntersection)
            .where(DeviceIntersection.intersection_id == intersection_id)
            .where(DeviceIntersection.status == "active")
        )
        bindings = bind_result.scalars().all()
        device_ids = [b.device_id for b in bindings]

        if not device_ids:
            # 该路口没有绑定任何设备
            return DeviceListResponse(
                total=0, online_count=0, offline_count=0, error_count=0,
                devices=[]
            )

        devices = await crud.device.get_multi_by_ids(
            db, ids=device_ids,
            skip=skip, limit=limit,
            status=status, device_type=device_type
        )
    else:
        devices = await crud.device.get_multi(
            db, skip=skip, limit=limit, status=status, device_type=device_type
        )

    statistics = await crud.device.get_statistics(db)

    result = DeviceListResponse(
        total=len(devices),
        online_count=statistics['online'],
        offline_count=statistics['offline'],
        error_count=statistics['error'],
        devices=[DeviceResponse.model_validate(d) for d in devices]
    )

    # 缓存结果（仅不过滤时）
    if use_cache:
        await config_cache.set_devices(
            data=result.model_dump(),
            skip=skip,
            limit=limit,
            status=status,
            device_type=device_type
        )

    return result


@router.get("/{device_id}", response_model=DeviceResponse)
async def get_device(
    device_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """获取设备详情"""
    await crud.device.expire_stale_devices(db)
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    return device


@router.post("/create", response_model=DeviceResponse)
async def create_device(
    device_data: DeviceCreate,
    db: AsyncSession = Depends(deps.get_db),
):
    """创建设备"""
    existing = await crud.device.get(db, device_id=device_data.id)
    if existing:
        raise HTTPException(status_code=400, detail="设备ID已存在")
    
    device = await crud.device.create(db, obj_in=device_data)

    # 失效设备缓存
    await config_cache.invalidate_devices()

    return device


@router.put("/{device_id}", response_model=DeviceResponse)
async def update_device(
    device_id: str,
    device_data: DeviceUpdate,
    db: AsyncSession = Depends(deps.get_db),
):
    """更新设备信息"""
    device = await crud.device.update(db, device_id=device_id, obj_in=device_data)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    # 失效设备缓存
    await config_cache.invalidate_devices()

    return device


@router.delete("/{device_id}")
async def delete_device(
    device_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """删除设备"""
    success = await crud.device.delete(db, device_id=device_id)
    if not success:
        raise HTTPException(status_code=404, detail="设备不存在")

    # 失效设备缓存
    await config_cache.invalidate_devices()

    return {"status": "ok", "message": "设备已删除"}


# ==================== 设备路口管理 ====================


@router.get("/self/roads")
async def get_my_roads(
    device_id: str = Query(..., description="设备ID"),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    设备查询自己绑定路口的道路列表（供开发板使用）
    
    返回道路映射信息，方便开发板使用正确的 road_id。
    """
    roads = await crud.device.get_road_mappings(db, device_id=device_id)
    return {
        "device_id": device_id,
        "count": len(roads),
        "roads": [
            {
                "intersection_id": r.intersection_id,
                "road_id": r.road_id,
                "device_road_key": r.device_road_key,
                "direction": r.direction,
                "description": r.description,
                "status": r.status
            }
            for r in roads
        ]
    }


@router.get("/{device_id}/intersections")
async def get_device_intersections(
    device_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """获取设备管理的路口列表"""
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    intersections = await crud.device.get_device_intersections(db, device_id=device_id)
    return {
        "device_id": device_id,
        "intersections": [DeviceIntersectionResponse.model_validate(i) for i in intersections]
    }


@router.get("/self/intersections")
async def get_my_intersections(
    device_id: str = Query(..., description="设备ID"),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    设备查询自己绑定的路口列表（供开发板使用）
    
    返回简化的路口信息，方便开发板直接使用。
    """
    intersections = await crud.device.get_device_intersections(db, device_id=device_id)
    return {
        "device_id": device_id,
        "count": len(intersections),
        "intersections": [
            {
                "intersection_id": i.intersection_id,
                "intersection_name": i.intersection_name,
                "role": i.role,
                "status": i.status
            }
            for i in intersections
        ]
    }


@router.post("/{device_id}/intersections")
async def bind_intersection_to_device(
    device_id: str,
    binding_data: DeviceIntersectionCreate,
    db: AsyncSession = Depends(deps.get_db),
):
    """绑定路口到设备"""
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    binding = await crud.device.bind_intersection(
        db, device_id=device_id,
        intersection_id=binding_data.intersection_id,
        role=binding_data.role,
        intersection_name=binding_data.intersection_name
    )
    return {
        "status": "ok",
        "binding": DeviceIntersectionResponse.model_validate(binding)
    }


@router.delete("/{device_id}/intersections/{intersection_id}")
async def unbind_intersection_from_device(
    device_id: str,
    intersection_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """解绑路口"""
    success = await crud.device.unbind_intersection(
        db, device_id=device_id, intersection_id=intersection_id
    )
    if not success:
        raise HTTPException(status_code=404, detail="绑定关系不存在")
    return {"status": "ok", "message": "路口已解绑"}


# ==================== 批量路口绑定 ====================

class BatchBindIntersectionRequest(BaseModel):
    """批量绑定路口请求"""
    device_id: str
    intersections: List[Dict]  # [{"intersection_id": "INT_001", "role": "primary"}, ...]


@router.post("/{device_id}/intersections/batch")
async def batch_bind_intersections(
    device_id: str,
    request: BatchBindIntersectionRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    批量绑定路口到设备
    
    用于一次性绑定多个路口到同一设备。
    示例：
    ```json
    {
        "device_id": "DEV_001",
        "intersections": [
            {"intersection_id": "INT_001", "role": "primary"},
            {"intersection_id": "INT_002", "role": "secondary"},
            {"intersection_id": "INT_003", "role": "backup"}
        ]
    }
    ```
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    # 批量绑定
    results = []
    for item in request.intersections:
        binding = await crud.device.bind_intersection(
            db,
            device_id=device_id,
            intersection_id=item["intersection_id"],
            role=item.get("role", "primary"),
            intersection_name=item.get("intersection_name")
        )
        results.append({
            "intersection_id": binding.intersection_id,
            "role": binding.role,
            "status": "bound"
        })
    
    # 失效设备缓存
    await config_cache.invalidate_devices()
    
    return {
        "status": "ok",
        "device_id": device_id,
        "bound_count": len(results),
        "bindings": results
    }


@router.post("/{device_id}/intersections/auto-assign")
async def auto_assign_intersections(
    device_id: str,
    intersection_ids: List[str],
    db: AsyncSession = Depends(deps.get_db),
):
    """
    自动分配路口到设备
    
    简化版批量绑定，按顺序分配角色：第一个=primary，其余=secondary。
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    results = []
    for i, int_id in enumerate(intersection_ids):
        role = "primary" if i == 0 else "secondary"
        binding = await crud.device.bind_intersection(
            db,
            device_id=device_id,
            intersection_id=int_id,
            role=role
        )
        results.append({
            "intersection_id": binding.intersection_id,
            "role": binding.role
        })
    
    await config_cache.invalidate_devices()
    
    return {
        "status": "ok",
        "device_id": device_id,
        "assigned_count": len(results),
        "bindings": results
    }


@router.get("/{device_id}/intersections/summary")
async def get_intersection_binding_summary(
    device_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取设备路口绑定摘要
    
    返回设备的路口绑定情况，包括：
    - 绑定的路口数量
    - 路口ID列表
    - 可用于流量上报时的自动映射
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    intersections = await crud.device.get_device_intersections(db, device_id=device_id)
    
    primary = [i.intersection_id for i in intersections if i.role == "primary"]
    secondary = [i.intersection_id for i in intersections if i.role == "secondary"]
    backup = [i.intersection_id for i in intersections if i.role == "backup"]
    
    return {
        "device_id": device_id,
        "total_count": len(intersections),
        "primary": primary,
        "secondary": secondary,
        "backup": backup,
        "all_intersection_ids": [i.intersection_id for i in intersections],
        "note": "流量上报时，如果设备上报的intersection_id不在绑定列表中，系统会按轮询方式分配到绑定的路口"
    }


# ==================== RTSP 流管理 ====================

@router.get("/{device_id}/streams")
async def get_device_streams(
    device_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """获取设备的RTSP流列表"""
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    streams = await crud.device.get_device_streams(db, device_id=device_id)
    return {
        "device_id": device_id,
        "streams": [RTSPStreamResponse.model_validate(s) for s in streams]
    }


@router.post("/{device_id}/streams")
async def create_device_stream(
    device_id: str,
    stream_data: RTSPStreamCreate,
    db: AsyncSession = Depends(deps.get_db),
):
    """添加RTSP流配置"""
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    # 确保device_id一致
    stream_data.device_id = device_id
    stream = await crud.device.create_or_update_stream(
        db, device_id=device_id, stream_data=stream_data
    )
    return {
        "status": "ok",
        "stream": RTSPStreamResponse.model_validate(stream)
    }


@router.put("/{device_id}/streams/{stream_id}")
async def update_device_stream(
    device_id: str,
    stream_id: str,
    stream_data: RTSPStreamUpdate,
    db: AsyncSession = Depends(deps.get_db),
):
    """更新RTSP流配置"""
    stream = await crud.device.update_stream(
        db, stream_id=stream_id, device_id=device_id, obj_in=stream_data
    )
    if not stream:
        raise HTTPException(status_code=404, detail="流不存在")
    return {
        "status": "ok",
        "stream": RTSPStreamResponse.model_validate(stream)
    }


@router.delete("/{device_id}/streams/{stream_id}")
async def delete_device_stream(
    device_id: str,
    stream_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """删除RTSP流"""
    success = await crud.device.delete_stream(
        db, stream_id=stream_id, device_id=device_id
    )
    if not success:
        raise HTTPException(status_code=404, detail="流不存在")
    return {"status": "ok", "message": "流已删除"}


# ==================== 设备流量上报 (支持多路口) ====================

async def _get_device_intersection_mapping(db: AsyncSession, device_id: str) -> Dict[str, str]:
    """
    获取设备绑定的路口映射
    
    Returns:
        Dict[str, str]: {device_reported_intersection_id: system_intersection_id}
        
    用途：
    - 如果设备上报的 intersection_id 与绑定的不同，自动替换
    - 支持设备使用简化的路口标识
    """
    bindings = await crud.device.get_device_intersections(db, device_id=device_id)
    
    # 映射：device_uses_key -> system_intersection_id
    mapping = {}
    for binding in bindings:
        # 设备使用的路口标识 -> 系统路口ID
        mapping[binding.intersection_id] = binding.intersection_id
        # 也支持路口名称作为 key
        if binding.intersection_name:
            mapping[binding.intersection_name] = binding.intersection_id
    
    return mapping


@router.post("/flow-update")
async def receive_flow_update_v2(
    data: DeviceFlowUpdateRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    接收设备上报的车流量数据（支持多路口）
    
    特性：
    - 设备可以一次上报多个路口的检测数据
    - 如果设备绑定了路口，但上报时使用了不同的 intersection_id，
      系统会自动将数据导入到设备绑定的路口（按顺序分配）
    - 上报成功后会自动失效相关缓存
    """
    # 获取设备绑定的路口映射
    device_intersection_map = await _get_device_intersection_mapping(db, data.device_id)
    bound_intersections = list(device_intersection_map.keys())
    
    saved_count = 0
    affected_intersections = set()
    auto_mapped_count = 0
    mapping_info = []
    
    # 按顺序分配路口（用于无路口或路口不在绑定列表时）
    assignment_index = 0
    
    for detection in data.detections:
        original_intersection_id = detection.intersection_id
        target_intersection_id = original_intersection_id
        
        # 自动路口映射逻辑
        if original_intersection_id not in device_intersection_map:
            # 情况1: 上报的路口不在绑定列表中，但设备有绑定路口
            if bound_intersections:
                # 按顺序分配（轮询）
                target_intersection_id = bound_intersections[assignment_index % len(bound_intersections)]
                assignment_index += 1
                auto_mapped_count += 1
                mapping_info.append({
                    "original": original_intersection_id,
                    "mapped_to": target_intersection_id,
                    "reason": "auto_assign_from_bound"
                })
            # 情况2: 设备没有绑定路口，保持原值
        elif device_intersection_map[original_intersection_id] != original_intersection_id:
            # 情况3: 有映射关系，需要替换
            target_intersection_id = device_intersection_map[original_intersection_id]
            auto_mapped_count += 1
            mapping_info.append({
                "original": original_intersection_id,
                "mapped_to": target_intersection_id,
                "reason": "key_replacement"
            })
        
        flow_data = TrafficFlowData(
            timestamp=detection.timestamp or beijing_now(),
            intersection_id=target_intersection_id,
            camera_id=detection.camera_id or data.device_id,
            detection_data=detection.detection_data.model_dump() if hasattr(detection.detection_data, 'model_dump') else detection.detection_data,
            detection_metadata={
                "source": "device",
                "device_id": data.device_id,
                "device_name": data.device_name,
                "original_intersection_id": original_intersection_id if original_intersection_id != target_intersection_id else None,
                "auto_mapped": original_intersection_id != target_intersection_id,
                "managed_intersections": data.managed_intersections or bound_intersections,
                "rtsp_streams": data.rtsp_streams
            }
        )
        db.add(flow_data)
        saved_count += 1
        affected_intersections.add(target_intersection_id)
    
    await db.commit()
    
    # 记录通信日志
    await crud.device.log_communication(
        db,
        device_id=data.device_id,
        log_type="sensor",
        direction="uplink",
        command="flow_update",
        payload={
            "detections_count": len(data.detections),
            "saved_count": saved_count,
            "auto_mapped_count": auto_mapped_count,
            "bound_intersections": bound_intersections
        },
        result="success"
    )
    
    # 失效相关缓存
    from app.services.traffic_cache import traffic_cache
    for intersection_id in affected_intersections:
        await traffic_cache.invalidate_flow(intersection_id=intersection_id)
    
    response = {
        "status": "ok",
        "device_id": data.device_id,
        "detections_received": len(data.detections),
        "records_saved": saved_count,
        "bound_intersections": bound_intersections,
        "auto_mapped": auto_mapped_count > 0,
        "auto_mapped_count": auto_mapped_count
    }
    
    # 如果有自动映射，提供详细信息
    if mapping_info:
        response["mapping_details"] = mapping_info
    
    return response


# ==================== 设备通信日志 ====================

@router.get("/{device_id}/logs")
async def get_device_logs(
    device_id: str,
    log_type: Optional[str] = Query(None, description="日志类型筛选"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(deps.get_db),
):
    """获取设备通信日志"""
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    logs = await crud.device.get_communication_logs(
        db, device_id=device_id, log_type=log_type, skip=skip, limit=limit
    )
    
    return {
        "device_id": device_id,
        "total": len(logs),
        "logs": [DeviceCommunicationLogResponse.model_validate(log) for log in logs]
    }


# ==================== 设备控制 ====================

@router.post("/{device_id}/control")
async def control_device(
    device_id: str,
    command: DeviceControlCommand,
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """
    远程控制设备
    
    支持的命令：
    - restart: 重启进程/服务
    - reset: 重置业务状态
    - upgrade: 固件升级
    - config_update: 配置更新
    - reboot: 重启设备
    - sync_time: 同步时间
    - pull_code: 拉取代码
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    # 统一写入 HTTP 命令队列
    command_payload = {
        "target": command.target,
        "reason": command.reason,
        "config_data": command.config_data,
        "timestamp": command.timestamp.isoformat() if command.timestamp else None,
    }
    queued_command = await device_command_service.create_command(
        db,
        device_id=device_id,
        command=command.command,
        params=command_payload,
        priority=5,
        expired_seconds=300,
    )

    return DeviceControlResponse(
        success=queued_command is not None,
        device_id=device_id,
        command=command.command,
        message=f"控制命令已入队: {command.command}",
        timestamp=beijing_now()
    )


# ==================== OTA 升级 ====================

@router.post("/ota-update")
async def ota_update(
    update_request: OTAUpdateRequest,
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """创建带SHA256校验的板端OTA暂存任务。"""
    device = await crud.device.get(db, device_id=update_request.device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    queued_command = await device_command_service.create_command(
        db,
        device_id=update_request.device_id,
        command="upgrade",
        params={
            "url": update_request.firmware_url,
            "version": update_request.firmware_version,
            "sha256": update_request.checksum.lower(),
            "description": update_request.description,
            "force": update_request.force_update,
        },
        priority=8,
        expired_seconds=3600,
        log_result="queued",
    )

    return OTAUpdateResponse(
        success=queued_command is not None,
        device_id=update_request.device_id,
        task_id=queued_command.id,
        message="OTA包下载校验任务已创建",
        estimated_time_seconds=300
    )


@router.get("/{device_id}/ota-tasks")
async def get_ota_tasks(
    device_id: str,
    limit: int = 20,
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """查询设备OTA暂存任务及板端执行结果。"""
    from app.models.device import DeviceCommand

    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    result = await db.execute(
        select(DeviceCommand)
        .where(DeviceCommand.device_id == device_id)
        .where(DeviceCommand.command == "upgrade")
        .order_by(DeviceCommand.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    tasks = []
    for command in result.scalars().all():
        params = command.params or {}
        result_data = {}
        if command.result:
            try:
                result_data = json.loads(command.result)
            except (TypeError, json.JSONDecodeError):
                result_data = {"output": command.result}
        progress = 100 if command.status in {"executed", "failed"} else 10 if command.status == "acked" else 0
        tasks.append({
            "task_id": command.id,
            "target_version": params.get("version"),
            "firmware_url": params.get("url"),
            "sha256": params.get("sha256"),
            "description": params.get("description"),
            "status": command.status,
            "progress": progress,
            "created_at": command.created_at,
            "started_at": command.created_at if command.status != "pending" else None,
            "completed_at": command.executed_at,
            "result": result_data,
            "error": command.error_message,
        })
    return {"device_id": device_id, "tasks": tasks, "total": len(tasks)}


# ==================== 设备统计 ====================

@router.get("/statistics/summary")
async def get_device_statistics(
    db: AsyncSession = Depends(deps.get_db),
):
    """获取设备统计信息"""
    await crud.device.expire_stale_devices(db)
    statistics = await crud.device.get_statistics(db)
    return {
        **statistics,
        "online_count": statistics.get("online", 0),
        "offline_count": statistics.get("offline", 0),
        "error_count": statistics.get("error", 0),
    }


# ==================== 设备道路映射 ====================

@router.get("/{device_id}/road-mappings")
async def get_device_road_mappings(
    device_id: str,
    intersection_id: str = None,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取设备的道路映射列表
    
    返回开发板道路标识与系统道路ID的对应关系。
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    mappings = await crud.device.get_road_mappings(
        db, device_id=device_id, intersection_id=intersection_id
    )
    
    return {
        "device_id": device_id,
        "mappings": [
            {
                "id": m.id,
                "intersection_id": m.intersection_id,
                "road_id": m.road_id,
                "device_road_key": m.device_road_key,
                "direction": m.direction,
                "status": m.status,
                "description": m.description,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "updated_at": m.updated_at.isoformat() if m.updated_at else None
            }
            for m in mappings
        ]
    }


@router.post("/{device_id}/road-mappings")
async def create_road_mapping(
    device_id: str,
    mapping_data: DeviceRoadMappingCreate,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    创建道路映射
    
    建立开发板的道路标识与系统道路ID的对应关系。
    用于解决 per_road 数据与系统道路数据对接的问题。
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    # 确保 device_id 一致
    mapping_data.device_id = device_id
    
    mapping = await crud.device.create_road_mapping(db, obj_in=mapping_data)
    
    return {
        "status": "ok",
        "mapping": {
            "id": mapping.id,
            "device_id": mapping.device_id,
            "intersection_id": mapping.intersection_id,
            "road_id": mapping.road_id,
            "device_road_key": mapping.device_road_key,
            "direction": mapping.direction,
            "status": mapping.status
        }
    }


@router.put("/{device_id}/road-mappings/{mapping_id}")
async def update_road_mapping(
    device_id: str,
    mapping_id: str,
    mapping_data: DeviceRoadMappingUpdate,
    db: AsyncSession = Depends(deps.get_db),
):
    """更新道路映射"""
    mapping = await crud.device.update_road_mapping(
        db, mapping_id=mapping_id, obj_in=mapping_data
    )
    if not mapping:
        raise HTTPException(status_code=404, detail="道路映射不存在")
    
    return {
        "status": "ok",
        "mapping": {
            "id": mapping.id,
            "device_id": mapping.device_id,
            "intersection_id": mapping.intersection_id,
            "road_id": mapping.road_id,
            "device_road_key": mapping.device_road_key,
            "direction": mapping.direction,
            "status": mapping.status
        }
    }


@router.delete("/{device_id}/road-mappings/{mapping_id}")
async def delete_road_mapping(
    device_id: str,
    mapping_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """删除道路映射"""
    success = await crud.device.delete_road_mapping(db, mapping_id=mapping_id)
    if not success:
        raise HTTPException(status_code=404, detail="道路映射不存在")
    
    return {"status": "ok", "message": "道路映射已删除"}


@router.get("/{device_id}/road-mappings/dictionary")
async def get_road_mapping_dictionary(
    device_id: str,
    intersection_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取道路映射字典
    
    返回格式: {"R1": "R001", "R2": "R002", ...}
    用于将开发板的 per_road key 转换为系统道路ID。
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    mapping_dict = await crud.device.get_device_road_key_to_system_mapping(
        db, device_id=device_id, intersection_id=intersection_id
    )
    
    return {
        "device_id": device_id,
        "intersection_id": intersection_id,
        "mapping": mapping_dict
    }


# ==================== 获取路口下的道路列表（用于绑定） ====================

@router.get("/{device_id}/available-roads")
async def get_available_roads_for_device(
    device_id: str,
    intersection_id: str = None,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取设备可绑定的道路列表
    
    返回该设备管理的路口关联的道路信息。
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")
    
    # 获取设备管理的路口
    intersections = await crud.device.get_device_intersections(db, device_id=device_id)
    
    road_list = []
    for di in intersections:
        if intersection_id and di.intersection_id != intersection_id:
            continue
        
        # 获取该路口关联的道路
        roads = await crud.road.get_by_intersection(db, intersection_id=di.intersection_id)
        
        for road in roads:
            road_list.append({
                "road_id": road.id,
                "road_name": road.name,
                "road_type": road.type,
                "intersection_id": di.intersection_id,
                "intersection_name": di.intersection_name,
                "role": di.role,
                "bind_status": "bound" if di.intersection_id == intersection_id else "unbound"
            })
    
    return {
        "device_id": device_id,
        "roads": road_list
    }


# ==================== 设备命令轮询 API (HTTP模式) ====================

@router.get("/self/commands", response_model=DevicePollResponse)
async def poll_commands(
    device_id: str = Query(..., description="设备ID"),
    limit: int = Query(10, ge=1, le=50, description="最多返回命令数"),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    设备轮询获取待执行命令

    开发板定期调用此接口获取待执行的命令。
    建议轮询间隔：5-10秒
    """
    commands = await device_command_service.list_pending_commands(
        db, device_id=device_id, limit=limit
    )

    return DevicePollResponse(
        device_id=device_id,
        commands=[DeviceCommandResponse.model_validate(cmd) for cmd in commands],
        count=len(commands)
    )


@router.post("/self/commands/{command_id}/ack")
async def ack_command(
    command_id: str,
    device_id: str = Query(..., description="设备ID"),
    ack: DeviceCommandAckRequest = ...,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    设备确认命令执行结果

    设备执行完命令后调用此接口确认结果。
    ACK 为幂等操作：已进入终态的命令重复确认时直接返回当前状态。
    """
    try:
        updated = await device_command_service.acknowledge_command(
            db,
            device_id=device_id,
            command_id=command_id,
            ack=ack,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    if not updated:
        raise HTTPException(status_code=404, detail="命令不存在")

    if updated.status not in {"acked", "executed", "failed", "expired", "cancelled"}:
        raise HTTPException(status_code=400, detail=f"命令状态流转异常: {updated.status}")

    # 如果命令关联了运维任务，透传到 ops 任务状态
    task_id = updated.params.get("task_id") if updated.params else None
    if task_id:
        from app.services.device_ops import device_ops_service
        result_str = updated.result or ""
        if ack.result is not None:
            if isinstance(ack.result, dict):
                output_str = json.dumps(ack.result, ensure_ascii=False, default=str)
            else:
                output_str = str(ack.result)
        else:
            output_str = result_str
        if updated.status in ("executed", "completed"):
            device_ops_service.update_task_status(task_id, "completed", 100, output_str)
        elif updated.status == "failed":
            device_ops_service.update_task_status(task_id, "failed", error=ack.error_message or output_str or "failed")

    if updated.command == "text_to_speech":
        from app.models.broadcast import BroadcastRecord
        record = (
            await db.execute(
                select(BroadcastRecord).where(BroadcastRecord.command_id == command_id)
            )
        ).scalar_one_or_none()
        if record:
            record.status = "executed" if updated.status == "executed" else updated.status
            record.error_message = ack.error_message if updated.status == "failed" else None
            if updated.status == "executed":
                record.sent_at = datetime.now(timezone.utc)
            await db.commit()

    if updated.command in {"adjust_signal", "clear_signal"}:
        signal_command_id = (updated.params or {}).get("signal_command_id")
        if signal_command_id:
            try:
                signal_log = await db.get(SignalCommand, UUID(signal_command_id))
            except ValueError:
                signal_log = None
            if signal_log:
                signal_log.status = updated.status
                if updated.status == "executed":
                    signal_log.executed_at = datetime.now(timezone.utc)
                await db.commit()

    logger.info(f"命令确认: id={command_id}, device={device_id}, status={updated.status}")

    return {
        "status": "ok",
        "command_id": command_id,
        "result": updated.status
    }


# ==================== 系统调用：创建设备命令 ====================

@router.post("/{device_id}/commands")
async def create_device_command(
    device_id: str,
    command_data: DeviceCommandCreate,
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """
    创建设备命令（供系统内部调用）

    通常由信号决策系统或其他业务模块调用，创建待执行的命令。
    """
    try:
        command = await device_command_service.create_command(
            db,
            device_id=device_id,
            command=command_data.command,
            params=command_data.params,
            priority=command_data.priority,
            expired_seconds=command_data.expired_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "status": "ok",
        "command": DeviceCommandResponse.model_validate(command).model_dump(mode="json")
    }


@router.post("/{device_id}/commands/project-tree")
async def create_project_tree_command(
    device_id: str,
    command_data: DeviceProjectTreeCommandRequest,
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """创建设备项目结构查询命令"""
    try:
        command = await device_command_service.create_command(
            db,
            device_id=device_id,
            command="list_project_tree",
            params={
                "session_id": command_data.session_id,
                "root": command_data.root,
                "max_depth": command_data.max_depth,
                "max_entries": command_data.max_entries,
                "include_hidden": command_data.include_hidden,
                "include_file_sizes": command_data.include_file_sizes,
                "allowed_extensions": command_data.allowed_extensions,
            },
            priority=command_data.priority,
            expired_seconds=command_data.expired_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "status": "ok",
        "command": DeviceCommandResponse.model_validate(command).model_dump(mode="json")
    }


@router.post("/{device_id}/commands/project-file")
async def create_project_file_command(
    device_id: str,
    command_data: DeviceProjectFileCommandRequest,
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """创建设备项目文件读取命令"""
    try:
        command = await device_command_service.create_command(
            db,
            device_id=device_id,
            command="read_project_file",
            params={
                "session_id": command_data.session_id,
                "root": command_data.root,
                "path": command_data.path,
                "start_line": command_data.start_line,
                "limit_lines": command_data.limit_lines,
                "max_bytes": command_data.max_bytes,
                "encoding": command_data.encoding,
            },
            priority=command_data.priority,
            expired_seconds=command_data.expired_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "status": "ok",
        "command": DeviceCommandResponse.model_validate(command).model_dump(mode="json")
    }


class DeviceDemoIncidentCommandRequest(BaseModel):
    """事故示例检测命令请求"""
    intersection_id: Optional[str] = Field(None, description="路口ID（不填则使用设备绑定的第一个路口）")
    incident_type: str = Field("accident", description="事故类型: accident/breakdown/hazard/congestion/emergency")
    severity: str = Field("medium", description="严重程度: critical/high/medium/low")
    road_id: Optional[str] = Field(None, description="道路ID")
    description: Optional[str] = Field(None, description="事故描述")
    capture_image: bool = Field(True, description="是否生成示例抓拍图")
    priority: int = Field(7, description="命令优先级", ge=1, le=10)
    expired_seconds: int = Field(300, description="命令过期时间（秒）", ge=30, le=3600)


@router.post("/{device_id}/commands/demo-incident-detection")
async def create_demo_incident_detection_command(
    device_id: str,
    command_data: DeviceDemoIncidentCommandRequest,
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """
    创建设备事故示例检测命令。

    该命令会要求开发板执行一次事故检测演练（demo）：
    - 通过摄像头模拟一次事故识别
    - 生成示例抓拍图（仅当 capture_image=true）
    - 通过 POST /device-data/incident-alert 上报（含图片）
    - 供 admin/live/demo 演示页使用

    返回的命令参数会告诉开发板：
    - intersection_id: 路口ID
    - incident_type: 事故类型
    - severity: 严重程度
    - demo_image_url: 服务端预生成的示例图 URL（开发板可直接抓取使用）
    """
    try:
        device = await crud.device.get(db, device_id=device_id)
        if not device:
            raise ValueError(f"设备不存在: {device_id}")

        intersection_id = command_data.intersection_id
        if not intersection_id:
            from app.models.device import DeviceIntersection
            result = await db.execute(
                select(DeviceIntersection)
                .where(DeviceIntersection.device_id == device_id)
                .where(DeviceIntersection.status == "active")
                .order_by(DeviceIntersection.bind_time.asc())
            )
            binding = result.scalars().first()
            if binding:
                intersection_id = binding.intersection_id

        if not intersection_id:
            raise ValueError("未指定路口且设备未绑定任何路口")

        demo_image_url = None
        if command_data.capture_image:
            demo_image_url = await _ensure_demo_incident_image(
                db=db,
                device_id=device_id,
                intersection_id=intersection_id,
                incident_type=command_data.incident_type,
                severity=command_data.severity,
            )

        command = await device_command_service.create_command(
            db,
            device_id=device_id,
            command="demo_incident_detection",
            params={
                "intersection_id": intersection_id,
                "incident_type": command_data.incident_type,
                "severity": command_data.severity,
                "road_id": command_data.road_id,
                "description": command_data.description or f"事故示例检测 [{command_data.incident_type}/{command_data.severity}]",
                "demo_image_url": demo_image_url,
                "upload_endpoint": "/api/v1/device-data/incident-alert",
            },
            priority=command_data.priority,
            expired_seconds=command_data.expired_seconds,
            log_result="queued",
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "status": "ok",
        "command": DeviceCommandResponse.model_validate(command).model_dump(mode="json"),
        "demo_image_url": demo_image_url,
        "intersection_id": intersection_id,
    }


async def _ensure_demo_incident_image(
    db: AsyncSession,
    device_id: str,
    intersection_id: str,
    incident_type: str,
    severity: str,
) -> str:
    """生成一张事故示例 SVG 图，并保存到 uploads/incidents，返回可访问 URL。"""
    import base64
    from app.core.config import settings
    upload_dir = os.path.join(os.getcwd(), "uploads", "incidents")
    os.makedirs(upload_dir, exist_ok=True)
    file_name = f"demo_{device_id}_{intersection_id}_{incident_type}.svg"
    file_path = os.path.join(upload_dir, file_name)

    colors = {
        "accident": ("#ff4d4f", "交通事故"),
        "breakdown": ("#faad14", "车辆故障"),
        "hazard": ("#fa8c16", "道路障碍"),
        "congestion": ("#722ed1", "交通拥堵"),
        "emergency": ("#13c2c2", "紧急事件"),
    }
    color, label = colors.get(incident_type, ("#ff4d4f", "事故"))

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" width="640" height="360">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#1f2937"/>
      <stop offset="100%" stop-color="#111827"/>
    </linearGradient>
  </defs>
  <rect width="640" height="360" fill="url(#bg)"/>
  <g stroke="#374151" stroke-width="2" fill="none">
    <line x1="0" y1="270" x2="640" y2="270"/>
    <line x1="0" y1="320" x2="640" y2="320" stroke-dasharray="20 16"/>
    <line x1="200" y1="180" x2="200" y2="360" stroke-dasharray="14 10"/>
    <line x1="440" y1="180" x2="440" y2="360" stroke-dasharray="14 10"/>
  </g>
  <rect x="120" y="220" width="120" height="60" rx="8" fill="#dc2626"/>
  <rect x="380" y="200" width="140" height="80" rx="10" fill="#2563eb"/>
  <circle cx="160" cy="290" r="14" fill="#0f172a" stroke="#f8fafc" stroke-width="3"/>
  <circle cx="200" cy="290" r="14" fill="#0f172a" stroke="#f8fafc" stroke-width="3"/>
  <circle cx="420" cy="290" r="16" fill="#0f172a" stroke="#f8fafc" stroke-width="3"/>
  <circle cx="480" cy="290" r="16" fill="#0f172a" stroke="#f8fafc" stroke-width="3"/>
  <g transform="translate(280, 140)">
    <polygon points="0,-40 36,28 -36,28" fill="{color}" stroke="#fff" stroke-width="4"/>
    <text x="0" y="14" font-family="Arial, sans-serif" font-size="32" font-weight="bold" text-anchor="middle" fill="#fff">!</text>
  </g>
  <rect x="20" y="20" width="280" height="44" rx="6" fill="{color}"/>
  <text x="36" y="50" font-family="Arial, sans-serif" font-size="22" font-weight="bold" fill="#fff">{label} · {severity.upper()}</text>
  <text x="20" y="340" font-family="monospace" font-size="13" fill="#94a3b8">DEMO · device={device_id} · intersection={intersection_id}</text>
</svg>'''

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(svg)

    server_host = str(getattr(settings, "SERVER_HOST", "http://localhost:8000")).rstrip("/")
    return f"{server_host}/api/v1/device-data/images/{file_name}"


@router.get("/{device_id}/commands/{command_id}")
async def get_device_command_detail(
    device_id: str,
    command_id: str,
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """获取单条设备命令详情"""
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    command = await crud.device_command.get_command(db, command_id=command_id)
    if not command or command.device_id != device_id:
        raise HTTPException(status_code=404, detail="命令不存在")

    return {
        "device_id": device_id,
        "command": {
            "id": command.id,
            "command": command.command,
            "params": command.params,
            "priority": command.priority,
            "status": command.status,
            "result": command.result,
            "error_message": command.error_message,
            "created_at": command.created_at.isoformat() if command.created_at else None,
            "executed_at": command.executed_at.isoformat() if command.executed_at else None,
            "expired_at": command.expired_at.isoformat() if command.expired_at else None
        }
    }


@router.get("/{device_id}/commands")
async def get_device_commands(
    device_id: str,
    status: Optional[str] = Query(None, description="状态筛选"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(deps.get_db),
    _current_user=Depends(deps.get_current_active_user),
):
    """
    获取设备的命令历史

    供管理界面查看设备的命令执行记录。
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    from app.models.device import DeviceCommand
    from sqlalchemy import desc

    query = select(DeviceCommand).where(DeviceCommand.device_id == device_id)
    if status:
        query = query.where(DeviceCommand.status == status)
    query = query.order_by(desc(DeviceCommand.created_at)).offset(skip).limit(limit)

    result = await db.execute(query)
    commands = list(result.scalars().all())

    return {
        "device_id": device_id,
        "commands": [
            {
                "id": cmd.id,
                "command": cmd.command,
                "params": cmd.params,
                "priority": cmd.priority,
                "status": cmd.status,
                "result": cmd.result,
                "error_message": cmd.error_message,
                "created_at": cmd.created_at.isoformat() if cmd.created_at else None,
                "executed_at": cmd.executed_at.isoformat() if cmd.executed_at else None,
                "expired_at": cmd.expired_at.isoformat() if cmd.expired_at else None
            }
            for cmd in commands
        ],
        "count": len(commands)
    }


# ==================== 设备命令注册表 API ====================

@router.get("/commands/specs")
async def get_command_specs(
    category: Optional[str] = Query(None, description="按分类筛选: traffic/ops/system/browser"),
    include_deprecated: bool = Query(False, description="包含已废弃命令"),
    device_version: Optional[str] = Query(None, description="设备固件版本，用于过滤兼容命令"),
):
    """
    获取服务器支持的设备命令列表及详细规格
    
    开发板可以通过此接口查询服务器当前支持的全部命令，
    包括命令参数说明、响应格式、示例等。
    
    **用途**：
    - 设备开机时同步支持的命令列表
    - 开发联调时查看命令规格
    - 命令文档自动化
    
    **分类说明**：
    - `traffic`: 交通控制类（信号调整等）
    - `ops`: 运维操作类（重启、查看日志等）
    - `system`: 系统类（升级、配置等）
    - `browser`: 代码浏览类（目录树、文件读取等）
    """
    # 过滤版本兼容的命令
    commands_data = device_command_registry.to_dict(include_deprecated=include_deprecated)
    
    if category:
        commands_data["commands"] = [
            c for c in commands_data["commands"] 
            if c["category"] == category
        ]
        commands_data["total_count"] = len(commands_data["commands"])
    
    # 按分类分组
    grouped = {}
    for cmd in commands_data["commands"]:
        cat = cmd["category"]
        if cat not in grouped:
            grouped[cat] = []
        grouped[cat].append(cmd)
    
    return {
        "status": "ok",
        "server_version": "1.0.0",  # TODO: 可从配置读取
        "supported_commands": commands_data["commands"],
        "grouped_by_category": grouped,
        "categories": commands_data["categories"],
        "total_count": commands_data["total_count"],
        "note": "设备应实现返回的命令，并按参数要求构造响应"
    }


@router.get("/commands/specs/{command_name}")
async def get_command_spec(
    command_name: str,
):
    """
    获取单个命令的详细规格
    
    返回命令的完整定义，包括：
    - 参数说明
    - 响应字段
    - 示例请求/响应
    """
    spec = device_command_registry.get_command(command_name)
    if not spec:
        raise HTTPException(status_code=404, detail=f"命令不存在: {command_name}")
    
    return {
        "status": "ok",
        "command": {
            "name": spec.name,
            "description": spec.description,
            "category": spec.category,
            "params_detail": spec.params,
            "required_params": spec.required_params,
            "optional_params": spec.optional_params,
            "response_fields": spec.response_fields,
            "example_params": spec.example_params,
            "example_response": spec.example_response,
            "since_version": spec.since_version,
            "deprecated": spec.deprecated,
            "replacement": spec.replacement,
        }
    }


@router.get("/commands/categories")
async def get_command_categories():
    """
    获取命令分类列表
    
    返回所有可用的命令分类。
    """
    return {
        "status": "ok",
        "categories": [
            {
                "name": "traffic",
                "description": "交通控制类命令",
                "example_commands": ["adjust_signal", "clear_signal"]
            },
            {
                "name": "ops",
                "description": "运维操作类命令",
                "example_commands": ["restart", "view_log", "check_process", "sync_time", 
                                   "clear_cache", "check_network", "pull_code"]
            },
            {
                "name": "system",
                "description": "系统类命令",
                "example_commands": ["reset", "upgrade", "config_update"]
            },
            {
                "name": "browser",
                "description": "代码浏览类命令",
                "example_commands": ["list_project_tree", "read_project_file"]
            },
        ]
    }


# ==================== Agent V3: 命令历史接口 ====================

from datetime import timedelta as _timedelta
from app.models.device import DeviceCommand as _DeviceCommandModel


@router.get("/commands/history")
async def get_command_history(
    device_id: Optional[str] = None,
    intersection_id: Optional[str] = None,
    command: Optional[str] = None,
    status: Optional[str] = None,
    since_minutes: int = 60,
    limit: int = 50,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    查询开发板命令历史（Agent V3）

    - device_id 主索引
    - intersection_id 次索引（device_commands.intersection_id 列）
    - 默认 60 min 窗口，可调
    """
    try:
        stmt = select(_DeviceCommandModel)
        if device_id:
            stmt = stmt.where(_DeviceCommandModel.device_id == device_id)
        if intersection_id:
            stmt = stmt.where(_DeviceCommandModel.intersection_id == intersection_id)
        if command:
            stmt = stmt.where(_DeviceCommandModel.command == command)
        if status:
            stmt = stmt.where(_DeviceCommandModel.status == status)

        since = datetime.utcnow() - _timedelta(minutes=max(1, since_minutes))
        stmt = stmt.where(_DeviceCommandModel.created_at >= since)
        stmt = stmt.order_by(_DeviceCommandModel.created_at.desc()).limit(max(1, min(500, limit)))

        rows = (await db.execute(stmt)).scalars().all()

        commands = []
        for c in rows:
            params = c.params or {}
            result_payload = None
            if c.result:
                try:
                    result_payload = json.loads(c.result)
                except (ValueError, TypeError):
                    result_payload = c.result
            commands.append({
                "id": c.id,
                "device_id": c.device_id,
                "intersection_id": c.intersection_id,
                "command": c.command,
                "status": c.status,
                "priority": c.priority,
                "params": params,
                "source": getattr(c, 'source', None) or params.get("source"),
                "result": result_payload,
                "error_message": c.error_message,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "executed_at": c.executed_at.isoformat() if c.executed_at else None,
                "expired_at": c.expired_at.isoformat() if c.expired_at else None,
            })

        by_status = {}
        by_command = {}
        by_device = {}
        for cmd in commands:
            by_status[cmd["status"]] = by_status.get(cmd["status"], 0) + 1
            by_command[cmd["command"]] = by_command.get(cmd["command"], 0) + 1
            by_device[cmd["device_id"]] = by_device.get(cmd["device_id"], 0) + 1

        return {
            "success": True,
            "count": len(commands),
            "commands": commands,
            "summary": {
                "by_status": by_status,
                "by_command": by_command,
                "by_device": by_device,
                "window_minutes": since_minutes,
            },
            "filter": {
                "device_id": device_id,
                "intersection_id": intersection_id,
                "command": command,
                "status": status,
                "since_minutes": since_minutes,
                "limit": limit,
            }
        }
    except Exception as e:
        logger.error(f"get_command_history error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
