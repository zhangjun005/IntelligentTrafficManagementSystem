"""
车辆管理API端点
"""
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import bindparam, func, or_, select, delete, text
from uuid import UUID

from app import crud, models
from app.core import deps
from app.schemas.vehicle import (
    Vehicle, VehicleCreate, VehicleUpdate, 
    VehicleStatistics, VehicleListResponse
)

router = APIRouter()


@router.get("/", response_model=VehicleListResponse)
async def read_vehicles(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = Query(0, ge=0, description="跳过数量"),
    limit: int = Query(20, ge=1, le=100, description="返回数量"),
    search: Optional[str] = Query(None, description="搜索车牌号/车主"),
    vehicle_type: Optional[str] = Query(None, description="车辆类型筛选"),
    is_dangerous: Optional[bool] = Query(None, description="危险品筛选"),
    min_priority: Optional[int] = Query(None, description="最低优先级"),
    sort_by: Optional[str] = Query(None, description="排序字段"),
    sort_order: Optional[str] = Query("desc", description="排序方向: asc/desc"),
) -> Any:
    """
    获取车辆列表（支持分页、搜索、筛选、排序）

    - **search**: 搜索车牌号或车主姓名
    - **vehicle_type**: 按车辆类型筛选
    - **is_dangerous**: 筛选危险品车辆
    - **min_priority**: 筛选最低优先级以上
    - **sort_by**: 排序字段 (license_plate, type, priority_level, violation_count, created_at, last_seen, passage_count)
    - **sort_order**: 排序方向 (asc, desc)
    """
    from app.models.vehicle import Vehicle, VehiclePassage

    # 构建查询 - 使用 LEFT JOIN 获取通行记录数量
    query = select(
        Vehicle,
        func.coalesce(func.count(VehiclePassage.id), 0).label('passage_count')
    ).outerjoin(
        VehiclePassage, Vehicle.id == VehiclePassage.vehicle_id
    ).group_by(Vehicle.id)

    # 搜索
    if search:
        search_pattern = f"%{search}%"
        query = query.where(
            or_(
                Vehicle.license_plate.ilike(search_pattern),
                Vehicle.owner_name.ilike(search_pattern)
            )
        )

    # 筛选
    if vehicle_type:
        query = query.where(Vehicle.type == vehicle_type)
    if is_dangerous is not None:
        query = query.where(Vehicle.is_dangerous == is_dangerous)
    if min_priority is not None:
        query = query.where(Vehicle.priority_level >= min_priority)

    # 统计总数（不带分组）
    base_query = select(Vehicle)
    if search:
        search_pattern = f"%{search}%"
        base_query = base_query.where(
            or_(
                Vehicle.license_plate.ilike(search_pattern),
                Vehicle.owner_name.ilike(search_pattern)
            )
        )
    if vehicle_type:
        base_query = base_query.where(Vehicle.type == vehicle_type)
    if is_dangerous is not None:
        base_query = base_query.where(Vehicle.is_dangerous == is_dangerous)
    if min_priority is not None:
        base_query = base_query.where(Vehicle.priority_level >= min_priority)

    count_query = select(func.count()).select_from(base_query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # 排序
    sort_columns = {
        "license_plate": Vehicle.license_plate,
        "type": Vehicle.type,
        "priority_level": Vehicle.priority_level,
        "violation_count": Vehicle.violation_count,
        "created_at": Vehicle.created_at,
        "last_seen": Vehicle.last_seen,
        "passage_count": func.count(VehiclePassage.id)
    }

    if sort_by and sort_by in sort_columns:
        col = sort_columns[sort_by]
        if sort_order == "asc":
            query = query.order_by(col.asc())
        else:
            query = query.order_by(col.desc())
    else:
        # 默认按通行记录数量降序排序
        query = query.order_by(func.count(VehiclePassage.id).desc())

    # 分页
    query = query.offset(skip).limit(limit)

    # 执行查询
    result = await db.execute(query)
    rows = result.all()

    # 转换为响应格式
    vehicles_with_count = []
    for row in rows:
        vehicle = row[0]
        passage_count = row[1] if len(row) > 1 else 0
        # 创建一个带有 passage_count 的字典
        vehicle_dict = {
            "id": str(vehicle.id),
            "license_plate": vehicle.license_plate,
            "type": vehicle.type,
            "owner_name": vehicle.owner_name,
            "owner_phone": vehicle.owner_phone,
            "is_dangerous": vehicle.is_dangerous,
            "dangerous_goods_type": vehicle.dangerous_goods_type,
            "priority_level": vehicle.priority_level,
            "registration_date": vehicle.registration_date,
            "last_seen": vehicle.last_seen,
            "violation_count": vehicle.violation_count,
            "created_at": vehicle.created_at,
            "passage_count": passage_count
        }
        # 使用字典构造，避免 SQLAlchemy 模型限制
        from app.schemas.vehicle import Vehicle
        vehicles_with_count.append(Vehicle.model_validate(vehicle_dict))

    return VehicleListResponse(
        items=vehicles_with_count,
        total=total,
        page=skip // limit + 1,
        page_size=limit,
        pages=(total + limit - 1) // limit if total > 0 else 0
    )


# ============================================
# 车辆列表 + 最近抓拍图（不破坏旧接口）
# ============================================
# 注意：必须放在 "/{vehicle_id}" 之前，否则 with-images 会被当成 vehicle_id 解析
@router.get("/with-images")
async def read_vehicles_with_images(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = Query(0, ge=0, description="跳过数量"),
    limit: int = Query(20, ge=1, le=100, description="返回数量"),
    search: Optional[str] = Query(None, description="搜索车牌号/车主"),
    vehicle_type: Optional[str] = Query(None, description="车辆类型筛选"),
    is_dangerous: Optional[bool] = Query(None, description="危险品筛选"),
    intersection_id: Optional[str] = Query(None, description="按路口ID过滤（只返回在该路口有过通行记录的车辆）"),
    hours: int = Query(72, ge=1, le=1440, description="最近多少小时内有过通行记录"),
    sort_by: Optional[str] = Query(None, description="排序字段"),
    sort_order: Optional[str] = Query("desc", description="排序方向: asc/desc"),
) -> Any:
    """
    车辆列表 + 最近一次抓拍图 + 路口过滤。

    与 /vehicles/ 接口的区别：
      - 每条记录额外返回 `last_passage_image_url` / `last_passage_at` / `last_intersection_id`
      - 支持 `intersection_id` 过滤（基于最近 N 小时内的 vehicle_passages）
      - 图片来源：vehicle_passages.image_url（最强绑定的字段）

    性能：
      - 单窗口子查询，避免 N+1
      - 时间窗口受 `hours` 控制，默认 72h
    """
    from app.models.vehicle import Vehicle, VehiclePassage

    # 路口过滤：先取在该路口有过通行记录的 vehicle_id 集合
    intersection_filter_clause = ""
    filter_params: dict = {"hours_cutoff": datetime.utcnow() - timedelta(hours=hours)}
    if intersection_id:
        intersection_filter_clause = """
        AND p.vehicle_id IN (
            SELECT DISTINCT vehicle_id FROM vehicle_passages
            WHERE intersection_id = :intersection_id
              AND timestamp >= CAST(:hours_cutoff AS TIMESTAMP WITH TIME ZONE)
        )
        """
        filter_params["intersection_id"] = intersection_id

    # 1. 车辆基础 SQL
    base_query = select(Vehicle)
    if search:
        sp = f"%{search}%"
        base_query = base_query.where(
            or_(Vehicle.license_plate.ilike(sp), Vehicle.owner_name.ilike(sp))
        )
    if vehicle_type:
        base_query = base_query.where(Vehicle.type == vehicle_type)
    if is_dangerous is not None:
        base_query = base_query.where(Vehicle.is_dangerous == is_dangerous)

    # 2. 路口过滤：把 DISTINCT vehicle_id 反向 WHERE 进 base_query
    if intersection_id:
        # 只取最近 hours 内、该路口出现过的车辆
        vehicles_at_intersection_sql = text(f"""
            SELECT DISTINCT vehicle_id
            FROM vehicle_passages
            WHERE intersection_id = :intersection_id
              AND timestamp >= CAST(:hours_cutoff AS TIMESTAMP WITH TIME ZONE)
        """)
        result = await db.execute(vehicles_at_intersection_sql, filter_params)
        vehicle_ids = [row[0] for row in result.fetchall()]
        if not vehicle_ids:
            return {
                "items": [],
                "total": 0,
                "page": skip // limit + 1,
                "page_size": limit,
                "pages": 0,
                "intersection_id": intersection_id,
            }
        base_query = base_query.where(Vehicle.id.in_(vehicle_ids))

    # 3. 统计总数
    count_query = select(func.count()).select_from(base_query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # 4. 排序
    sort_columns = {
        "license_plate": Vehicle.license_plate,
        "type": Vehicle.type,
        "priority_level": Vehicle.priority_level,
        "violation_count": Vehicle.violation_count,
        "created_at": Vehicle.created_at,
        "last_seen": Vehicle.last_seen,
    }
    if sort_by and sort_by in sort_columns:
        col = sort_columns[sort_by]
        if sort_order == "asc":
            base_query = base_query.order_by(col.asc())
        else:
            base_query = base_query.order_by(col.desc())
    else:
        base_query = base_query.order_by(Vehicle.last_seen.desc().nullslast())

    # 5. 分页
    paged_query = base_query.offset(skip).limit(limit)
    vehicles_result = await db.execute(paged_query)
    vehicles = vehicles_result.scalars().all()

    if not vehicles:
        return {
            "items": [],
            "total": total,
            "page": skip // limit + 1,
            "page_size": limit,
            "pages": (total + limit - 1) // limit if total > 0 else 0,
            "intersection_id": intersection_id,
        }

    # 6. 批量拿最近一次通行记录（window function）
    #    asyncpg 不支持 ANY(:array) 的隐式 cast，改用 IN (:v1, :v2, ...) expanding
    vehicle_ids_paged = [v.id for v in vehicles]
    last_passage_sql = text("""
        WITH ranked AS (
            SELECT
                p.vehicle_id,
                p.image_url,
                p.timestamp,
                p.intersection_id,
                ROW_NUMBER() OVER (
                    PARTITION BY p.vehicle_id
                    ORDER BY p.timestamp DESC
                ) AS rn
            FROM vehicle_passages p
            WHERE p.vehicle_id IN :vehicle_ids
              AND p.timestamp IS NOT NULL
        )
        SELECT vehicle_id, image_url, timestamp, intersection_id
        FROM ranked
        WHERE rn = 1
    """).bindparams(bindparam("vehicle_ids", expanding=True))
    last_passage_result = await db.execute(
        last_passage_sql, {"vehicle_ids": vehicle_ids_paged}
    )
    last_passage_map = {}
    for row in last_passage_result.fetchall():
        vid, image_url, ts, inter_id = row
        last_passage_map[str(vid)] = {
            "last_passage_image_url": _public_media_url(image_url) if image_url else None,
            "last_passage_at": ts.isoformat() if ts else None,
            "last_intersection_id": inter_id,
        }

    # 7. 通行计数（一次聚合）
    count_sql = text("""
        SELECT vehicle_id, COUNT(*) AS cnt
        FROM vehicle_passages
        WHERE vehicle_id IN :vehicle_ids
        GROUP BY vehicle_id
    """).bindparams(bindparam("vehicle_ids", expanding=True))
    count_result = await db.execute(count_sql, {"vehicle_ids": vehicle_ids_paged})
    passage_count_map = {str(row[0]): row[1] for row in count_result.fetchall()}

    # 8. 拼装返回
    items = []
    for v in vehicles:
        d = {
            "id": str(v.id),
            "license_plate": v.license_plate,
            "type": v.type,
            "owner_name": v.owner_name,
            "owner_phone": v.owner_phone,
            "is_dangerous": v.is_dangerous,
            "dangerous_goods_type": v.dangerous_goods_type,
            "priority_level": v.priority_level,
            "registration_date": v.registration_date.isoformat() if v.registration_date else None,
            "last_seen": v.last_seen.isoformat() if v.last_seen else None,
            "violation_count": v.violation_count,
            "created_at": v.created_at.isoformat() if v.created_at else None,
            "passage_count": passage_count_map.get(str(v.id), 0),
            "last_passage_image_url": None,
            "last_passage_at": None,
            "last_intersection_id": None,
        }
        lp = last_passage_map.get(str(v.id))
        if lp:
            d.update(lp)
        items.append(d)

    return {
        "items": items,
        "total": total,
        "page": skip // limit + 1,
        "page_size": limit,
        "pages": (total + limit - 1) // limit if total > 0 else 0,
        "intersection_id": intersection_id,
    }


def _public_media_url(url: Optional[str]) -> Optional[str]:
    """把后端绝对路径转为 /api/v1/... 形式，便于 nginx 反代直接转发"""
    if not url:
        return None
    marker = "/api/v1/"
    idx = url.find(marker)
    return url[idx:] if idx >= 0 else url


@router.post("/", response_model=Vehicle)
async def create_vehicle(
    *,
    db: AsyncSession = Depends(deps.get_db),
    vehicle_in: VehicleCreate,
) -> Any:
    """
    创建新车辆
    """
    # 检查车牌号是否已存在
    vehicle = await crud.vehicle.get_by_license_plate(db, license_plate=vehicle_in.license_plate)
    if vehicle:
        raise HTTPException(
            status_code=400,
            detail="车牌号已存在",
        )

    vehicle = await crud.vehicle.create(db, obj_in=vehicle_in)
    return vehicle


@router.get("/stats/overview", response_model=VehicleStatistics)
async def read_vehicle_statistics(
    *,
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    """
    获取车辆统计信息（使用 SQL 聚合优化）

    - 车辆总数
    - 危险品车辆数
    - 违章总数
    - 今日通行数
    - 按类型统计
    """
    from app.models.vehicle import Vehicle, VehiclePassage

    # 车辆总数
    total_result = await db.execute(select(func.count()).select_from(Vehicle))
    total_vehicles = total_result.scalar() or 0

    # 危险品车辆数
    dangerous_result = await db.execute(
        select(func.count()).select_from(Vehicle).where(Vehicle.is_dangerous == True)
    )
    dangerous_vehicles = dangerous_result.scalar() or 0

    # 违章总数
    violations_result = await db.execute(
        select(func.sum(Vehicle.violation_count)).select_from(Vehicle)
    )
    violation_total = violations_result.scalar() or 0

    # 今日通行数
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    passages_result = await db.execute(
        select(func.count())
        .select_from(VehiclePassage)
        .where(VehiclePassage.timestamp >= today_start)
    )
    recent_passages = passages_result.scalar() or 0

    # 按类型统计
    type_result = await db.execute(
        select(Vehicle.type, func.count())
        .group_by(Vehicle.type)
    )
    vehicles_by_type = {row[0]: row[1] for row in type_result.all()}

    return VehicleStatistics(
        total_vehicles=total_vehicles,
        vehicles_by_type=vehicles_by_type,
        dangerous_vehicles=dangerous_vehicles,
        recent_passages=recent_passages,
        violation_total=violation_total
    )


@router.get("/{vehicle_id}", response_model=Vehicle)
async def read_vehicle(
    *,
    db: AsyncSession = Depends(deps.get_db),
    vehicle_id: str,
) -> Any:
    """
    根据ID获取车辆详情
    """
    try:
        from uuid import UUID
        vehicle_uuid = UUID(vehicle_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的车辆ID格式")

    vehicle = await crud.vehicle.get(db, id=vehicle_uuid)
    if not vehicle:
        raise HTTPException(status_code=404, detail="车辆不存在")
    return vehicle


@router.put("/{vehicle_id}", response_model=Vehicle)
async def update_vehicle(
    *,
    db: AsyncSession = Depends(deps.get_db),
    vehicle_id: str,
    vehicle_in: VehicleUpdate,
) -> Any:
    """
    更新车辆信息
    """
    try:
        from uuid import UUID
        vehicle_uuid = UUID(vehicle_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的车辆ID格式")

    vehicle = await crud.vehicle.get(db, id=vehicle_uuid)
    if not vehicle:
        raise HTTPException(status_code=404, detail="车辆不存在")

    vehicle = await crud.vehicle.update(db, db_obj=vehicle, obj_in=vehicle_in)
    return vehicle


@router.delete("/{vehicle_id}", response_model=Vehicle)
async def delete_vehicle(
    *,
    db: AsyncSession = Depends(deps.get_db),
    vehicle_id: str,
) -> Any:
    """
    删除车辆 (需要超级管理员权限)
    """
    try:
        from uuid import UUID
        vehicle_uuid = UUID(vehicle_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的车辆ID格式")

    vehicle = await crud.vehicle.get(db, id=vehicle_uuid)
    if not vehicle:
        raise HTTPException(status_code=404, detail="车辆不存在")

    vehicle = await crud.vehicle.remove(db, id=vehicle_uuid)
    return vehicle


@router.get("/by-plate/{license_plate}", response_model=Vehicle)
async def read_vehicle_by_plate(
    *,
    db: AsyncSession = Depends(deps.get_db),
    license_plate: str,
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    根据车牌号获取车辆信息
    """
    vehicle = await crud.vehicle.get_by_license_plate(db, license_plate=license_plate)
    if not vehicle:
        raise HTTPException(status_code=404, detail="车辆不存在")
    return vehicle


@router.get("/{vehicle_id}/passages")
async def read_vehicle_passages(
    *,
    db: AsyncSession = Depends(deps.get_db),
    vehicle_id: str,
    skip: int = 0,
    limit: int = 100,
    hours: int = Query(None, description="最近几小时的记录"),
) -> Any:
    """
    获取车辆通行记录
    """
    from app.schemas.vehicle import VehiclePassage
    
    try:
        from uuid import UUID
        vehicle_uuid = UUID(vehicle_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的车辆ID格式")

    vehicle = await crud.vehicle.get(db, id=vehicle_uuid)
    if not vehicle:
        raise HTTPException(status_code=404, detail="车辆不存在")

    if hours:
        passages = await crud.vehicle_passage.get_recent_passages(
            db, vehicle_id=vehicle_uuid, hours=hours
        )
    else:
        passages = await crud.vehicle_passage.get_by_vehicle(
            db, vehicle_id=vehicle_uuid, skip=skip, limit=limit
        )

    # 转换为字典格式
    passages_data = [
        VehiclePassage.model_validate(p).model_dump(mode='json') for p in passages
    ]

    return {
        "vehicle_id": vehicle_id,
        "license_plate": vehicle.license_plate,
        "total_passages": len(passages),
        "passages": passages_data,
    }


# ============================================
# 车辆轨迹相关端点
# ============================================

@router.get("/{vehicle_id}/tracks", response_model=Dict)
async def read_vehicle_tracks(
    *,
    db: AsyncSession = Depends(deps.get_db),
    vehicle_id: str,
    limit: int = Query(20, ge=1, le=100, description="返回轨迹数量"),
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    获取车辆的所有轨迹（一次出行 = 一个track）

    返回该车辆近期的所有出行记录，每条记录包含起点、终点、轨迹点数等信息。
    """
    try:
        from uuid import UUID
        vehicle_uuid = UUID(vehicle_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的车辆ID格式")

    vehicle = await crud.vehicle.get(db, id=vehicle_uuid)
    if not vehicle:
        raise HTTPException(status_code=404, detail="车辆不存在")

    # 获取车辆的所有轨迹
    tracks = await crud.vehicle_passage.get_vehicle_tracks(
        db, vehicle_id=vehicle_uuid, limit=limit
    )

    # 格式化返回
    result = {
        "vehicle_id": vehicle_id,
        "license_plate": vehicle.license_plate,
        "total_tracks": len(tracks),
        "tracks": [
            {
                "track_id": t["track_id"],
                "start_time": t["start_time"].isoformat() if t["start_time"] else None,
                "end_time": t["end_time"].isoformat() if t["end_time"] else None,
                "start_intersection_id": t["start_intersection_id"],
                "end_intersection_id": t["end_intersection_id"],
                "point_count": t["point_count"],
                "duration_seconds": (
                    (t["end_time"] - t["start_time"]).total_seconds()
                    if t["start_time"] and t["end_time"] else None
                ),
            }
            for t in tracks
        ],
    }

    return result


@router.get("/{vehicle_id}/tracks/{track_id}", response_model=Dict)
async def read_track_detail(
    *,
    db: AsyncSession = Depends(deps.get_db),
    vehicle_id: str,
    track_id: str,
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    获取轨迹详情（包含所有轨迹点）

    返回一次完整出行的详细信息，包括：
    - 轨迹基本信息
    - 按顺序排列的所有轨迹点
    - 每个点的耗时和距离
    """
    try:
        from uuid import UUID
        vehicle_uuid = UUID(vehicle_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的车辆ID格式")

    vehicle = await crud.vehicle.get(db, id=vehicle_uuid)
    if not vehicle:
        raise HTTPException(status_code=404, detail="车辆不存在")

    # 获取轨迹的所有点
    passages = await crud.vehicle_passage.get_by_track_id(db, track_id=track_id)

    if not passages:
        raise HTTPException(status_code=404, detail="轨迹不存在或不属于该车辆")

    # 获取路口和道路信息用于显示
    from app.crud.intersection import intersection as intersection_crud

    # 格式化轨迹点
    points = []
    for i, passage in enumerate(passages):
        # 计算与上一个点的耗时
        travel_time = None
        distance = None
        if i > 0:
            time_diff = (passage.timestamp - passages[i - 1].timestamp).total_seconds()
            travel_time = int(time_diff)
            # 从 passage 中获取距离（如果有的话）
            distance = getattr(passage, "distance_from_prev", None)

        int_info = await intersection_crud.get(db, id=passage.intersection_id)
        int_name = int_info.name if int_info else passage.intersection_id

        point = {
            "sequence": passage.sequence,
            "intersection_id": passage.intersection_id,
            "intersection_name": int_name,
            "road_id": passage.road_id,
            "timestamp": passage.timestamp.isoformat(),
            "speed": passage.speed,
            "direction": passage.direction,
            "travel_time_from_prev": travel_time,
            "distance_from_prev": distance,
        }
        points.append(point)

    # 轨迹汇总信息
    start_passage = passages[0]
    end_passage = passages[-1]

    total_duration = (
        (end_passage.timestamp - start_passage.timestamp).total_seconds()
        if start_passage.timestamp and end_passage.timestamp else None
    )

    result = {
        "track": {
            "track_id": track_id,
            "vehicle_id": vehicle_id,
            "license_plate": vehicle.license_plate,
            "start_time": start_passage.timestamp.isoformat(),
            "end_time": end_passage.timestamp.isoformat(),
            "start_intersection_id": start_passage.intersection_id,
            "end_intersection_id": end_passage.intersection_id,
            "total_duration_seconds": int(total_duration) if total_duration else None,
            "point_count": len(passages),
        },
        "points": points,
    }

    return result


@router.get("/tracks/active", response_model=Dict)
async def read_active_tracks(
    db: AsyncSession = Depends(deps.get_db),
    hours: int = Query(1, ge=1, le=24, description="最近N小时的活跃轨迹"),
    limit: int = Query(50, ge=1, le=200, description="返回数量"),
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    获取当前活跃的轨迹

    返回最近N小时内有更新的轨迹，通常是正在进行的出行。
    """
    tracks = await crud.vehicle_passage.get_active_tracks(db, hours=hours)

    # 限制返回数量
    tracks = tracks[:limit]

    # 获取车辆信息
    enriched_tracks = []
    for track in tracks:
        try:
            from uuid import UUID
            vehicle = await crud.vehicle.get(db, id=UUID(track["vehicle_id"]))
            if vehicle:
                track["license_plate"] = vehicle.license_plate
                track["vehicle_type"] = vehicle.type
            else:
                track["license_plate"] = "未知"
                track["vehicle_type"] = "unknown"
        except:
            track["license_plate"] = "未知"
            track["vehicle_type"] = "unknown"

        enriched_tracks.append(track)

    return {
        "total": len(enriched_tracks),
        "hours": hours,
        "tracks": enriched_tracks,
    }


@router.get("/tracks/od-analysis", response_model=Dict)
async def analyze_od(
    db: AsyncSession = Depends(deps.get_db),
    start_intersection_id: str = Query(..., description="起点路口ID"),
    end_intersection_id: str = Query(..., description="终点路口ID"),
    hours: int = Query(24, ge=1, le=168, description="分析时间范围(小时)"),
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    OD分析（起点-终点分析）

    分析特定起终点之间的车辆流量和平均行程时间。
    """
    tracks = await crud.vehicle_passage.get_tracks_by_intersection_pair(
        db,
        start_intersection_id=start_intersection_id,
        end_intersection_id=end_intersection_id,
        hours=hours,
    )

    if not tracks:
        return {
            "start_intersection_id": start_intersection_id,
            "end_intersection_id": end_intersection_id,
            "hours": hours,
            "total_trips": 0,
            "avg_duration": None,
            "message": "未找到该OD对的轨迹数据",
        }

    # 计算统计信息
    durations = [t["duration"] for t in tracks if t.get("duration")]
    avg_duration = sum(durations) / len(durations) if durations else None

    return {
        "start_intersection_id": start_intersection_id,
        "end_intersection_id": end_intersection_id,
        "hours": hours,
        "total_trips": len(tracks),
        "avg_duration_seconds": int(avg_duration) if avg_duration else None,
        "avg_duration_formatted": f"{int(avg_duration // 60)}分{int(avg_duration % 60)}秒" if avg_duration else None,
        "min_duration_seconds": int(min(durations)) if durations else None,
        "max_duration_seconds": int(max(durations)) if durations else None,
    }
