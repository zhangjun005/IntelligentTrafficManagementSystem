"""
路口管理API端点
"""
from typing import Dict, List, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud, models, schemas
from app.core import deps
from app.models.device import Device, DeviceIntersection
from app.schemas.intersection import (
    Intersection, IntersectionCreate, IntersectionUpdate, 
    IntersectionListResponse, Camera, CameraListResponse
)
from app.schemas.intersection_data_source import IntersectionDataSourceCreate
from app.services.config_cache import config_cache

router = APIRouter()


@router.get("/", response_model=IntersectionListResponse)
async def read_intersections(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    intersection_type: Optional[str] = Query(None, description="路口类型筛选"),
    status: Optional[str] = Query(None, description="状态筛选"),
    use_cache: bool = Query(True, description="是否使用缓存（默认True）"),
) -> Any:
    """
    获取路口列表（演示环境不做认证）

    结果会被缓存 5 分钟。更新路口后缓存会自动失效。
    """
    # 尝试从缓存获取（使用与缓存服务相同的 key 生成逻辑）
    if use_cache:
        cache_key = f"config:intersections:limit={limit}_skip={skip}"
        if intersection_type:
            cache_key = f"config:intersections:limit={limit}_skip={skip}_intersection_type={intersection_type}"
        cached = await config_cache.get(cache_key)
        if cached:
            # 无筛选条件时直接返回缓存
            if not intersection_type and not status:
                return IntersectionListResponse(**cached)
            # 有筛选时在缓存中过滤
            intersections = cached.get('intersections', [])
            if status:
                intersections = [i for i in intersections if i.get('status') == status]
            return IntersectionListResponse(total=len(intersections), intersections=intersections)

    # 查询数据库
    if intersection_type:
        intersections = await crud.intersection.get_by_type(
            db, intersection_type=intersection_type, skip=skip, limit=limit
        )
    elif status:
        if status == "active":
            intersections = await crud.intersection.get_active(db, skip=skip, limit=limit)
        else:
            intersections = await crud.intersection.get_multi(db, skip=skip, limit=limit)
            intersections = [i for i in intersections if i.status == status]
    else:
        intersections = await crud.intersection.get_multi(db, skip=skip, limit=limit)

    # 收集所有路口ID，批量查询设备绑定信息
    intersection_ids = [i.id for i in intersections]
    device_info_map: Dict[str, Dict[str, Any]] = {}
    if intersection_ids:
        di_result = await db.execute(
            select(DeviceIntersection, Device)
            .join(Device, Device.id == DeviceIntersection.device_id)
            .where(DeviceIntersection.intersection_id.in_(intersection_ids))
            .where(DeviceIntersection.status == "active")
        )
        for di, device in di_result.all():
            if di.intersection_id not in device_info_map or di.is_primary:
                device_info_map[di.intersection_id] = {
                    "device_id": device.id,
                    "device_status": device.status,
                }

    # 过滤 SQLAlchemy 内部状态并转换为可缓存的 dict
    clean_intersections = []
    for i in intersections:
        i_dict = i.__dict__.copy() if hasattr(i, '__dict__') else {}
        i_dict.pop('_sa_instance_state', None)
        dev = device_info_map.get(i.id, {})
        i_dict["device_id"] = dev.get("device_id")
        i_dict["device_status"] = dev.get("device_status")
        clean_intersections.append(i_dict)

    result = IntersectionListResponse(
        total=len(clean_intersections),
        intersections=clean_intersections
    )

    # 缓存结果（无筛选条件时缓存完整列表）
    if use_cache and not intersection_type and not status:
        cache_key = f"config:intersections:limit={limit}_skip={skip}"
        await config_cache.set(cache_key, result.model_dump(), 300)

    return result


