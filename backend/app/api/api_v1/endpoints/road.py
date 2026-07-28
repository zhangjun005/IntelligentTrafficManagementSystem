"""
道路管理API端点
"""
import json
import time
from typing import List, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud, models, schemas
from app.core import deps
from app.schemas.intersection import Road, RoadCreate, RoadUpdate
from app.services.config_cache import config_cache

router = APIRouter()


@router.get("/", response_model=List[Road])
async def read_roads(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    road_type: Optional[str] = Query(None, description="道路类型筛选"),
    status: Optional[str] = Query(None, description="状态筛选"),
    intersection_id: Optional[str] = Query(None, description="路口ID筛选"),
    use_cache: bool = Query(True, description="是否使用缓存（默认True）"),
) -> Any:
    """
    获取道路列表

    结果会被缓存 5 分钟。更新道路后缓存会自动失效。
    """
    start_time = time.time()
    
    # 尝试从缓存获取（使用与缓存服务相同的 key 生成逻辑）
    if use_cache:
        cache_key = f"config:roads:limit={limit}_skip={skip}"
        if road_type:
            cache_key = f"config:roads:limit={limit}_skip={skip}_road_type={road_type}"
        cached = await config_cache.get(cache_key)
        if cached is not None:
            elapsed = time.time() - start_time
            print(f"[/roads/] 缓存命中, 耗时: {elapsed:.3f}s")
            # 如果请求不带参数，直接返回缓存
            if not road_type and not status and not intersection_id:
                return cached
            # 如果有筛选条件，在缓存结果中过滤
            roads = cached
            if status:
                roads = [road for road in roads if road.get('status') == status]
            if intersection_id:
                roads = [road for road in roads if road.get('start_intersection_id') == intersection_id or road.get('end_intersection_id') == intersection_id]
            return roads

    if intersection_id:
        roads = await crud.road.get_by_intersection(db, intersection_id=intersection_id)
    elif road_type:
        roads = await crud.road.get_by_type(db, road_type=road_type, skip=skip, limit=limit)
    else:
        roads = await crud.road.get_multi(db, skip=skip, limit=limit)

    # 如果指定了状态筛选
    if status:
        roads = [road for road in roads if road.status == status]

    # 解析 coordinates 为 list，并过滤 SQLAlchemy 内部状态
    result = []
    for road in roads:
        road_dict = road.__dict__.copy()
        # 移除 SQLAlchemy 内部状态，避免缓存过大的序列化数据
        road_dict.pop('_sa_instance_state', None)
        if road_dict.get('coordinates') and isinstance(road_dict['coordinates'], str):
            road_dict['coordinates'] = json.loads(road_dict['coordinates'])
        result.append(road_dict)

    # 缓存结果（无筛选条件时缓存完整列表）
    if use_cache and not road_type and not status and not intersection_id:
        cache_key = f"config:roads:limit={limit}_skip={skip}"
        await config_cache.set(cache_key, result, 300)

    elapsed = time.time() - start_time
    print(f"[/roads/] 数据库查询, 耗时: {elapsed:.3f}s")
    return result


@router.post("/", response_model=Road)
async def create_road(
    *,
    db: AsyncSession = Depends(deps.get_db),
    road_in: RoadCreate,
) -> Any:
    """
    创建新道路
    """
    # 检查道路ID是否已存在
    road = await crud.road.get(db, id=road_in.id)
    if road:
        raise HTTPException(
            status_code=400,
            detail="道路ID已存在",
        )

    # 如果指定了起始和结束路口，验证它们是否存在
    if road_in.start_intersection_id:
        intersection = await crud.intersection.get(db, id=road_in.start_intersection_id)
        if not intersection:
            raise HTTPException(status_code=400, detail="起始路口不存在")

    if road_in.end_intersection_id:
        intersection = await crud.intersection.get(db, id=road_in.end_intersection_id)
        if not intersection:
            raise HTTPException(status_code=400, detail="结束路口不存在")

    print(f"[API] Creating road: {road_in.model_dump_json()}")
    road = await crud.road.create(db, obj_in=road_in)

    # 失效道路缓存
    await config_cache.invalidate_roads()

    # 返回前解析 coordinates 为 list
    result = road.__dict__.copy()
    if result.get('coordinates') and isinstance(result['coordinates'], str):
        result['coordinates'] = json.loads(result['coordinates'])

    return result


