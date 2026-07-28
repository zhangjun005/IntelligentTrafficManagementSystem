"""
车道管理API端点
"""
from typing import List, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud, models, schemas
from app.core import deps
from app.schemas.intersection import Lane, LaneCreate, LaneUpdate

router = APIRouter()


@router.get("/", response_model=List[Lane])
async def read_lanes(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    road_id: str = Query(None, description="道路ID筛选"),
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    获取车道列表
    """
    if road_id:
        lanes = await crud.lane.get_by_road(db, road_id=road_id)
    else:
        lanes = await crud.lane.get_multi(db, skip=skip, limit=limit)

    return lanes


@router.post("/", response_model=Lane)
async def create_lane(
    *,
    db: AsyncSession = Depends(deps.get_db),
    lane_in: LaneCreate,
    current_user: models.User = Depends(deps.get_current_active_superuser),
) -> Any:
    """
    创建新车道 (需要超级管理员权限)
    """
    # 检查车道ID是否已存在
    lane = await crud.lane.get(db, id=lane_in.id)
    if lane:
        raise HTTPException(
            status_code=400,
            detail="车道ID已存在",
        )

    # 验证道路是否存在
    road = await crud.road.get(db, id=lane_in.road_id)
    if not road:
        raise HTTPException(status_code=400, detail="道路不存在")

    lane = await crud.lane.create(db, obj_in=lane_in)
    return lane


@router.get("/{lane_id}", response_model=Lane)
async def read_lane(
    *,
    db: AsyncSession = Depends(deps.get_db),
    lane_id: str,
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    根据ID获取车道详情
    """
    lane = await crud.lane.get(db, id=lane_id)
    if not lane:
        raise HTTPException(status_code=404, detail="车道不存在")
    return lane


@router.put("/{lane_id}", response_model=Lane)
async def update_lane(
    *,
    db: AsyncSession = Depends(deps.get_db),
    lane_id: str,
    lane_in: LaneUpdate,
    current_user: models.User = Depends(deps.get_current_active_superuser),
) -> Any:
    """
    更新车道信息 (需要超级管理员权限)
    """
    lane = await crud.lane.get(db, id=lane_id)
    if not lane:
        raise HTTPException(status_code=404, detail="车道不存在")

    # 验证道路是否存在
    if lane_in.road_id:
        road = await crud.road.get(db, id=lane_in.road_id)
        if not road:
            raise HTTPException(status_code=400, detail="道路不存在")

    lane = await crud.lane.update(db, db_obj=lane, obj_in=lane_in)
    return lane


@router.delete("/{lane_id}", response_model=Lane)
async def delete_lane(
    *,
    db: AsyncSession = Depends(deps.get_db),
    lane_id: str,
    current_user: models.User = Depends(deps.get_current_active_superuser),
) -> Any:
    """
    删除车道 (需要超级管理员权限)
    """
    lane = await crud.lane.get(db, id=lane_id)
    if not lane:
        raise HTTPException(status_code=404, detail="车道不存在")

    lane = await crud.lane.remove(db, id=lane_id)
    return lane
