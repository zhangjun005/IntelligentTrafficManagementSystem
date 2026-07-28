"""
路口数据来源管理API端点
"""
from typing import Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app import crud, models
from app.core import deps
from app.schemas.intersection_data_source import (
    IntersectionDataSource,
    IntersectionDataSourceCreate,
    IntersectionDataSourceUpdate,
    IntersectionDataSourceWithIntersection
)

router = APIRouter()


@router.get("/", response_model=List[IntersectionDataSource])
async def read_data_sources(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    source_type: str = Query(
        None,
        description="数据来源类型筛选 (real | simulation)"
    ),
    is_active: bool = Query(None, description="是否启用筛选"),
) -> Any:
    """
    获取路口数据来源配置列表

    查询系统中配置的所有路口数据来源，支持按类型和启用状态进行筛选。

    ## 筛选参数
    - **source_type**: 数据来源类型
      - `real`: 真实路口（连接实际硬件设备）
      - `simulation`: 仿真路口（使用模拟数据）
    - **is_active**: 是否启用
      - `true`: 仅返回已启用的配置
      - `false`: 仅返回未启用的配置
      - 不指定: 返回所有配置

    ## 返回数据
    返回 `IntersectionDataSource` 对象列表，每个配置包含：
    - 路口ID
    - 数据来源类型
    - 关联设备ID
    - 启用状态
    - 创建/更新时间

    ## 使用示例
    ```bash
    # 获取所有数据源配置
    GET /api/v1/intersection-data-sources/

    # 仅获取真实路口配置
    GET /api/v1/intersection-data-sources/?source_type=real

    # 仅获取仿真路口中已启用的配置
    GET /api/v1/intersection-data-sources/?source_type=simulation&is_active=true

    # 分页获取
    GET /api/v1/intersection-data-sources/?skip=0&limit=50
    ```

    ## 限制说明
    - 默认返回最多100条记录
    - 建议配合分页参数获取完整数据
    """
    query = select(models.IntersectionDataSource).offset(skip).limit(limit)

    if source_type:
        query = query.where(models.IntersectionDataSource.data_source_type == source_type)

    if is_active is not None:
        query = query.where(models.IntersectionDataSource.is_active == is_active)

    result = await db.execute(query)
    return result.scalars().all()