@router.post("/", response_model=Intersection)
async def create_intersection(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_in: IntersectionCreate,
    # current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    创建新路口
    """
    # 检查路口ID是否已存在
    intersection = await crud.intersection.get(db, id=intersection_in.id)
    if intersection:
        raise HTTPException(
            status_code=400,
            detail="路口ID已存在",
        )

    intersection = await crud.intersection.create(db, obj_in=intersection_in)

    # 自动创建数据来源记录（默认为模拟路口）
    source_in = IntersectionDataSourceCreate(
        intersection_id=intersection.id,
        data_source_type="simulation",
        is_active=True
    )
    await crud.intersection_data_source.create(db, obj_in=source_in)

    # 失效路口缓存
    await config_cache.invalidate_intersections()

    return intersection


@router.get("/{intersection_id}", response_model=Intersection)
async def read_intersection(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
    # current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    根据ID获取路口详情
    """
    intersection = await crud.intersection.get(db, id=intersection_id)
    if not intersection:
        raise HTTPException(status_code=404, detail="路口不存在")
    return intersection


@router.put("/{intersection_id}", response_model=Intersection)
async def update_intersection(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
    intersection_in: IntersectionUpdate,
    # current_user: models.User = Depends(deps.get_current_active_superuser),
) -> Any:
    """
    更新路口信息 (需要超级管理员权限)
    """
    intersection = await crud.intersection.get(db, id=intersection_id)
    if not intersection:
        raise HTTPException(status_code=404, detail="路口不存在")

    intersection = await crud.intersection.update(
        db, db_obj=intersection, obj_in=intersection_in
    )

    # 失效路口缓存
    await config_cache.invalidate_intersections()

    return intersection


@router.delete("/{intersection_id}", response_model=Intersection)
async def delete_intersection(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
    # current_user: models.User = Depends(deps.get_current_active_superuser),
) -> Any:
    """
    删除路口 (需要超级管理员权限)
    """
    intersection = await crud.intersection.get(db, id=intersection_id)
    if not intersection:
        raise HTTPException(status_code=404, detail="路口不存在")

    intersection = await crud.intersection.remove(db, id=intersection_id)

    # 失效路口缓存
    await config_cache.invalidate_intersections()

    return intersection


@router.get("/{intersection_id}/status")
async def read_intersection_status(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
    # current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    获取路口状态信息
    """
    intersection = await crud.intersection.get(db, id=intersection_id)
    if not intersection:
        raise HTTPException(status_code=404, detail="路口不存在")

    # 获取关联的道路和摄像头数量
    roads_count = len(await crud.road.get_by_intersection(db, intersection_id=intersection_id))
    cameras_count = len(await crud.camera.get_by_intersection(db, intersection_id=intersection_id))

    return {
        "intersection_id": intersection.id,
        "name": intersection.name,
        "status": intersection.status,
        "type": intersection.type,
        "roads_count": roads_count,
        "cameras_count": cameras_count,
        "last_updated": intersection.updated_at,
    }


@router.get("/{intersection_id}/cameras", response_model=CameraListResponse)
async def read_intersection_cameras(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
) -> Any:
    """
    获取路口关联的摄像头列表
    """
    intersection = await crud.intersection.get(db, id=intersection_id)
    if not intersection:
        raise HTTPException(status_code=404, detail="路口不存在")
    
    cameras = await crud.camera.get_by_intersection(db, intersection_id=intersection_id)
    cameras = await crud.camera.mark_stale_offline(db, list(cameras))
    stream_candidates = []

    devices = await crud.device.get_multi(db, skip=0, limit=1000)
    for device in devices:
        streams = await crud.device.get_device_streams(db, device_id=device.id)
        stream_candidates.extend([
            stream for stream in streams
            if stream.intersection_id == intersection_id and stream.stream_id
        ])

    normalized_camera_stream_map = {}
    fallback_streams_by_intersection = []
    for stream in stream_candidates:
        normalized_stream_id = stream.stream_id.replace("cam_", "", 1) if stream.stream_id.startswith("cam_") else stream.stream_id
        if normalized_stream_id and normalized_stream_id not in normalized_camera_stream_map:
            normalized_camera_stream_map[normalized_stream_id] = stream.stream_id
        fallback_streams_by_intersection.append(stream.stream_id)

    camera_payloads = []
    for index, camera in enumerate(cameras):
        camera_data = Camera.model_validate(camera).model_dump()
        resolved_stream_id = normalized_camera_stream_map.get(camera.id) or camera.stream_id
        if not resolved_stream_id and index < len(fallback_streams_by_intersection):
            resolved_stream_id = fallback_streams_by_intersection[index]
        camera_data["stream_id"] = resolved_stream_id
        camera_payloads.append(camera_data)
    
    return CameraListResponse(
        total=len(camera_payloads),
        cameras=camera_payloads
    )
