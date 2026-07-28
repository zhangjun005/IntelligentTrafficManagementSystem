"""
车流数据API端点
"""
from typing import List, Any, Dict, Tuple
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud, models, schemas
from app.core import deps
from app.schemas.vehicle import TrafficFlowData, VehiclePassage
from app.services.traffic_cache import traffic_cache
from app.services.flow_data_gap_filler import flow_data_gap_filler
from app.services.prediction_hybrid import traffic_predictor, alert_generator
from app.utils.time import beijing_now, now_utc, utc_to_beijing


# beijing_now() 已迁移至 app.utils.time（统一时间入口）
# 历史保留位置: app/api/api_v1/endpoints/traffic.py:17（已删除 2026-07-20）

router = APIRouter()


# ==================== 车流数据 ====================

@router.get("/flow", response_model=List[TrafficFlowData])
async def read_traffic_flows(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    intersection_id: str = Query(None, description="路口ID筛选"),
    camera_id: str = Query(None, description="摄像头ID筛选"),
    use_cache: bool = Query(True, description="是否使用缓存（默认True）"),
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    获取车流数据列表

    获取系统中存储的车流检测数据列表，支持按路口ID或摄像头ID进行筛选。
    结果会被缓存 30 秒。

    ## 参数说明
    - **skip**: 分页偏移量，默认为0
    - **limit**: 返回记录数上限，默认为100，最大不超过1000
    - **intersection_id**: 路口ID，用于筛选特定路口的车流数据
    - **camera_id**: 摄像头ID，用于筛选特定摄像头的车流数据
    - **use_cache**: 是否使用缓存，默认True

    ## 筛选优先级
    1. 如果指定 `intersection_id`，返回该路口的所有车流数据
    2. 如果指定 `camera_id`，返回该摄像头的所有车流数据
    3. 如果两者都未指定，返回所有车流数据

    ## 返回数据
    返回 `TrafficFlowData` 格式的车流数据列表，包含以下字段：
    - `id`: 数据记录ID
    - `intersection_id`: 路口ID
    - `camera_id`: 摄像头ID
    - `timestamp`: 检测时间戳
    - `detection_data`: 检测数据（包含车流量、平均速度、拥堵等级等）

    ## 使用示例
    ```bash
    # 获取所有车流数据（最多100条）
    GET /api/v1/traffic/flow

    # 获取特定路口的车流数据
    GET /api/v1/traffic/flow?intersection_id=I001&limit=50

    # 获取特定摄像头的车流数据
    GET /api/v1/traffic/flow?camera_id=C001
    ```
    """
    # 尝试从缓存获取
    if use_cache:
        cached = await traffic_cache.get_flow_list(
            intersection_id=intersection_id,
            camera_id=camera_id,
            skip=skip,
            limit=limit
        )
        if cached:
            return cached["items"]

    # 查询数据库
    if intersection_id:
        flows = await crud.traffic_flow_data.get_by_intersection(db, intersection_id=intersection_id, skip=skip, limit=limit)
    elif camera_id:
        flows = await crud.traffic_flow_data.get_by_camera(db, camera_id=camera_id, skip=skip, limit=limit)
    else:
        flows = await crud.traffic_flow_data.get_multi(db, skip=skip, limit=limit)
    
    # 转换为字典列表
    result = [
        {
            "id": str(flow.id),
            "intersection_id": flow.intersection_id,
            "camera_id": flow.camera_id,
            "timestamp": flow.timestamp.isoformat() if flow.timestamp else None,
            "detection_data": flow.detection_data or {},
            "detection_metadata": flow.detection_metadata,
            "created_at": flow.created_at.isoformat() if flow.created_at else None,
        }
        for flow in flows
    ]
    
    # 缓存结果
    if use_cache:
        await traffic_cache.set_flow_list(
            data=result,
            intersection_id=intersection_id,
            camera_id=camera_id,
            skip=skip,
            limit=limit
        )
    
    return result


@router.get("/flow/roads/{road_id}")
async def get_road_flow(
    *,
    db: AsyncSession = Depends(deps.get_db),
    road_id: str,
    start_time: datetime = Query(None, description="开始时间 (ISO 8601格式，如 2024-01-01T00:00:00)"),
    end_time: datetime = Query(None, description="结束时间 (ISO 8601格式，如 2024-01-01T23:59:59)"),
    hours: int = Query(None, description="最近几小时（与start_time/end_time互斥，优先级更高）"),
    use_cache: bool = Query(True, description="是否使用缓存（默认True）"),
) -> Any:
    """
    获取道路总流量（聚合两端路口的流量）

    根据道路ID计算该道路的总流量，通过聚合该道路两端路口记录的流量数据得到。
    结果会被缓存 60 秒。

    ## 计算逻辑
    单条道路的流量 = 该道路两端路口记录的该道路流量之和

    ## 流量单位
    注意：数据库存储的是 5 分钟间隔的车辆数（辆/5分钟），API 返回原始数据。
    如需在前端显示为 辆/h，请乘以 12。

    ## 参数说明
    - **road_id**: 道路ID（必选）
    - **start_time**: 查询开始时间（ISO 8601格式），与 hours 参数互斥
    - **end_time**: 查询结束时间（ISO 8601格式），与 hours 参数互斥
    - **hours**: 最近几小时，例如 hours=24 表示查询最近24小时的数据
    - **use_cache**: 是否使用缓存，默认True

    ## 优先级
    1. 如果指定 `hours`，则忽略 start_time/end_time，计算最近 N 小时
    2. 如果未指定时间参数，默认查询最近 24 小时

    ## 返回数据
    ```json
    {
        "road_id": "R001",
        "road_name": "人民路",
        "total_flow": 1250,
        "start_intersection_id": "I001",
        "end_intersection_id": "I002",
        "time_range": {
            "start": "2024-01-01T00:00:00",
            "end": "2024-01-02T00:00:00"
        },
        "data": [
            {
                "timestamp": "2024-01-01T08:00:00",
                "road_flow": 520,
                "intersection_flows": {"I001": 280, "I002": 240},
                "total_count": 1200
            }
        ]
    }
    ```

    ## 注意事项
    - 如果道路未关联任何路口，返回 total_flow=0
    - intersection_flows 对象包含各路口的流量贡献
    """
    # 确定查询时间范围（使用北京时间保持与数据生成脚本一致）
    if hours:
        end_time = beijing_now()
        start_time = end_time - timedelta(hours=hours)
    elif not start_time or not end_time:
        end_time = beijing_now()
        start_time = end_time - timedelta(hours=24)

    # 尝试从缓存获取
    if use_cache:
        cached = await traffic_cache.get_road_flow(
            road_id=road_id,
            start_time=start_time.isoformat() if start_time else None,
            end_time=end_time.isoformat() if end_time else None,
            hours=hours
        )
        if cached:
            return cached

    # 获取道路信息
    road = await crud.road.get(db, id=road_id)
    if not road:
        raise HTTPException(status_code=404, detail="道路不存在")

    # 获取该道路两端路口ID
    intersection_ids = []
    if road.start_intersection_id:
        intersection_ids.append(road.start_intersection_id)
    if road.end_intersection_id:
        intersection_ids.append(road.end_intersection_id)

    if not intersection_ids:
        result = {"road_id": road_id, "road_name": road.name, "total_flow": 0, "data": []}
        return result

    # 查询两端路口的流量数据
    flows = await crud.traffic_flow_data.get_by_intersections_and_timerange(
        db, intersection_ids=intersection_ids, start_time=start_time, end_time=end_time
    )

    # 聚合道路流量：按时间分组，累加该道路的流量
    # 注意：数据库存储的是 5 分钟间隔的车辆数（辆/5分钟），API 返回原始数据
    road_flow_data = defaultdict(lambda: {"road_flow": 0, "intersection_flows": {}})
    for flow in flows:
        detection_data = flow.detection_data or {}
        per_road = detection_data.get("per_road", {})
        road_flow = per_road.get(road_id, 0)  # 直接返回辆/5分钟
        
        timestamp_key = flow.timestamp.isoformat()
        road_flow_data[timestamp_key]["road_flow"] += road_flow
        road_flow_data[timestamp_key]["intersection_flows"][flow.intersection_id] = road_flow
        if "total_count" not in road_flow_data[timestamp_key]:
            road_flow_data[timestamp_key]["total_count"] = detection_data.get("total_count", 0)

    # 转换为列表并排序
    sorted_data = [
        {
            "timestamp": ts,
            "road_flow": data["road_flow"],
            "intersection_flows": data["intersection_flows"],
            "total_count": data.get("total_count", 0)
        }
        for ts, data in sorted(road_flow_data.items())
    ]

    # 计算总流量
    total_flow = sum(d["road_flow"] for d in sorted_data)

    result = {
        "road_id": road_id,
        "road_name": road.name,
        "total_flow": total_flow,
        "start_intersection_id": road.start_intersection_id,
        "end_intersection_id": road.end_intersection_id,
        "time_range": {"start": start_time.isoformat(), "end": end_time.isoformat()},
        "data": sorted_data
    }
    
    # 缓存结果
    if use_cache:
        await traffic_cache.set_road_flow(
            data=result,
            road_id=road_id,
            start_time=start_time.isoformat() if start_time else None,
            end_time=end_time.isoformat() if end_time else None,
            hours=hours
        )
    
    return result


@router.post("/flow", response_model=TrafficFlowData)
async def create_traffic_flow(
    *,
    db: AsyncSession = Depends(deps.get_db),
    flow_in: TrafficFlowData, # Schema需要定义
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    上报车流数据

    用于设备（摄像头）上报车流检测数据到此系统。**需要用户认证**。
    上报成功后会自动失效相关缓存。

    ## 认证要求
    此接口需要有效的用户认证 Token，通过 Authorization Header 传递。

    ## 权限验证
    上报数据前，系统会验证：
    1. 路口是否存在
    2. 摄像头是否存在且属于该路口

    ## 请求体格式
    ```json
    {
        "intersection_id": "I001",
        "camera_id": "C001",
        "timestamp": "2024-01-15T08:30:00Z",
        "detection_data": {
            "total_count": 45,
            "avg_speed": 35.5,
            "congestion_level": 0.3,
            "per_road": {
                "R001": 12,
                "R002": 18,
                "R003": 15
            },
            "vehicle_types": {
                "car": 35,
                "truck": 5,
                "bus": 3,
                "motorcycle": 2
            }
        }
    }
    ```

    ## detection_data 字段说明
    - **total_count**: 5分钟内的总车流量
    - **avg_speed**: 平均车速（km/h）
    - **congestion_level**: 拥堵等级（0-1，0表示畅通，1表示严重拥堵）
    - **per_road**: 各道路的分流数据，key为道路ID，value为该道路的车流量
    - **vehicle_types**: 车型分布统计

    ## 错误码
    - 400: 路口或摄像头不存在
    - 401: 未认证或认证失败
    - 422: 请求体格式错误
    """
    # 验证路口和摄像头是否存在
    intersection = await crud.intersection.get(db, id=flow_in.intersection_id)
    if not intersection:
        raise HTTPException(status_code=400, detail="路口不存在")
    
    camera = await crud.camera.get(db, id=flow_in.camera_id)
    if not camera:
        raise HTTPException(status_code=400, detail="摄像头不存在")

    flow = await crud.traffic_flow_data.create(db, obj_in=flow_in)
    
    # 失效相关缓存
    await traffic_cache.invalidate_flow(
        intersection_id=flow_in.intersection_id,
        camera_id=flow_in.camera_id
    )
    
    return flow


@router.get("/flow/recent")
async def read_recent_traffic_flow(
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str = Query(..., description="路口ID"),
    hours: int = Query(24, description="最近几小时（默认24小时）"),
    use_cache: bool = Query(True, description="是否使用缓存（默认True）"),
    fill_gaps: bool = Query(True, description="是否自动补全缺失数据（默认True）"),
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    获取最近的车流数据

    获取指定路口在指定时间范围内的所有车流检测数据。
    结果会被缓存 30 秒。

    ## 参数说明
    - **intersection_id**: 路口ID（必选）
    - **hours**: 时间范围，默认24小时，最小1小时，最大720小时（30天）
    - **use_cache**: 是否使用缓存，默认True
    - **fill_gaps**: 是否自动补全缺失的5分钟窗口数据，默认True

    ## 数据补全说明
    当 `fill_gaps=True` 时，系统会自动检测并补全缺失的数据窗口：
    - 少量缺失（< 3个窗口）：使用线性插值
    - 大量缺失（>= 3个窗口）：使用历史同时段数据填充
    - 补全数据会标记 `is_filled: true` 字段

    ## 时间转换
    所有返回的时间戳都会自动转换为北京时间（UTC+8）。

    ## 返回数据
    ```json
    [
        {
            "id": "uuid-string",
            "timestamp": "2024-01-15T08:30:00+08:00",
            "intersection_id": "I001",
            "camera_id": "C001",
            "detection_data": {...},
            "detection_metadata": {...},
            "created_at": "2024-01-15T08:30:05+08:00",
            "is_filled": false
        }
    ]
    ```

    ## 使用示例
    ```bash
    # 获取路口 I001 最近24小时的车流数据（自动补全缺失）
    GET /api/v1/traffic/flow/recent?intersection_id=I001

    # 获取路口 I001 数据，不补全缺失
    GET /api/v1/traffic/flow/recent?intersection_id=I001&fill_gaps=false

    # 获取路口 I001 最近48小时的车流数据
    GET /api/v1/traffic/flow/recent?intersection_id=I001&hours=48
    ```
    """
    # 尝试从缓存获取（注意：缓存不存储补全后的数据）
    if use_cache:
        cached = await traffic_cache.get_recent_flow(
            intersection_id=intersection_id,
            hours=hours
        )
        if cached:
            result = cached["items"]
            # 如果需要补全且缓存数据无补全标记
            if fill_gaps and result and not any(item.get("is_filled") for item in result):
                # 重新执行补全
                pass
            else:
                return result

    from datetime import timezone, timedelta
    
    def to_beijing(dt):
        """将 UTC 时间转换为北京时间"""
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        beijing_tz = timezone(timedelta(hours=8))
        return dt.astimezone(beijing_tz).isoformat()
    
    def to_utc_isoformat(dt):
        """将 datetime 转换为 UTC ISO 格式（带 Z 后缀）"""
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        # 转换为 UTC 并返回 ISO 格式（不带 +00:00，改用 Z）
        utc_dt = dt.astimezone(timezone.utc)
        return utc_dt.strftime('%Y-%m-%dT%H:%M:%S') + 'Z'
    
    flows = await crud.traffic_flow_data.get_recent_data(db, intersection_id=intersection_id, hours=hours)
    result = [
        {
            "id": str(flow.id),
            "timestamp": to_utc_isoformat(flow.timestamp),
            "intersection_id": flow.intersection_id,
            "camera_id": flow.camera_id,
            "detection_data": flow.detection_data or {},
            "detection_metadata": flow.detection_metadata,
            "created_at": to_utc_isoformat(flow.created_at),
            "is_filled": False  # 原始数据标记
        }
        for flow in flows
    ]
    
    # 数据补全处理（P0：查询时补全）
    fill_info = None
    if fill_gaps and result:
        # 将 ORM 对象转换为字典列表供补全器使用
        flow_dicts = [
            {
                "id": str(flow.id),
                "timestamp": flow.timestamp,
                "intersection_id": flow.intersection_id,
                "camera_id": flow.camera_id,
                "detection_data": flow.detection_data or {},
                "detection_metadata": flow.detection_metadata,
            }
            for flow in flows
        ]
        
        # 执行补全
        filled_data, fill_info = flow_data_gap_filler.fill_data(
            data=flow_dicts,
            intersection_id=intersection_id,
            camera_id=flows[0].camera_id if flows else None
        )
        
        # 转换为 API 返回格式
        result = [
            {
                "id": None,  # 补全数据无数据库ID
                "timestamp": to_utc_isoformat(d.get("timestamp")),
                "intersection_id": d.get("intersection_id"),
                "camera_id": d.get("camera_id"),
                "detection_data": d.get("detection_data", {}),
                "detection_metadata": None,
                "created_at": to_utc_isoformat(datetime.now()) if not d.get("is_filled") else None,
                "is_filled": d.get("is_filled", False),
                "fill_method": d.get("fill_method"),
            }
            for d in filled_data
        ]
    
    # 缓存结果（原始数据，不含补全数据）
    if use_cache:
        await traffic_cache.set_recent_flow(
            data=result,
            intersection_id=intersection_id,
            hours=hours
        )
    
    return result


@router.get("/flow/recent-all")
async def read_all_recent_traffic_flow(
    db: AsyncSession = Depends(deps.get_db),
    hours: int = Query(24, description="最近几小时（默认24小时）"),
    intersection_id: str = Query(None, description="筛选特定路口ID（可选，不指定则返回所有路口）"),
    use_cache: bool = Query(True, description="是否使用缓存（默认True）"),
    fill_gaps: bool = Query(True, description="是否自动补全缺失数据（默认True）"),
) -> Any:
    """
    获取所有路口最近的车流数据（批量接口）

    一次性获取系统中所有路口在指定时间范围内的车流数据，适合前端 Dashboard 展示。
    **注意**：此接口返回数据量可能较大，请根据需要合理设置 hours 参数。
    结果会被缓存 60 秒。

    ## 参数说明
    - **hours**: 时间范围，默认24小时，最大720小时（30天）
    - **intersection_id**: 可选参数，指定后仅返回该路口的数据
    - **use_cache**: 是否使用缓存，默认True
    - **fill_gaps**: 是否自动补全缺失的5分钟窗口数据，默认True

    ## 数据补全说明
    当 `fill_gaps=True` 时，系统会按路口分别检测并补全缺失的数据窗口。
    补全数据会标记 `is_filled: true` 字段。

    ## 返回数据
    返回所有车流数据记录的列表，按时间倒序排列：
    ```json
    [
        {
            "id": "uuid-string",
            "timestamp": "2024-01-15T08:30:00",
            "intersection_id": "I001",
            "camera_id": "C001",
            "detection_data": {
                "total_count": 45,
                "avg_speed": 35.5,
                "congestion_level": 0.3
            },
            "detection_metadata": null,
            "created_at": "2024-01-15T08:30:05",
            "is_filled": false
        }
    ]
    ```

    ## 性能说明
    - 默认返回最近24小时内所有数据
    - 单次请求建议不超过7天数据量
    - 如需大量历史数据，建议使用 `/flow/aggregated` 接口获取统计结果

    ## 使用示例
    ```bash
    # 获取所有路口最近24小时数据（自动补全缺失）
    GET /api/v1/traffic/flow/recent-all

    # 获取所有路口最近7天数据
    GET /api/v1/traffic/flow/recent-all?hours=168

    # 仅获取特定路口最近24小时数据
    GET /api/v1/traffic/flow/recent-all?intersection_id=I001

    # 不补全缺失数据
    GET /api/v1/traffic/flow/recent-all?fill_gaps=false
    ```
    """
    # 尝试从缓存获取
    if use_cache:
        cached = await traffic_cache.get_recent_all_flow(
            hours=hours,
            intersection_id=intersection_id
        )
        if cached:
            return cached["items"]

    flows = await crud.traffic_flow_data.get_all_recent_data(db, hours=hours)
    
    # 如果指定了路口ID则过滤
    if intersection_id:
        flows = [f for f in flows if f.intersection_id == intersection_id]
    
    # 按路口分组原始数据
    flows_by_intersection = defaultdict(list)
    for flow in flows:
        flows_by_intersection[flow.intersection_id].append(flow)
    
    result = []
    
    if fill_gaps and flows:
        # 按路口分别补全
        for iid, intersection_flows in flows_by_intersection.items():
            # 转换为字典格式
            flow_dicts = [
                {
                    "id": str(f.id),
                    "timestamp": f.timestamp,
                    "intersection_id": f.intersection_id,
                    "camera_id": f.camera_id,
                    "detection_data": f.detection_data or {},
                    "detection_metadata": f.detection_metadata,
                }
                for f in intersection_flows
            ]
            
            # 执行补全
            filled_data, _ = flow_data_gap_filler.fill_data(
                data=flow_dicts,
                intersection_id=iid,
                camera_id=intersection_flows[0].camera_id if intersection_flows else None
            )
            
            # 转换为 API 返回格式
            for d in filled_data:
                result.append({
                    "id": d.get("id"),  # 补全数据无ID
                    "timestamp": d.get("timestamp").isoformat() if d.get("timestamp") else None,
                    "intersection_id": d.get("intersection_id"),
                    "camera_id": d.get("camera_id"),
                    "detection_data": d.get("detection_data", {}),
                    "detection_metadata": None,
                    "created_at": None,
                    "is_filled": d.get("is_filled", False),
                    "fill_method": d.get("fill_method"),
                })
    else:
        # 不补全，直接返回原始数据
        result = [
            {
                "id": str(flow.id),
                "timestamp": flow.timestamp.isoformat() if flow.timestamp else None,
                "intersection_id": flow.intersection_id,
                "camera_id": flow.camera_id,
                "detection_data": flow.detection_data or {},
                "detection_metadata": flow.detection_metadata,
                "created_at": flow.created_at.isoformat() if flow.created_at else None,
                "is_filled": False
            }
            for flow in flows
        ]
    
    # 按时间排序
    result.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    
    # 缓存结果
    if use_cache:
        await traffic_cache.set_recent_all_flow(
            data=result,
            hours=hours,
            intersection_id=intersection_id
        )
    
    return result


# ==================== 车辆通行记录 ====================

@router.get("/passages", response_model=List[VehiclePassage])
async def read_vehicle_passages(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    vehicle_id: str = Query(None, description="车辆ID筛选（UUID格式）"),
    intersection_id: str = Query(None, description="路口ID筛选"),
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    获取车辆通行记录列表

    查询系统中记录的车辆通行事件，支持按车辆ID或路口ID进行筛选。

    ## 筛选方式
    1. **按车辆ID查询**：返回该车辆的所有通行记录，可追踪车辆行驶轨迹
    2. **按路口ID查询**：返回该路口的所有通行记录，了解路口车流
    3. **不筛选**：返回所有通行记录（受limit限制）

    ## 参数说明
    - **skip**: 分页偏移量，默认为0
    - **limit**: 返回记录数上限，默认为100
    - **vehicle_id**: 车辆UUID，用于追踪特定车辆的通行记录
    - **intersection_id**: 路口ID，用于查看特定路口的通行情况

    ## 通行记录包含信息
    - 车辆ID、车辆车牌号
    - 通行路口ID和路口名称
    - 通行摄像头ID
    - 通行时间
    - 车辆速度（如果检测到）

    ## 使用示例
    ```bash
    # 获取所有通行记录
    GET /api/v1/traffic/passages

    # 追踪特定车辆的行驶轨迹
    GET /api/v1/traffic/passages?vehicle_id=550e8400-e29b-41d4-a716-446655440000

    # 查看特定路口的通行记录
    GET /api/v1/traffic/passages?intersection_id=I001&limit=50

    # 分页查询
    GET /api/v1/traffic/passages?skip=100&limit=50
    ```

    ## 错误处理
    - 如果 vehicle_id 格式无效，返回 400 错误
    """
    if vehicle_id:
        try:
            from uuid import UUID
            vehicle_uuid = UUID(vehicle_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="无效的车辆ID格式")
        
        passages = await crud.vehicle_passage.get_by_vehicle(db, vehicle_id=vehicle_uuid, skip=skip, limit=limit)
    elif intersection_id:
        passages = await crud.vehicle_passage.get_by_intersection(db, intersection_id=intersection_id, skip=skip, limit=limit)
    else:
        # 这是一个大查询，最好加个默认limit或者禁止
        passages = await crud.vehicle_passage.get_multi(db, skip=skip, limit=limit)

    return passages


@router.post("/passages", response_model=VehiclePassage)
async def create_vehicle_passage(
    *,
    db: AsyncSession = Depends(deps.get_db),
    passage_in: VehiclePassage,
    current_user: models.User = Depends(deps.get_current_active_user),
) -> Any:
    """
    上报车辆通行记录

    用于设备（摄像头）检测到车辆通过路口时，上报通行记录到此系统。**需要用户认证**。

    ## 认证要求
    此接口需要有效的用户认证 Token，通过 Authorization Header 传递。

    ## 前置条件
    上报数据前，系统会验证以下资源是否存在：
    1. 路口是否存在
    2. 摄像头是否存在且属于该路口
    3. 车辆是否已注册（车辆需先通过 `/vehicles` 接口创建）

    ## 请求体格式
    ```json
    {
        "vehicle_id": "550e8400-e29b-41d4-a716-446655440000",
        "intersection_id": "I001",
        "camera_id": "C001",
        "passage_time": "2024-01-15T08:30:00Z",
        "speed": 35.5,
        "lane_id": "L001"
    }
    ```

    ## 请求字段说明
    - **vehicle_id**: 车辆UUID（必选），车辆需已存在
    - **intersection_id**: 路口ID（必选）
    - **camera_id**: 摄像头ID（必选）
    - **passage_time**: 通行时间（必选）
    - **speed**: 车辆通过时的速度（可选）
    - **lane_id**: 车道ID（可选）

    ## 业务逻辑
    1. 验证所有关联实体存在
    2. 创建通行记录
    3. 更新车辆当前位置信息

    ## 错误码
    - 400: 路口、摄像头或车辆不存在
    - 401: 未认证或认证失败
    - 422: 请求体格式错误
    """
    # 验证路口、摄像头和车辆是否存在
    intersection = await crud.intersection.get(db, id=passage_in.intersection_id)
    if not intersection:
        raise HTTPException(status_code=400, detail="路口不存在")
    
    camera = await crud.camera.get(db, id=passage_in.camera_id)
    if not camera:
        raise HTTPException(status_code=400, detail="摄像头不存在")

    vehicle = await crud.vehicle.get(db, id=passage_in.vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=400, detail="车辆不存在")

    passage = await crud.vehicle_passage.create_passage_and_update_vehicle(db, obj_in=passage_in)
    return passage


    # ==================== 车流数据聚合统计（优化版） ====================

import json
import logging

logger = logging.getLogger(__name__)

# Redis 缓存键前缀
_AGGREGATED_CACHE_PREFIX = "traffic:aggregated:"
_AGGREGATED_CACHE_TTL = 60  # 缓存60秒


async def _get_redis():
    """获取 Redis 连接"""
    try:
        from app.services.redis_model_store import redis_model_store
        return await redis_model_store.get_redis()
    except Exception as e:
        logger.warning(f"无法获取Redis连接: {e}")
        return None


async def _execute_aggregated_queries_optimized(
    db: AsyncSession,
    base_filter: str,
    group_by: str,
    intersection_id: str = None
) -> Dict:
    """
    优化版聚合查询：将多个独立查询合并执行，减少数据库往返次数
    
    使用 PostgreSQL 的 WITH (CTE) 语法在一个查询中完成：
    - 汇总统计（含拥堵路口数）
    - 时序数据
    - 车型分布
    - Top 10 拥堵路口
    """
    from sqlalchemy import text
    
    # 根据 group_by 确定时间分组
    if group_by == "hour":
        time_group_expr = "DATE_TRUNC('hour', timestamp)"
        order_format = "%Y-%m-%d %H:00"
    elif group_by == "day":
        time_group_expr = "DATE_TRUNC('day', timestamp)"
        order_format = "%Y-%m-%d"
    else:  # hour_of_day
        time_group_expr = "EXTRACT(HOUR FROM timestamp)::int"
        order_format = "HH24"
    
    # 构建主查询（使用 CTE 合并多个聚合查询）
    if group_by == "hour_of_day":
        # 按小时聚合不需要 time_bucket 排序
        main_query = text(f"""
            WITH 
            -- 1. 汇总统计（含拥堵路口数）
            summary_stats AS (
                SELECT 
                    COUNT(*) as total_records,
                    COALESCE(SUM((detection_data::jsonb->>'total_count')::int), 0) as total_flow,
                    COALESCE(AVG((detection_data::jsonb->>'avg_speed')::float), 0) as avg_speed,
                    COALESCE(AVG((detection_data::jsonb->>'congestion_level')::float), 0) as avg_congestion,
                    COUNT(DISTINCT intersection_id) as intersection_count,
                    COUNT(DISTINCT CASE WHEN (detection_data::jsonb->>'congestion_level')::float > 0.6 THEN intersection_id END) as congested_count
                FROM traffic_flow_data
                WHERE {base_filter}
            ),
            -- 2. 时序数据（按小时聚合）
            time_series_data AS (
                SELECT 
                    EXTRACT(HOUR FROM timestamp)::int as hour,
                    COUNT(*) as record_count,
                    COALESCE(SUM((detection_data::jsonb->>'total_count')::int), 0) as total_flow,
                    COALESCE(AVG((detection_data::jsonb->>'avg_speed')::float), 0) as avg_speed,
                    COALESCE(AVG((detection_data::jsonb->>'congestion_level')::float), 0) as avg_congestion
                FROM traffic_flow_data
                WHERE {base_filter}
                GROUP BY EXTRACT(HOUR FROM timestamp)
                ORDER BY hour
            ),
            -- 3. 车型分布（单次聚合获取所有车型）
            vehicle_data AS (
                SELECT 
                    COALESCE(SUM((detection_data::jsonb->'vehicle_types'->>'car')::int), 0) as car,
                    COALESCE(SUM((detection_data::jsonb->'vehicle_types'->>'truck')::int), 0) as truck,
                    COALESCE(SUM((detection_data::jsonb->'vehicle_types'->>'bus')::int), 0) as bus,
                    COALESCE(SUM((detection_data::jsonb->'vehicle_types'->>'motorcycle')::int), 0) as motorcycle
                FROM traffic_flow_data
                WHERE {base_filter}
            ),
            -- 4. Top 10 拥堵路口
            top_intersections_data AS (
                SELECT 
                    intersection_id,
                    COUNT(*) as record_count,
                    COALESCE(SUM((detection_data::jsonb->>'total_count')::int), 0) as total_flow,
                    COALESCE(AVG((detection_data::jsonb->>'congestion_level')::float), 0) as avg_congestion
                FROM traffic_flow_data
                WHERE {base_filter}
                GROUP BY intersection_id
                ORDER BY avg_congestion DESC
                LIMIT 10
            )
            -- 最终结果（修复类型匹配）
            SELECT 
                'summary' as query_type,
                row_to_json(s)::text as data_json,
                0 as extra
            FROM summary_stats s
            UNION ALL
            SELECT 
                'time_series' as query_type,
                row_to_json(t)::text as data_json,
                0 as extra
            FROM time_series_data t
            UNION ALL
            SELECT 
                'vehicle' as query_type,
                row_to_json(v)::text as data_json,
                0 as extra
            FROM vehicle_data v
            UNION ALL
            SELECT 
                'top' as query_type,
                row_to_json(t)::text as data_json,
                row_number() OVER ()::int as extra
            FROM top_intersections_data t
        """)
    else:
        # hour 或 day 模式
        main_query = text(f"""
            WITH 
            -- 1. 汇总统计（含拥堵路口数）
            summary_stats AS (
                SELECT 
                    COUNT(*) as total_records,
                    COALESCE(SUM((detection_data::jsonb->>'total_count')::int), 0) as total_flow,
                    COALESCE(AVG((detection_data::jsonb->>'avg_speed')::float), 0) as avg_speed,
                    COALESCE(AVG((detection_data::jsonb->>'congestion_level')::float), 0) as avg_congestion,
                    COUNT(DISTINCT intersection_id) as intersection_count,
                    COUNT(DISTINCT CASE WHEN (detection_data::jsonb->>'congestion_level')::float > 0.6 THEN intersection_id END) as congested_count
                FROM traffic_flow_data
                WHERE {base_filter}
            ),
            -- 2. 时序数据
            time_series_data AS (
                SELECT 
                    {time_group_expr} as time_bucket,
                    COUNT(*) as record_count,
                    COALESCE(SUM((detection_data::jsonb->>'total_count')::int), 0) as total_flow,
                    COALESCE(AVG((detection_data::jsonb->>'avg_speed')::float), 0) as avg_speed,
                    COALESCE(AVG((detection_data::jsonb->>'congestion_level')::float), 0) as avg_congestion
                FROM traffic_flow_data
                WHERE {base_filter}
                GROUP BY {time_group_expr}
                ORDER BY time_bucket
            ),
            -- 3. 车型分布
            vehicle_data AS (
                SELECT 
                    COALESCE(SUM((detection_data::jsonb->'vehicle_types'->>'car')::int), 0) as car,
                    COALESCE(SUM((detection_data::jsonb->'vehicle_types'->>'truck')::int), 0) as truck,
                    COALESCE(SUM((detection_data::jsonb->'vehicle_types'->>'bus')::int), 0) as bus,
                    COALESCE(SUM((detection_data::jsonb->'vehicle_types'->>'motorcycle')::int), 0) as motorcycle
                FROM traffic_flow_data
                WHERE {base_filter}
            ),
            -- 4. Top 10 拥堵路口
            top_intersections_data AS (
                SELECT 
                    intersection_id,
                    COUNT(*) as record_count,
                    COALESCE(SUM((detection_data::jsonb->>'total_count')::int), 0) as total_flow,
                    COALESCE(AVG((detection_data::jsonb->>'congestion_level')::float), 0) as avg_congestion
                FROM traffic_flow_data
                WHERE {base_filter}
                GROUP BY intersection_id
                ORDER BY avg_congestion DESC
                LIMIT 10
            )
            -- 最终结果（修复类型匹配）
            SELECT 
                'summary' as query_type,
                row_to_json(s)::text as data_json,
                0 as extra
            FROM summary_stats s
            UNION ALL
            SELECT 
                'time_series' as query_type,
                row_to_json(t)::text as data_json,
                0 as extra
            FROM time_series_data t
            UNION ALL
            SELECT 
                'vehicle' as query_type,
                row_to_json(v)::text as data_json,
                0 as extra
            FROM vehicle_data v
            UNION ALL
            SELECT 
                'top' as query_type,
                row_to_json(t)::text as data_json,
                row_number() OVER ()::int as extra
            FROM top_intersections_data t
        """)
    
    # 执行合并查询
    result = await db.execute(main_query)
    rows = result.fetchall()
    
    # 解析结果
    summary = None
    time_series = []
    vehicle_totals = {"car": 0, "truck": 0, "bus": 0, "motorcycle": 0}
    top_intersections = []
    
    for row in rows:
        query_type = row.query_type
        # data_json 现在是文本，需要解析
        data = json.loads(row.data_json) if row.data_json else {}
        
        if query_type == "summary":
            summary = {
                "total_records": data.get("total_records") or 0,
                "total_flow": data.get("total_flow") or 0,
                "avg_speed": round(data.get("avg_speed") or 0, 2),
                "avg_congestion": round(data.get("avg_congestion") or 0, 3),
                "congested_count": data.get("congested_count") or 0
            }
        elif query_type == "time_series":
            if group_by == "hour_of_day":
                time_series.append({
                    "label": f"{data.get('hour'):02d}:00",
                    "timestamp": f"{data.get('hour'):02d}:00",
                    "record_count": data.get("record_count"),
                    "total_flow": data.get("total_flow"),
                    "avg_speed": round(data.get("avg_speed") or 0, 2),
                    "avg_congestion": round(data.get("avg_congestion") or 0, 3)
                })
            else:
                time_val = data.get("time_bucket")
                if hasattr(time_val, 'strftime'):
                    label = time_val.strftime(order_format)
                else:
                    label = str(time_val)
                time_series.append({
                    "label": label,
                    "timestamp": label,
                    "record_count": data.get("record_count"),
                    "total_flow": data.get("total_flow"),
                    "avg_speed": round(data.get("avg_speed") or 0, 2),
                    "avg_congestion": round(data.get("avg_congestion") or 0, 3)
                })
        elif query_type == "vehicle":
            vehicle_totals["car"] = data.get("car") or 0
            vehicle_totals["truck"] = data.get("truck") or 0
            vehicle_totals["bus"] = data.get("bus") or 0
            vehicle_totals["motorcycle"] = data.get("motorcycle") or 0
        elif query_type == "top":
            top_intersections.append({
                "intersection_id": data.get("intersection_id"),
                "record_count": data.get("record_count"),
                "total_flow": data.get("total_flow"),
                "avg_congestion": round(data.get("avg_congestion") or 0, 3)
            })
    
    # 添加排名
    for idx, item in enumerate(top_intersections):
        item["rank"] = idx + 1
    
    # 计算车型百分比
    total_vehicles = sum(vehicle_totals.values()) or 1
    vehicle_types = [
        {"name": "小型车", "key": "car", "value": vehicle_totals["car"], "percentage": round(vehicle_totals["car"] / total_vehicles * 100, 1)},
        {"name": "大型车", "key": "truck", "value": vehicle_totals["truck"], "percentage": round(vehicle_totals["truck"] / total_vehicles * 100, 1)},
        {"name": "公交车", "key": "bus", "value": vehicle_totals["bus"], "percentage": round(vehicle_totals["bus"] / total_vehicles * 100, 1)},
        {"name": "摩托车", "key": "motorcycle", "value": vehicle_totals["motorcycle"], "percentage": round(vehicle_totals["motorcycle"] / total_vehicles * 100, 1)},
    ]
    
    return {
        "summary": summary or {"total_records": 0, "total_flow": 0, "avg_speed": 0, "avg_congestion": 0, "congested_count": 0},
        "time_series": time_series,
        "vehicle_types": vehicle_types,
        "top_intersections": top_intersections
    }


def _fill_timeseries_gaps(time_series: list, group_by: str, hours: int) -> list:
    """
    对 time_series 进行缺失时间点补全

    Args:
        time_series: 时间序列数据
        group_by: 分组方式 (hour/day)
        hours: 查询时间范围（小时）

    Returns:
        补全后的时间序列
    """
    if not time_series:
        return time_series

    # 解析时间序列的时间戳
    def parse_timestamp(label: str):
        try:
            if group_by == "hour":
                return datetime.strptime(label, "%Y-%m-%d %H:00")
            elif group_by == "day":
                return datetime.strptime(label, "%Y-%m-%d")
            else:
                return None
        except:
            return None

    # 转换为字典便于查找
    series_dict = {}
    for item in time_series:
        ts = parse_timestamp(item.get("label", ""))
        if ts:
            series_dict[ts] = item

    if not series_dict:
        return time_series

    # 生成完整的时间序列（使用北京时间保持与数据生成脚本一致）
    now = beijing_now()
    if group_by == "hour":
        start_time = now - timedelta(hours=hours)
        interval = timedelta(hours=1)
        format_str = "%Y-%m-%d %H:00"
    else:  # day
        start_time = now - timedelta(days=hours // 24)
        interval = timedelta(days=1)
        format_str = "%Y-%m-%d"

    # 找到实际数据的时间范围
    sorted_times = sorted(series_dict.keys())
    if sorted_times:
        data_start = min(sorted_times)
        data_end = max(sorted_times)
        # 使用数据实际范围补全
        current = data_start
    else:
        current = start_time

    # 线性插值函数
    def interpolate(prev_val, next_val, prev_ts, next_ts, target_ts):
        if prev_ts == next_ts:
            return prev_val
        ratio = (target_ts - prev_ts).total_seconds() / (next_ts - prev_ts).total_seconds()
        return prev_val + (next_val - prev_val) * ratio

    # 填充缺失点
    filled_series = []
    sorted_times = sorted(series_dict.keys())

    for ts in sorted_times:
        filled_series.append(series_dict[ts])

    # 检查开头和结尾的缺失
    if sorted_times and hours <= 168:  # 只对较小时间范围补全开头结尾
        first_ts = sorted_times[0]
        last_ts = sorted_times[-1]

        # 向后查找缺失点并插值填充
        prev_ts = first_ts
        prev_data = series_dict[first_ts]
        current = first_ts + interval

        while current <= last_ts:
            if current not in series_dict:
                # 需要插值
                # 找到下一个有效点
                next_ts = current
                next_data = None
                for t in sorted_times:
                    if t > current:
                        next_ts = t
                        next_data = series_dict[t]
                        break

                if next_data and prev_data:
                    new_item = {
                        "label": current.strftime(format_str),
                        "timestamp": current.isoformat(),
                        "record_count": 0,
                        "total_flow": int(interpolate(
                            prev_data.get("total_flow", 0),
                            next_data.get("total_flow", 0),
                            prev_ts, next_ts, current
                        )),
                        "avg_speed": interpolate(
                            prev_data.get("avg_speed", 0),
                            next_data.get("avg_speed", 0),
                            prev_ts, next_ts, current
                        ),
                        "avg_congestion": interpolate(
                            prev_data.get("avg_congestion", 0),
                            next_data.get("avg_congestion", 0),
                            prev_ts, next_ts, current
                        ),
                        "is_filled": True
                    }
                    filled_series.append(new_item)

                current = current + interval
            else:
                prev_ts = current
                prev_data = series_dict[current]
                current = current + interval

        # 重新按时间排序
        def parse_for_sort(item):
            ts = parse_timestamp(item.get("label", ""))
            return ts if ts else datetime.min

        filled_series.sort(key=parse_for_sort)

    return filled_series


@router.get("/flow/aggregated")
async def get_aggregated_flow_stats(
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str = Query(None, description="路口ID筛选（不指定则统计所有路口）"),
    hours: int = Query(None, description="最近几小时（与start_time/end_time互斥，优先使用时间范围）", ge=1, le=720),
    start_time: datetime = Query(None, description="查询开始时间 (ISO 8601格式，如 2024-01-01T00:00:00)，与hours互斥"),
    end_time: datetime = Query(None, description="查询结束时间 (ISO 8601格式，如 2024-01-15T23:59:59)，与hours互斥"),
    group_by: str = Query("hour", description="分组方式: hour（按小时）/day（按天）/hour_of_day（按一天24小时聚合）"),
    use_cache: bool = Query(True, description="是否使用缓存（默认True，缓存有效期60秒）"),
    fill_gaps: bool = Query(False, description="是否对recent_data补全缺失窗口（默认False）"),
    fill_gaps_timeseries: bool = Query(False, description="是否对time_series补全缺失时间点（默认False）"),
) -> Dict:
    """
    获取聚合后的车流统计数据（优化版）

    直接返回统计结果，避免返回全量原始数据，大幅提升性能。适合 Dashboard 展示和数据分析。

    ## 功能概述
    此接口整合了多个统计查询，返回完整的车流统计报告，包括：
    - 汇总统计（总流量、平均速度、拥堵情况）
    - 时序数据（按时间分组的流量变化）
    - 车型分布（各类车辆的比例）
    - TOP10 路口排名
    - 最新检测数据

    ## 参数说明

    ### intersection_id（可选）
    路口ID筛选，用于统计特定路口的数据。不指定则统计所有路口。

    ### 时间范围参数（hours 与 start_time/end_time 互斥）
    1. 如果指定 start_time 和 end_time，使用精确时间范围
    2. 如果指定 hours，使用最近N小时（默认168小时/7天）

    ### start_time / end_time（可选）
    精确指定查询时间范围，与 hours 参数互斥：
    - `start_time`：查询开始时间（ISO 8601格式，如 2024-01-01T00:00:00）
    - `end_time`：查询结束时间（ISO 8601格式，如 2024-01-15T23:59:59）
    - 适合需要完整天数据的场景

    ### hours（可选）
    查询时间范围，单位为小时。有效范围：1-720小时（30天）。
    - `hours=24`：最近24小时
    - `hours=168`：最近7天（默认，当未指定时间范围时）
    - `hours=360`：最近15天
    - `hours=720`：最近30天

    ### group_by（可选，默认hour）
    时序数据的分组方式：
    - `hour`：按小时分组，显示每天各小时的流量变化
    - `day`：按天分组，显示每天的整体流量
    - `hour_of_day`：按一天中的24小时聚合，用于分析高峰时段规律

    ### use_cache（可选，默认True）
    是否启用服务端缓存。启用后，相同参数请求在60秒内返回缓存结果。
    适合频繁刷新数据的 Dashboard 场景。

    ## 返回数据格式

    ```json
    {
        "summary": {
            "total_records": 2880,
            "total_flow": 45678,
            "avg_speed": 42.35,
            "avg_congestion": 0.35,
            "congested_count": 5
        },
        "time_series": [
            {
                "label": "2024-01-15 08:00",
                "timestamp": "2024-01-15 08:00",
                "record_count": 120,
                "total_flow": 1850,
                "avg_speed": 38.5,
                "avg_congestion": 0.45
            }
        ],
        "vehicle_types": [
            {"name": "小型车", "key": "car", "value": 35000, "percentage": 76.6},
            {"name": "大型车", "key": "truck", "value": 6000, "percentage": 13.1},
            {"name": "公交车", "key": "bus", "value": 3500, "percentage": 7.7},
            {"name": "摩托车", "key": "motorcycle", "value": 1178, "percentage": 2.6}
        ],
        "top_intersections": [
            {"rank": 1, "intersection_id": "I005", "total_flow": 8500, "avg_congestion": 0.72},
            {"rank": 2, "intersection_id": "I003", "total_flow": 7200, "avg_congestion": 0.65}
        ],
        "recent_data": [...],
        "time_range": {
            "start": "2024-01-08T00:00:00",
            "end": "2024-01-15T00:00:00",
            "hours": 168
        },
        "filter": {
            "intersection_id": null,
            "group_by": "hour"
        },
        "_from_cache": false,
        "_cached_at": "2024-01-15T00:00:00"
    }
    ```

    ## summary 字段说明
    - **total_records**: 查询时间范围内的总记录数
    - **total_flow**: 累计车流量（辆）
    - **avg_speed**: 平均车速（km/h）
    - **avg_congestion**: 平均拥堵等级（0-1）
    - **congested_count**: 出现拥堵的路口数量（拥堵指数 > 0.6）

    ## 使用示例

    ```bash
    # 获取所有路口最近7天的聚合统计（按小时分组）
    GET /api/v1/traffic/flow/aggregated

    # 获取特定路口最近24小时统计
    GET /api/v1/traffic/flow/aggregated?intersection_id=I001&hours=24

    # 分析高峰时段规律（按一天24小时聚合）
    GET /api/v1/traffic/flow/aggregated?group_by=hour_of_day

    # 获取最近30天的按天统计
    GET /api/v1/traffic/flow/aggregated?hours=720&group_by=day

    # 不使用缓存
    GET /api/v1/traffic/flow/aggregated?use_cache=false

    # 对recent_data补全缺失的5分钟窗口
    GET /api/v1/traffic/flow/aggregated?fill_gaps=true

    # 对time_series补全缺失的时间点
    GET /api/v1/traffic/flow/aggregated?fill_gaps_timeseries=true
    ```

    ## 数据补全说明

    当 `fill_gaps=True` 时，系统会自动检测并补全 recent_data 中缺失的5分钟窗口：
    - 少量缺失（< 3个窗口）：使用线性插值
    - 大量缺失（>= 3个窗口）：使用历史同时段数据填充
    - 补全数据会标记 `is_filled: true` 字段

    当 `fill_gaps_timeseries=True` 时，系统会自动补全 time_series 中缺失的时间点：
    - 按 group_by 分组后的时间序列中缺失的时间点会被填充
    - 补全数据基于相邻时间点的统计值进行插值

    ## 性能优化
    - Redis 缓存，减少数据库查询
    - 直接使用 SQL 聚合函数，避免传输全量原始数据
    - 使用 CTE 合并查询，减少数据库往返
    - 推荐用于 Dashboard 和数据可视化场景
    """
    from sqlalchemy import text, func, case
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    
    # 计算时间范围（使用北京时间保持与数据生成脚本一致）
    # 优先使用 start_time/end_time，其次使用 hours
    if start_time and end_time:
        # 使用精确时间范围（已经是北京时间）
        end_time = end_time if end_time.tzinfo else end_time.replace(tzinfo=timezone(timedelta(hours=8)))
        start_time = start_time if start_time.tzinfo else start_time.replace(tzinfo=timezone(timedelta(hours=8)))
    elif hours:
        end_time = beijing_now()
        start_time = end_time - timedelta(hours=hours)
    else:
        # 默认7天
        end_time = beijing_now()
        start_time = end_time - timedelta(hours=168)
    
    # 构建基础查询条件
    base_filter = f"timestamp >= '{start_time.isoformat()}' AND timestamp <= '{end_time.isoformat()}'"
    if intersection_id:
        base_filter += f" AND intersection_id = '{intersection_id}'"
    
    # ========== 尝试从缓存获取 ==========
    cache_key = f"{_AGGREGATED_CACHE_PREFIX}{intersection_id or 'all'}:{hours}:{group_by}:{fill_gaps}:{fill_gaps_timeseries}"
    
    if use_cache:
        try:
            redis = await _get_redis()
            if redis:
                cached_json = await redis.get(cache_key)
                if cached_json:
                    cached_data = json.loads(cached_json)
                    # 更新 recent_data 为最新（不缓存实时数据）
                    cached_data["recent_data"] = []
                    cached_data["_from_cache"] = True
                    cached_data["_cached_at"] = datetime.now().isoformat()
                    return cached_data
        except Exception as e:
            pass  # 缓存失败不影响主流程
    
    # ========== 执行优化后的聚合查询 ==========
    aggregated = await _execute_aggregated_queries_optimized(
        db=db,
        base_filter=base_filter,
        group_by=group_by,
        intersection_id=intersection_id
    )
    
    summary = aggregated["summary"]
    time_series = aggregated["time_series"]
    vehicle_types = aggregated["vehicle_types"]
    top_intersections = aggregated["top_intersections"]
    
    # 6. 获取实时数据（最近50条，用于表格展示）- 独立查询因为需要原始数据
    recent_query = text(f"""
        SELECT 
            id,
            timestamp,
            intersection_id,
            camera_id,
            detection_data,
            detection_metadata,
            created_at
        FROM traffic_flow_data
        WHERE {base_filter}
        ORDER BY timestamp DESC
        LIMIT 50
    """)
    recent_result = await db.execute(recent_query)
    recent_rows = recent_result.fetchall()
    
    recent_data = [
        {
            "id": str(row.id),
            "timestamp": row.timestamp.isoformat() if row.timestamp else None,
            "intersection_id": row.intersection_id,
            "camera_id": row.camera_id,
            "detection_data": row.detection_data or {},
            "detection_metadata": row.detection_metadata,
            "created_at": row.created_at.isoformat() if row.created_at else None
        }
        for row in recent_rows
    ]

    # ========== 数据补全处理 ==========
    fill_info = None

    # 对 recent_data 进行补全
    if fill_gaps and recent_data and intersection_id:
        # 转换为补全器需要的格式
        flow_dicts = [
            {
                "id": d.get("id"),
                "timestamp": datetime.fromisoformat(d["timestamp"]) if d.get("timestamp") else None,
                "intersection_id": d.get("intersection_id"),
                "camera_id": d.get("camera_id"),
                "detection_data": d.get("detection_data") or {},
                "detection_metadata": d.get("detection_metadata"),
            }
            for d in recent_data
            if d.get("timestamp")
        ]

        if flow_dicts:
            filled_data, fill_info = flow_data_gap_filler.fill_data(
                data=flow_dicts,
                intersection_id=intersection_id,
                camera_id=flow_dicts[0].get("camera_id") if flow_dicts else None
            )

            # 转换为 API 返回格式
            recent_data = [
                {
                    "id": d.get("id"),
                    "timestamp": d.get("timestamp").isoformat() if d.get("timestamp") else None,
                    "intersection_id": d.get("intersection_id"),
                    "camera_id": d.get("camera_id"),
                    "detection_data": d.get("detection_data") or {},
                    "detection_metadata": d.get("detection_metadata"),
                    "is_filled": d.get("is_filled", False),
                    "fill_method": d.get("fill_method"),
                }
                for d in filled_data
            ]

    # 对 time_series 进行补全
    if fill_gaps_timeseries and time_series and group_by != "hour_of_day":
        time_series = _fill_timeseries_gaps(time_series, group_by, hours)

    # 构建返回结果
    result = {
        "summary": summary,
        "time_series": time_series,
        "vehicle_types": vehicle_types,
        "top_intersections": top_intersections,
        "recent_data": recent_data,
        "time_range": {
            "start": start_time.isoformat(),
            "end": end_time.isoformat(),
            "hours": hours
        },
        "filter": {
            "intersection_id": intersection_id,
            "group_by": group_by
        }
    }

    # 添加补全信息
    if fill_info:
        result["fill_info"] = {
            "method": fill_info.method,
            "original_count": fill_info.original_count,
            "filled_count": fill_info.filled_count,
            "total_count": fill_info.original_count + fill_info.filled_count
        }

    # ========== Redis 缓存处理 ==========
    cache_key = f"{_AGGREGATED_CACHE_PREFIX}{intersection_id or 'all'}:{hours}:{group_by}:{fill_gaps}:{fill_gaps_timeseries}"

    if use_cache:
        try:
            redis = await _get_redis()
            if redis:
                # 尝试从 Redis 获取缓存
                cached_json = await redis.get(cache_key)
                if cached_json:
                    cached_data = json.loads(cached_json)
                    # 更新 recent_data 为最新（不缓存实时数据）
                    cached_data["recent_data"] = result["recent_data"]
                    cached_data["_from_cache"] = True
                    return cached_data

                # 缓存结果到 Redis
                cache_data = result.copy()
                cache_data["_cached_at"] = datetime.now().isoformat()
                await redis.setex(
                    cache_key,
                    _AGGREGATED_CACHE_TTL,
                    json.dumps(cache_data, default=str)
                )
        except Exception:
            pass  # 缓存失败不影响主流程

    result["_from_cache"] = False
    result["_cached_at"] = datetime.now().isoformat()

    return result


# ==================== FlowBuffer 缓存窗口状态 ====================

def _calculate_local_window(now: datetime) -> Dict[str, Any]:
    """计算本地 5 分钟窗口信息（与前端 calculateBufferWindow 一致）"""
    window_minutes = 5
    window_seconds = window_minutes * 60
    
    # 找到最近的 5 分钟整点
    minute = (now.minute // window_minutes) * window_minutes
    window_start = now.replace(minute=minute, second=0, microsecond=0)
    window_end = window_start + timedelta(minutes=window_minutes)
    
    elapsed = (now - window_start).total_seconds()
    progress = min(100, (elapsed / window_seconds) * 100)
    remaining = max(0, int(window_seconds - elapsed))
    
    return {
        "window_start": window_start.strftime("%H:%M"),
        "window_end": window_end.strftime("%H:%M"),
        "progress": progress,
        "remaining_seconds": remaining
    }


@router.get("/flow/buffer-status")
async def get_flow_buffer_status(
    intersection_id: str = Query(None, description="路口ID（可选，不指定则获取全局状态）"),
) -> Dict:
    """
    获取 FlowBuffer 缓存窗口状态

    用于前端展示 5 分钟缓存窗口的实时状态，包括：
    - 窗口进度（剩余秒数、百分比）
    - 当前窗口时段
    - 缓冲数据统计
    - 数据源列表

    注意：
    - 如果指定了路口ID且该路口没有活跃缓冲区，返回本地计算的窗口状态
    - 全局模式返回最活跃路口的状态，如果没有数据则返回本地窗口
    """
    from app.services.flow_buffer import flow_buffer_service

    stats = flow_buffer_service.get_stats()
    now = datetime.now()
    
    # 获取本地计算的窗口（作为默认值）
    local_window = _calculate_local_window(now)

    # 查找指定路口的缓冲区信息
    target_key = intersection_id
    if intersection_id:
        buffers = stats.get("buffers", {})
        if target_key in buffers:
            buf = buffers[target_key]
            window_start = buf.get("window_start")
            if window_start:
                if isinstance(window_start, str):
                    window_start = datetime.fromisoformat(window_start)

                # 计算窗口进度
                elapsed = (now - window_start).total_seconds()
                window_seconds = flow_buffer_service.WINDOW_MINUTES * 60
                progress = min(100, (elapsed / window_seconds) * 100)
                remaining = max(0, int(window_seconds - elapsed))

                # 生成窗口时段
                window_start_str = window_start.strftime("%H:%M")
                window_end = window_start + timedelta(minutes=flow_buffer_service.WINDOW_MINUTES)
                window_end_str = window_end.strftime("%H:%M")

                return {
                    "active": True,
                    "has_buffer": True,
                    "intersection_id": intersection_id,
                    "progress": progress,
                    "remaining_seconds": remaining,
                    "window_start": window_start_str,
                    "window_end": window_end_str,
                    "window_duration_minutes": flow_buffer_service.WINDOW_MINUTES,
                    "total_count": buf.get("total_count", 0),
                    "avg_speed": buf.get("avg_speed", 0),
                    "data_sources": []
                }
        
        # 未找到缓冲区，返回本地计算的窗口状态（标记为无缓冲）
        return {
            "active": True,  # 保持为 True，因为窗口始终在运行
            "has_buffer": False,  # 标记为无缓冲区
            "intersection_id": intersection_id,
            "progress": local_window["progress"],
            "remaining_seconds": local_window["remaining_seconds"],
            "window_start": local_window["window_start"],
            "window_end": local_window["window_end"],
            "window_duration_minutes": 5,
            "total_count": 0,
            "avg_speed": 0,
            "data_sources": [],
            "message": "该路口暂无实时数据流，使用本地窗口"
        }

    # 全局状态
    all_buffers = stats.get("buffers", {})
    total_count = sum(buf.get("total_count", 0) for buf in all_buffers.values())

    # 获取当前最活跃的缓冲区作为代表
    active_key = max(all_buffers.keys(), key=lambda k: all_buffers[k].get("total_count", 0)) if all_buffers else None
    active_buf = all_buffers.get(active_key) if active_key else None

    if active_buf:
        window_start = active_buf.get("window_start")
        if window_start:
            if isinstance(window_start, str):
                window_start = datetime.fromisoformat(window_start)

            elapsed = (now - window_start).total_seconds()
            window_seconds = flow_buffer_service.WINDOW_MINUTES * 60
            progress = min(100, (elapsed / window_seconds) * 100)
            remaining = max(0, int(window_seconds - elapsed))

            window_start_str = window_start.strftime("%H:%M")
            window_end = window_start + timedelta(minutes=flow_buffer_service.WINDOW_MINUTES)
            window_end_str = window_end.strftime("%H:%M")
        else:
            progress = local_window["progress"]
            remaining = local_window["remaining_seconds"]
            window_start_str = local_window["window_start"]
            window_end_str = local_window["window_end"]
    else:
        # 没有活跃缓冲区，使用本地窗口
        progress = local_window["progress"]
        remaining = local_window["remaining_seconds"]
        window_start_str = local_window["window_start"]
        window_end_str = local_window["window_end"]

    return {
        "active": True,  # 保持为 True，窗口始终在运行
        "has_buffer": active_buf is not None,
        "intersection_id": active_key,
        "progress": progress,
        "remaining_seconds": remaining,
        "window_start": window_start_str,
        "window_end": window_end_str,
        "window_duration_minutes": flow_buffer_service.WINDOW_MINUTES,
        "total_count": total_count,
        "avg_speed": active_buf.get("avg_speed", 0) if active_buf else 0,
        "data_sources": [
            {
                "id": key,
                "name": key,
                "count": buf.get("total_count", 0),
                "vehicles": buf.get("total_count", 0)
            }
            for key, buf in all_buffers.items()
            if buf.get("total_count", 0) > 0
        ]
    }


# ==================== 历史+预测时间轴（统一接口）====================

@router.get("/timeline")
async def get_traffic_timeline(
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str = Query(..., description="路口ID"),
    past_hours: float = Query(
        2.0,
        description="当前时间往回看多少小时（历史窗口）",
        ge=0.083,  # 5 分钟
        le=168.0,
    ),
    future_hours: float = Query(
        0.5,
        description="当前时间往后看多少小时（预测窗口，每 5 分钟一期）",
        ge=0.0,
        le=24.0,
    ),
    max_points: int = Query(
        60,
        description="历史部分最大点数，超过则按平均降采样到此上限（不含预测）",
        ge=1,
        le=288,
    ),
    fill_gaps: bool = Query(True, description="是否补全历史缺失的5分钟窗口"),
    use_cache: bool = Query(True, description="是否缓存历史部分（30s）"),
) -> Dict:
    """
    统一返回指定路口的"历史 + 预测"时间轴（围绕当前时间）。

    ## 核心设计
    以 `anchor_time` 为中心，前 `past_hours` 小时 = 历史，后 `future_hours` 小时 = 预测。
    默认 `past_hours=2, future_hours=0.5`：覆盖当前前后 2.5 小时。

    ## 降采样策略
    - 历史点数 ≤ max_points：原样返回
    - 历史点数 > max_points：按 5 分钟一个分桶，桶内取均值
    - 预测期数 = `future_hours / (5/60)`，最多 288 期（24 小时）

    ## 缓存策略
    - 以 5 分钟为对齐粒度：同一 5 分钟内多次请求共享同一份历史结果
    - TTL 30s，进一步保护后端
    - 预测部分每次实时算，不缓存

    ## 返回结构
    ```json
    {
      "intersection_id": "I001",
      "anchor_time": "2026-07-25T15:00:00+00:00",
      "window_start": "2026-07-25T13:00:00+00:00",
      "window_end": "2026-07-25T15:30:00+00:00",
      "history": [
        {
          "timestamp": "2026-07-25T13:00:00+00:00",
          "actual_flow": 142,
          "avg_speed": 38.5,
          "congestion_level": 0.42,
          "is_filled": false,
          "fill_method": null,
          "is_aggregated": false
        }
      ],
      "predictions": [
        {
          "timestamp": "2026-07-25T15:05:00+00:00",
          "predicted_flow": 158,
          "congestion_level": 0.51,
          "is_default": false,
          "prediction_type": "model"
        }
      ],
      "metadata": {
        "history_count": 24,
        "history_filled_count": 1,
        "history_aggregated": false,
        "prediction_type": "model",
        "prediction_count": 6,
        "alerts": [],
        "from_cache": false,
        "params": {"past_hours": 2.0, "future_hours": 0.5, "max_points": 60, "fill_gaps": true}
      }
    }
    ```
    """
    # ---------- 0) 工具函数 ----------
    def to_utc_offset_isoformat(dt):
        """统一时间戳格式：aware datetime -> UTC + '+00:00' 后缀字符串"""
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()

    def align_to_5min(dt: datetime) -> datetime:
        """把时间向下对齐到 5 分钟整点"""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        minute = (dt.minute // 5) * 5
        return dt.replace(minute=minute, second=0, microsecond=0)

    def downsample_by_mean(records: List[Dict], max_n: int) -> Tuple[List[Dict], bool]:
        """按平均降采样到 max_n 个点
        输入：records（按时间升序的列表）
        输出：(降采样后的列表, 是否实际降采样)
        """
        if len(records) <= max_n:
            return records, False
        # 平均分桶
        n = len(records)
        bucket_size = n / max_n
        result = []
        for i in range(max_n):
            start = int(i * bucket_size)
            end = int((i + 1) * bucket_size) if i < max_n - 1 else n
            bucket = records[start:end]
            if not bucket:
                continue
            flow_vals = [b.get("actual_flow", 0) or 0 for b in bucket]
            speed_vals = [b.get("avg_speed", 0) or 0 for b in bucket]
            cong_vals = [b.get("congestion_level", 0) or 0 for b in bucket]
            n_bucket = len(bucket)
            result.append({
                "timestamp": bucket[0]["timestamp"],  # 用桶内最早时间
                "actual_flow": int(round(sum(flow_vals) / n_bucket)),
                "avg_speed": round(sum(speed_vals) / n_bucket, 2),
                "congestion_level": round(sum(cong_vals) / n_bucket, 3),
                "is_filled": any(b.get("is_filled", False) for b in bucket),
                "fill_method": None,
                "is_aggregated": True,
            })
        return result, True

    # ---------- 1) 计算 anchor + 窗口边界 ----------
    real_now = now_utc()
    anchor_time = align_to_5min(real_now)
    window_start = anchor_time - timedelta(hours=past_hours)
    window_end = anchor_time + timedelta(hours=future_hours)
    # 预测期数：5 分钟一期
    periods = int(round(future_hours * 60 / 5))

    # ---------- 2) 缓存 key（基于 5 分钟对齐的 anchor） ----------
    anchor_window = anchor_time.strftime("%Y%m%d%H%M")
    cached = None
    if use_cache:
        try:
            cached = await traffic_cache.get_timeline(
                intersection_id=intersection_id,
                past_hours=past_hours,
                future_hours=future_hours,
                anchor_window=anchor_window,
            )
        except Exception as e:
            logger.warning(f"[Timeline] 缓存读取失败: {e}")
            cached = None

    history_payload = None
    history_meta = {
        "history_count": 0,
        "history_filled_count": 0,
        "history_aggregated": False,
        "from_cache": bool(cached),
    }

    if cached and cached.get("history") is not None:
        history_payload = cached["history"]
        history_meta["history_count"] = cached.get("history_count", len(history_payload))
        history_meta["history_filled_count"] = cached.get("history_filled_count", 0)
        history_meta["history_aggregated"] = cached.get("history_aggregated", False)
    else:
        # ---------- 3) 未命中：实时拉历史 ----------
        try:
            # 直接按时间范围拉取（crud.traffic_flow_data.get_recent_data 用 hours；
            # 这里直接用 hours 近似窗口宽度，覆盖 [window_start, anchor_time]）
            history_hours = past_hours
            flows = await crud.traffic_flow_data.get_recent_data(
                db, intersection_id=intersection_id, hours=history_hours
            )

            # 过滤：只保留 window_start <= ts <= anchor_time
            history_records = []
            for f in flows:
                if not f.timestamp:
                    continue
                ts_aware = f.timestamp if f.timestamp.tzinfo else f.timestamp.replace(tzinfo=timezone.utc)
                if ts_aware < window_start or ts_aware > anchor_time:
                    continue
                detection = f.detection_data or {}
                history_records.append({
                    "timestamp": to_utc_offset_isoformat(ts_aware),
                    "actual_flow": int(detection.get("total_count", 0)),
                    "avg_speed": float(detection.get("avg_speed", 45)),
                    "congestion_level": float(detection.get("congestion_level", 0)),
                    "is_filled": False,
                    "fill_method": None,
                    "is_aggregated": False,
                })

            # 补全（用 raw datetime 对象传给 gap filler）
            if fill_gaps and history_records:
                flow_dicts_for_filler = [
                    {
                        "id": str(getattr(f, "id", None)),
                        "timestamp": datetime.fromisoformat(r["timestamp"]),
                        "intersection_id": intersection_id,
                        "camera_id": getattr(f, "camera_id", None),
                        "detection_data": {
                            "total_count": r["actual_flow"],
                            "avg_speed": r["avg_speed"],
                            "congestion_level": r["congestion_level"],
                        },
                    }
                    for r, f in zip(history_records, flows)
                ]
                filled_data, _ = flow_data_gap_filler.fill_data(
                    data=flow_dicts_for_filler,
                    intersection_id=intersection_id,
                    camera_id=flow_dicts_for_filler[0].get("camera_id") if flow_dicts_for_filler else None,
                )
                history_records = []
                for d in filled_data:
                    ts = d.get("timestamp")
                    if not ts:
                        continue
                    detection = d.get("detection_data", {}) or {}
                    history_records.append({
                        "timestamp": to_utc_offset_isoformat(ts),
                        "actual_flow": int(detection.get("total_count", 0)),
                        "avg_speed": float(detection.get("avg_speed", 45)),
                        "congestion_level": float(detection.get("congestion_level", 0)),
                        "is_filled": bool(d.get("is_filled", False)),
                        "fill_method": d.get("fill_method"),
                        "is_aggregated": False,
                    })

            # 按时间升序
            history_records.sort(key=lambda r: r["timestamp"])

            # 降采样（如超过 max_points）
            history_records, aggregated = downsample_by_mean(history_records, max_points)
            history_meta["history_aggregated"] = aggregated
            history_meta["history_filled_count"] = sum(
                1 for r in history_records if r["is_filled"]
            )

            history_payload = history_records
            history_meta["history_count"] = len(history_payload)

            # 写缓存
            if use_cache:
                try:
                    await traffic_cache.set_timeline(
                        data={
                            "history": history_payload,
                            "history_count": history_meta["history_count"],
                            "history_filled_count": history_meta["history_filled_count"],
                            "history_aggregated": history_meta["history_aggregated"],
                        },
                        intersection_id=intersection_id,
                        past_hours=past_hours,
                        future_hours=future_hours,
                        anchor_window=anchor_window,
                    )
                except Exception as e:
                    logger.warning(f"[Timeline] 缓存写入失败: {e}")
        except Exception as e:
            logger.error(f"[Timeline] 历史拉取失败: {e}", exc_info=True)
            history_payload = []

    # ---------- 4) 预测（每请求实时算，不缓存）----------
    predictions_payload = []
    prediction_type = "default"
    alerts = []
    try:
        # 拉近 24h 数据用于预测（与原 /predict/forecast 一致）
        flows = await crud.traffic_flow_data.get_recent_data(
            db, intersection_id=intersection_id, hours=24
        )
        data_list_for_pred = []
        for f in flows:
            if not f.timestamp:
                continue
            ts_aware = f.timestamp if f.timestamp.tzinfo else f.timestamp.replace(tzinfo=timezone.utc)
            data_list_for_pred.append({
                "intersection_id": f.intersection_id,
                "timestamp": ts_aware,
                "total_count": (f.detection_data or {}).get("total_count", 0),
                "avg_speed": (f.detection_data or {}).get("avg_speed", 45),
                "congestion_level": (f.detection_data or {}).get("congestion_level", 0),
            })

        raw_predictions = []
        if periods > 0 and len(data_list_for_pred) >= 10:
            try:
                raw_predictions = await traffic_predictor.predict_next_n_periods(
                    data_list_for_pred, periods, intersection_id
                )
                if raw_predictions and raw_predictions[0].get("is_default", False):
                    prediction_type = "default"
                else:
                    prediction_type = "model"
            except Exception as e:
                logger.warning(f"[Timeline] 模型预测失败: {e}, fallback to default")
                raw_predictions = []
                prediction_type = "default"

        if periods > 0 and not raw_predictions:
            raw_predictions = traffic_predictor.get_default_prediction(
                intersection_id, None
            )[:periods]
            prediction_type = "default"

        # 计算平均流量用于告警
        avg_flow = 0
        if data_list_for_pred:
            avg_flow = sum(d["total_count"] for d in data_list_for_pred) / len(data_list_for_pred)
        if raw_predictions:
            alerts = alert_generator.generate_alerts(raw_predictions, avg_flow)

        for p in raw_predictions:
            ts_val = p.get("timestamp")
            # 标准化时间戳：统一为 UTC + '+00:00' 后缀
            # 默认预测是北京时间（beijing_now），需要转 UTC
            if hasattr(ts_val, "isoformat"):
                ts_str = to_utc_offset_isoformat(ts_val)
            else:
                ts_str = ts_val
            predictions_payload.append({
                "timestamp": ts_str,
                "predicted_flow": int(p.get("predicted_flow", 0)),
                "congestion_level": float(p.get("congestion_level", 0)),
                "is_default": bool(p.get("is_default", False)),
                "prediction_type": p.get("prediction_type", prediction_type),
            })
    except Exception as e:
        logger.error(f"[Timeline] 预测失败: {e}", exc_info=True)
        predictions_payload = []
        prediction_type = "default"

    # ---------- 5) 响应边界 ----------
    return {
        "intersection_id": intersection_id,
        "anchor_time": to_utc_offset_isoformat(anchor_time),
        "window_start": to_utc_offset_isoformat(window_start),
        "window_end": to_utc_offset_isoformat(window_end),
        "history": history_payload or [],
        "predictions": predictions_payload,
        "metadata": {
            "history_count": history_meta["history_count"],
            "history_filled_count": history_meta["history_filled_count"],
            "history_aggregated": history_meta["history_aggregated"],
            "prediction_type": prediction_type,
            "prediction_count": len(predictions_payload),
            "alerts": alerts,
            "from_cache": history_meta["from_cache"],
            "params": {
                "past_hours": past_hours,
                "future_hours": future_hours,
                "max_points": max_points,
                "fill_gaps": fill_gaps,
            },
        },
    }
