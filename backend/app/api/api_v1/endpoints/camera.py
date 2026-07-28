"""
摄像头管理API端点
"""
from typing import List, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud, models, schemas
from app.core import deps
from app.schemas.intersection import Camera, CameraCreate, CameraUpdate

router = APIRouter()


@router.get("/", response_model=List[Camera])
async def read_cameras(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    intersection_id: str = Query(None, description="路口ID筛选"),
    road_id: str = Query(None, description="道路ID筛选"),
    status: str = Query(None, description="状态筛选"),
    # current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    获取摄像头列表
    """
    if intersection_id:
        cameras = await crud.camera.get_by_intersection(db, intersection_id=intersection_id)
    elif road_id:
        cameras = await crud.camera.get_by_road(db, road_id=road_id)
    else:
        cameras = await crud.camera.get_multi(db, skip=skip, limit=limit)

    cameras = await crud.camera.mark_stale_offline(db, list(cameras))

    # 状态筛选
    if status:
        cameras = [camera for camera in cameras if camera.status == status]

    return cameras


@router.post("/", response_model=Camera)
async def create_camera(
    *,
    db: AsyncSession = Depends(deps.get_db),
    camera_in: CameraCreate,
    # current_user: models.User = Depends(deps.get_current_active_superuser),
) -> Any:
    """
    创建新摄像头
    """
    # 检查摄像头ID是否已存在
    camera = await crud.camera.get(db, id=camera_in.id)
    if camera:
        raise HTTPException(
            status_code=400,
            detail="摄像头ID已存在",
        )

    # 验证路口是否存在
    if camera_in.intersection_id and camera_in.intersection_id != "-1":
        intersection = await crud.intersection.get(db, id=camera_in.intersection_id)
        if not intersection:
            raise HTTPException(status_code=400, detail="路口不存在")

    # 验证道路是否存在
    if camera_in.road_id:
        road = await crud.road.get(db, id=camera_in.road_id)
        if not road:
            raise HTTPException(status_code=400, detail="道路不存在")

    # 自动计算位置
    if camera_in.intersection_id and camera_in.road_id:
        # 情况3：同时选择路口和道路 -> 道路靠近路口的1/4处
        road = await crud.road.get(db, id=camera_in.road_id)
        intersection = await crud.intersection.get(db, id=camera_in.intersection_id)
        
        if road and intersection and road.start_intersection_id and road.end_intersection_id:
            start = await crud.intersection.get(db, id=road.start_intersection_id)
            end = await crud.intersection.get(db, id=road.end_intersection_id)
            
            if start and end:
                isStart = str(intersection.id) == str(road.start_intersection_id)
                isEnd = str(intersection.id) == str(road.end_intersection_id)
                
                p1 = start if isStart else end
                p2 = end if isStart else start
                
                if isStart or isEnd:
                    lng = float(p1.longitude) + (float(p2.longitude) - float(p1.longitude)) * 0.25
                    lat = float(p1.latitude) + (float(p2.latitude) - float(p1.latitude)) * 0.25
                    camera_in.position = {
                        "type": "intersection_road",
                        "latitude": lat,
                        "longitude": lng
                    }
    elif camera_in.intersection_id and camera_in.intersection_id != "-1":
        # 路口摄像头
        intersection = await crud.intersection.get(db, id=camera_in.intersection_id)
        if intersection:
            camera_in.position = {
                "type": "intersection",
                "latitude": float(intersection.latitude),
                "longitude": float(intersection.longitude)
            }
    elif camera_in.road_id:
        # 道路中间摄像头
        road = await crud.road.get(db, id=camera_in.road_id)
        if road and road.start_intersection_id and road.end_intersection_id:
            start = await crud.intersection.get(db, id=road.start_intersection_id)
            end = await crud.intersection.get(db, id=road.end_intersection_id)
            if start and end:
                # 计算中点
                mid_lat = (float(start.latitude) + float(end.latitude)) / 2
                mid_lng = (float(start.longitude) + float(end.longitude)) / 2
                camera_in.position = {
                    "type": "road_middle",
                    "road_id": camera_in.road_id,
                    "latitude": mid_lat,
                    "longitude": mid_lng
                }

    camera = await crud.camera.create(db, obj_in=camera_in)
    return camera


@router.get("/{camera_id}", response_model=Camera)
async def read_camera(
    *,
    db: AsyncSession = Depends(deps.get_db),
    camera_id: str,
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    根据ID获取摄像头详情
    """
    camera = await crud.camera.get(db, id=camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    return camera


@router.put("/{camera_id}", response_model=Camera)
async def update_camera(
    *,
    db: AsyncSession = Depends(deps.get_db),
    camera_id: str,
    camera_in: CameraUpdate,
    # current_user: models.User = Depends(deps.get_current_active_superuser),
) -> Any:
    """
    更新摄像头信息 (需要超级管理员权限)
    """
    camera = await crud.camera.get(db, id=camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="摄像头不存在")

    # 验证路口是否存在
    if camera_in.intersection_id and camera_in.intersection_id != "-1":
        intersection = await crud.intersection.get(db, id=camera_in.intersection_id)
        if not intersection:
            raise HTTPException(status_code=400, detail="路口不存在")

    # 验证道路是否存在
    if camera_in.road_id:
        road = await crud.road.get(db, id=camera_in.road_id)
        if not road:
            raise HTTPException(status_code=400, detail="道路不存在")

    # 自动计算位置
    if camera_in.intersection_id and camera_in.road_id:
        # 情况3：同时选择路口和道路 -> 道路靠近路口的1/4处
        road = await crud.road.get(db, id=camera_in.road_id)
        intersection = await crud.intersection.get(db, id=camera_in.intersection_id)
        
        if road and intersection and road.start_intersection_id and road.end_intersection_id:
            start = await crud.intersection.get(db, id=road.start_intersection_id)
            end = await crud.intersection.get(db, id=road.end_intersection_id)
            
            if start and end:
                isStart = str(intersection.id) == str(road.start_intersection_id)
                isEnd = str(intersection.id) == str(road.end_intersection_id)
                
                p1 = start if isStart else end
                p2 = end if isStart else start
                
                if isStart or isEnd:
                    lng = float(p1.longitude) + (float(p2.longitude) - float(p1.longitude)) * 0.25
                    lat = float(p1.latitude) + (float(p2.latitude) - float(p1.latitude)) * 0.25
                    camera_in.position = {
                        "type": "intersection_road",
                        "latitude": lat,
                        "longitude": lng
                    }
    elif camera_in.intersection_id and camera_in.intersection_id != "-1":
        # 路口摄像头
        intersection = await crud.intersection.get(db, id=camera_in.intersection_id)
        if intersection:
            camera_in.position = {
                "type": "intersection",
                "latitude": float(intersection.latitude),
                "longitude": float(intersection.longitude)
            }
    elif camera_in.road_id:
        # 道路中间摄像头
        road = await crud.road.get(db, id=camera_in.road_id)
        if road and road.start_intersection_id and road.end_intersection_id:
            start = await crud.intersection.get(db, id=road.start_intersection_id)
            end = await crud.intersection.get(db, id=road.end_intersection_id)
            if start and end:
                # 计算中点
                mid_lat = (float(start.latitude) + float(end.latitude)) / 2
                mid_lng = (float(start.longitude) + float(end.longitude)) / 2
                camera_in.position = {
                    "type": "road_middle",
                    "road_id": camera_in.road_id,
                    "latitude": mid_lat,
                    "longitude": mid_lng
                }

    camera = await crud.camera.update(db, db_obj=camera, obj_in=camera_in)
    return camera


@router.delete("/{camera_id}", response_model=Camera)
async def delete_camera(
    *,
    db: AsyncSession = Depends(deps.get_db),
    camera_id: str,
    # current_user: models.User = Depends(deps.get_current_active_superuser),
) -> Any:
    """
    删除摄像头 (需要超级管理员权限)
    """
    camera = await crud.camera.get(db, id=camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="摄像头不存在")

    camera = await crud.camera.remove(db, id=camera_id)
    return camera


@router.post("/{camera_id}/heartbeat")
async def camera_heartbeat(
    *,
    db: AsyncSession = Depends(deps.get_db),
    camera_id: str,
) -> Any:
    """
    摄像头心跳 (设备自动调用)
    """
    camera = await crud.camera.update_heartbeat(db, camera_id=camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    return {"status": "ok", "camera_id": camera_id}