@router.get("/summary")
async def get_data_source_summary(
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    """
    获取数据来源统计摘要

    返回系统中所有数据来源配置的汇总统计信息，便于了解整体部署情况。

    ## 返回数据
    ```json
    {
        "total": 10,
        "real_count": 3,
        "simulation_count": 7,
        "real_devices": ["DEV001", "DEV002", "DEV003"],
        "simulation_count_with_active": 5,
        "real_count_with_active": 2
    }
    ```

    ## 字段说明
    - **total**: 数据源配置总数
    - **real_count**: 真实路口数量
    - **simulation_count**: 仿真路口数量
    - **real_devices**: 已配置的设备ID列表
    - **real_count_with_active**: 已启用真实路口数
    - **simulation_count_with_active**: 已启用仿真路口数

    ## 使用场景
    - 系统概览页面
    - 运维监控仪表盘
    - 设备状态检查
    """
    result = await db.execute(
        select(models.IntersectionDataSource.data_source_type).distinct()
    )
    types = result.scalars().all()

    summary = {
        "total": 0,
        "real_count": 0,
        "simulation_count": 0,
        "real_devices": [],
        "simulation_count_with_active": 0,
        "real_count_with_active": 0
    }

    for source_type in types:
        if source_type == "real":
            sources = await crud.intersection_data_source.get_by_type(
                db, source_type="real"
            )
            summary["real_count"] = len(sources)
            summary["real_devices"] = [
                s.device_id for s in sources if s.device_id
            ]
            summary["real_count_with_active"] = len([s for s in sources if s.is_active])
        else:
            sources = await crud.intersection_data_source.get_by_type(
                db, source_type="simulation"
            )
            summary["simulation_count"] = len(sources)
            summary["simulation_count_with_active"] = len([s for s in sources if s.is_active])

    summary["total"] = summary["real_count"] + summary["simulation_count"]

    return summary


@router.get("/{intersection_id}", response_model=IntersectionDataSourceWithIntersection)
async def read_data_source(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
) -> Any:
    """
    根据路口ID获取数据来源配置

    获取指定路口的数据来源配置信息，同时返回关联的路口详细信息。

    ## 参数说明
    - **intersection_id**: 路口ID（必选）

    ## 返回数据
    ```json
    {
        "intersection_id": "I001",
        "data_source_type": "real",
        "device_id": "DEV001",
        "is_active": true,
        "config_data": {...},
        "intersection_name": "人民路十字路口",
        "intersection_type": "standard",
        "intersection_status": "active"
    }
    ```

    ## 错误处理
    - 404: 数据来源配置不存在

    ## 使用示例
    ```bash
    GET /api/v1/intersection-data-sources/I001
    ```
    """
    source = await crud.intersection_data_source.get_by_intersection(
        db, intersection_id=intersection_id
    )
    if not source:
        raise HTTPException(status_code=404, detail="路口数据来源配置不存在")

    # 获取关联的路口信息
    intersection = await crud.intersection.get(db, id=intersection_id)

    response = {
        **source.__dict__,
        "intersection_name": intersection.name if intersection else None,
        "intersection_type": intersection.type if intersection else None,
        "intersection_status": intersection.status if intersection else None
    }

    return IntersectionDataSourceWithIntersection(**response)


@router.post("/", response_model=IntersectionDataSource)
async def create_data_source(
    *,
    db: AsyncSession = Depends(deps.get_db),
    source_in: IntersectionDataSourceCreate,
) -> Any:
    """
    创建路口数据来源配置

    为指定路口创建数据来源配置，建立路口与数据采集设备/模拟器的关联。

    ## 认证要求
    此接口需要有效的用户认证 Token。

    ## 请求体格式
    ```json
    {
        "intersection_id": "I001",
        "data_source_type": "simulation",
        "is_active": true,
        "config_data": {
            "generation_interval": 300,
            "peak_hours": [7, 8, 17, 18]
        }
    }
    ```

    ## 字段说明
    - **intersection_id**: 路口ID（必选），必须已存在
    - **data_source_type**: 数据来源类型
      - `real`: 真实路口，连接实际硬件设备
      - `simulation`: 仿真路口，使用模拟数据
    - **is_active**: 是否启用，默认为 true
    - **config_data**: 可选，配置参数（JSON格式）

    ## 业务规则
    1. 路口必须已存在，否则返回 400 错误
    2. 每个路口只能有一个数据来源配置
    3. 如需修改已有配置，请使用更新接口

    ## 错误码
    - 400: 路口不存在，或已存在配置
    - 401: 未认证或认证失败
    - 422: 请求体格式错误

    ## 使用示例
    ```bash
    # 创建仿真路口配置
    curl -X POST /api/v1/intersection-data-sources/ \
      -H "Content-Type: application/json" \
      -d '{"intersection_id": "I001", "data_source_type": "simulation", "is_active": true}'
    ```
    """
    # 检查路口是否存在
    intersection = await crud.intersection.get(db, id=source_in.intersection_id)
    if not intersection:
        raise HTTPException(status_code=400, detail="路口不存在")

    # 检查是否已存在配置
    existing = await crud.intersection_data_source.get_by_intersection(
        db, intersection_id=source_in.intersection_id
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail="该路口已存在数据来源配置，请使用更新接口"
        )

    source = await crud.intersection_data_source.create(db, obj_in=source_in)
    return source


@router.put("/{intersection_id}", response_model=IntersectionDataSource)
async def update_data_source(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
    source_in: IntersectionDataSourceUpdate,
) -> Any:
    """
    更新路口的数据来源配置

    修改指定路口的数据来源配置参数。

    ## 参数说明
    - **intersection_id**: 路口ID（必选）
    - **source_in**: 更新数据（部分字段更新）

    ## 可更新字段
    - **data_source_type**: 数据来源类型
    - **is_active**: 是否启用
    - **device_id**: 设备ID（真实路口）
    - **config_data**: 配置参数

    ## 错误码
    - 404: 数据来源配置不存在
    - 422: 请求体格式错误

    ## 使用示例
    ```bash
    # 禁用仿真路口
    curl -X PUT /api/v1/intersection-data-sources/I001 \
      -H "Content-Type: application/json" \
      -d '{"is_active": false}'
    ```
    """
    source = await crud.intersection_data_source.get_by_intersection(
        db, intersection_id=intersection_id
    )
    if not source:
        raise HTTPException(status_code=404, detail="路口数据来源配置不存在")

    source = await crud.intersection_data_source.update(
        db, db_obj=source, obj_in=source_in
    )
    return source


@router.put("/{intersection_id}/type")
async def update_data_source_type(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
    source_type: str = Query(
        ...,
        description="数据来源类型 (real | simulation)"
    ),
) -> Any:
    """
    快速更新路口的数据来源类型

    快速切换路口的数据来源类型，无需传递完整的配置对象。

    ## 参数说明
    - **intersection_id**: 路口ID（必选）
    - **source_type**: 数据来源类型
      - `real`: 真实路口
      - `simulation`: 仿真路口

    ## 返回数据
    ```json
    {
        "success": true,
        "intersection_id": "I001",
        "data_source_type": "real"
    }
    ```

    ## 错误码
    - 400: source_type 无效（必须是 'real' 或 'simulation'）
    - 404: 数据来源配置不存在

    ## 使用场景
    - 切换测试环境与生产环境
    - 临时使用模拟数据替代真实数据
    - 快速启用/禁用真实设备

    ## 使用示例
    ```bash
    # 切换为真实路口
    PUT /api/v1/intersection-data-sources/I001/type?source_type=real

    # 切换为仿真路口
    PUT /api/v1/intersection-data-sources/I001/type?source_type=simulation
    ```
    """
    if source_type not in ["real", "simulation"]:
        raise HTTPException(
            status_code=400,
            detail="source_type 必须是 'real' 或 'simulation'"
        )

    source = await crud.intersection_data_source.update_type(
        db, intersection_id=intersection_id, source_type=source_type
    )
    if not source:
        raise HTTPException(status_code=404, detail="路口数据来源配置不存在")

    return {"success": True, "intersection_id": intersection_id, "data_source_type": source_type}


@router.put("/{intersection_id}/bind-device")
async def bind_device_to_intersection(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
    device_id: str = Query(..., description="设备ID"),
) -> Any:
    """
    绑定设备到路口（用于真实路口关联开发板/摄像头）
    """
    source = await crud.intersection_data_source.get_by_intersection(
        db, intersection_id=intersection_id
    )
    if not source:
        raise HTTPException(status_code=404, detail="路口数据来源配置不存在")

    # 确保是真实路口类型
    if source.data_source_type != "real":
        raise HTTPException(
            status_code=400,
            detail="只有真实路口才能绑定设备"
        )

    source = await crud.intersection_data_source.bind_device(
        db, intersection_id=intersection_id, device_id=device_id
    )

    return {
        "success": True,
        "intersection_id": intersection_id,
        "device_id": device_id
    }


@router.delete("/{intersection_id}")
async def delete_data_source(
    *,
    db: AsyncSession = Depends(deps.get_db),
    intersection_id: str,
) -> Any:
    """
    删除路口的数据来源配置
    """
    source = await crud.intersection_data_source.get_by_intersection(
        db, intersection_id=intersection_id
    )
    if not source:
        raise HTTPException(status_code=404, detail="路口数据来源配置不存在")

    await crud.intersection_data_source.remove(db, intersection_id=intersection_id)

    return {"success": True, "message": "数据来源配置已删除"}


@router.get("/type/list")
async def list_by_type(
    *,
    db: AsyncSession = Depends(deps.get_db),
    source_type: str = Query(
        ...,
        description="数据来源类型 (real | simulation)"
    ),
) -> Any:
    """
    获取指定类型的所有路口ID列表
    """
    if source_type == "real":
        intersection_ids = await crud.intersection_data_source.get_real_intersections(db)
    elif source_type == "simulation":
        intersection_ids = await crud.intersection_data_source.get_simulation_intersections(db)
    else:
        raise HTTPException(
            status_code=400,
            detail="source_type 必须是 'real' 或 'simulation'"
        )

    # 获取路口详细信息
    intersections = []
    for intersection_id in intersection_ids:
        intersection = await crud.intersection.get(db, id=intersection_id)
        source = await crud.intersection_data_source.get_by_intersection(
            db, intersection_id=intersection_id
        )
        if intersection:
            intersections.append({
                "intersection_id": intersection_id,
                "name": intersection.name,
                "type": intersection.type,
                "status": intersection.status,
                "device_id": source.device_id if source else None,
                "is_active": source.is_active if source else False
            })

    return {
        "source_type": source_type,
        "count": len(intersections),
        "intersections": intersections
    }