@router.get("/{road_id}", response_model=Road)
async def read_road(
    *,
    db: AsyncSession = Depends(deps.get_db),
    road_id: str,
) -> Any:
    """
    根据ID获取道路详情
    """
    road = await crud.road.get(db, id=road_id)
    if not road:
        raise HTTPException(status_code=404, detail="道路不存在")
    
    # 解析 coordinates 为 list
    result = road.__dict__.copy()
    if result.get('coordinates') and isinstance(result['coordinates'], str):
        import json
        result['coordinates'] = json.loads(result['coordinates'])
    
    return result


@router.put("/{road_id}", response_model=Road)
async def update_road(
    *,
    db: AsyncSession = Depends(deps.get_db),
    road_id: str,
    road_in: RoadUpdate,
) -> Any:
    """
    更新道路信息
    """
    print(f"[API] Updating road {road_id}: {road_in.model_dump_json(exclude_unset=True)}")
    road = await crud.road.get(db, id=road_id)
    if not road:
        raise HTTPException(status_code=404, detail="道路不存在")

    # 如果更新了起始或结束路口，验证它们是否存在
    if road_in.start_intersection_id:
        intersection = await crud.intersection.get(db, id=road_in.start_intersection_id)
        if not intersection:
            raise HTTPException(status_code=400, detail="起始路口不存在")

    if road_in.end_intersection_id:
        intersection = await crud.intersection.get(db, id=road_in.end_intersection_id)
        if not intersection:
            raise HTTPException(status_code=400, detail="结束路口不存在")

    road = await crud.road.update(db, db_obj=road, obj_in=road_in)

    # 失效道路缓存
    await config_cache.invalidate_roads()

    # 返回前解析 coordinates 为 list
    result = road.__dict__.copy()
    if result.get('coordinates') and isinstance(result['coordinates'], str):
        result['coordinates'] = json.loads(result['coordinates'])

    return result


@router.delete("/{road_id}", response_model=Road)
async def delete_road(
    *,
    db: AsyncSession = Depends(deps.get_db),
    road_id: str,
) -> Any:
    """
    删除道路
    """
    road = await crud.road.get(db, id=road_id)
    if not road:
        raise HTTPException(status_code=404, detail="道路不存在")

    road = await crud.road.remove(db, id=road_id)

    # 失效道路缓存
    await config_cache.invalidate_roads()

    # 返回前解析 coordinates 为 list
    result = road.__dict__.copy()
    if result.get('coordinates') and isinstance(result['coordinates'], str):
        result['coordinates'] = json.loads(result['coordinates'])

    return result


@router.get("/{road_id}/status")
async def read_road_status(
    *,
    db: AsyncSession = Depends(deps.get_db),
    road_id: str,
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    获取道路状态信息
    """
    road = await crud.road.get(db, id=road_id)
    if not road:
        raise HTTPException(status_code=404, detail="道路不存在")

    # 获取关联的车道和摄像头数量
    lanes_count = len(await crud.lane.get_by_road(db, road_id=road_id))
    active_lanes_count = len(await crud.lane.get_active_lanes(db, road_id=road_id))
    cameras_count = len(await crud.camera.get_by_road(db, road_id=road_id))

    return {
        "road_id": road.id,
        "name": road.name,
        "status": road.status,
        "congestion_level": road.congestion_level,
        "lanes_count": lanes_count,
        "active_lanes_count": active_lanes_count,
        "cameras_count": cameras_count,
        "last_updated": road.updated_at,
    }


@router.put("/{road_id}/congestion")
async def update_road_congestion(
    *,
    db: AsyncSession = Depends(deps.get_db),
    road_id: str,
    congestion_level: float = Query(..., ge=0.0, le=1.0, description="拥堵程度 (0.0-1.0)"),
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    更新道路拥堵程度
    """
    road = await crud.road.update_congestion(
        db, road_id=road_id, congestion_level=congestion_level
    )
    if not road:
        raise HTTPException(status_code=404, detail="道路不存在")

    return {
        "road_id": road.id,
        "congestion_level": road.congestion_level,
        "updated_at": road.updated_at,
    }
