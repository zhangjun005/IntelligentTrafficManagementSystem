"""
模拟器API端点
"""
import logging
from typing import Any, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud, models, schemas
from app.core import deps
from app.schemas.simulator import (
    SimulatorConfig, SimulatorConfigCreate, SimulatorConfigUpdate,
    SimulatorStatus, SimulatorControlCommand, SimulatorControlResponse,
    BulkSimulatorConfigCreate, SimulatorDataPreview, SimulatorDataPreviewResponse
)
from app.services.simulator import simulator_service

logger = logging.getLogger(__name__)
router = APIRouter()


# ==================== 模拟器配置管理 ====================

@router.get("/configs", response_model=List[SimulatorConfig])
async def read_simulator_configs(
    db: AsyncSession = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    is_active: bool = Query(None, description="筛选激活状态"),
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    获取模拟器配置列表

    使用 SQL 层过滤，避免内存过滤导致分页数量不一致。
    """
    if is_active is None:
        configs = await crud.traffic_simulator_config.get_multi(
            db, skip=skip, limit=limit
        )
    else:
        configs = await crud.traffic_simulator_config.get_by_active_status(
            db, is_active=is_active, skip=skip, limit=limit
        )

    # 确保 camera_id 和 name 不为空
    for config in configs:
        if not config.camera_id:
            config.camera_id = f"cam-{config.intersection_id}"
        if not config.name:
            config.name = config.intersection_id

    return configs


@router.post("/configs", response_model=SimulatorConfig)
async def create_simulator_config(
    *,
    db: AsyncSession = Depends(deps.get_db),
    config_in: SimulatorConfigCreate,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    创建模拟器配置

    副作用：会自动在 IntersectionDataSource 表中创建 type='simulation' 的记录（如果不存在），
    确保模拟器筛选逻辑能够找到该路口。
    """
    # 检查路口是否已存在配置
    existing = await crud.traffic_simulator_config.get_by_intersection(
        db, intersection_id=config_in.intersection_id
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"路口 {config_in.intersection_id} 的模拟器配置已存在"
        )

    # 检查路口是否存在
    intersection = await crud.intersection.get(db, id=config_in.intersection_id)
    if not intersection:
        raise HTTPException(
            status_code=400,
            detail=f"路口 {config_in.intersection_id} 不存在"
        )

    # 自动创建/更新 IntersectionDataSource 记录
    await _ensure_simulation_data_source(db, config_in.intersection_id)

    # 如果没有提供 camera_id，自动生成
    config_data = config_in.model_dump()
    if not config_data.get('camera_id'):
        config_data['camera_id'] = f"cam-{config_in.intersection_id}"
    config_data['name'] = config_data.get('name') or config_in.intersection_id
    from app.schemas.simulator import SimulatorConfigCreate
    config_in = SimulatorConfigCreate(**config_data)

    config = await crud.traffic_simulator_config.create(db, obj_in=config_in)
    return config


async def _ensure_simulation_data_source(db: AsyncSession, intersection_id: str):
    """
    确保路口在 IntersectionDataSource 表中有 simulation 类型记录

    - 如果不存在：创建 type='simulation', is_active=True 的新记录
    - 如果已存在但 type='real'：记录警告（不应发生，由调用方处理）
    - 如果已存在 type='simulation'：跳过
    """
    from app.schemas.intersection_data_source import IntersectionDataSourceCreate

    source = await crud.intersection_data_source.get_by_intersection(
        db, intersection_id=intersection_id
    )

    if source:
        if source.data_source_type != "simulation":
            logger.warning(
                f"[Simulator] 路口 {intersection_id} 的 IntersectionDataSource "
                f"类型为 '{source.data_source_type}'，与模拟器配置冲突！"
                f"请检查是否为真实设备路口。"
            )
        return

    # 创建新记录
    source_in = IntersectionDataSourceCreate(
        intersection_id=intersection_id,
        data_source_type="simulation",
        is_active=True,
    )
    await crud.intersection_data_source.create(db, obj_in=source_in)
    logger.info(f"[Simulator] 已为路口 {intersection_id} 创建 simulation 类型数据源记录")


@router.post("/configs/bulk", response_model=List[SimulatorConfig])
async def bulk_create_simulator_configs(
    *,
    db: AsyncSession = Depends(deps.get_db),
    bulk_in: BulkSimulatorConfigCreate,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    批量创建模拟器配置

    副作用：会自动为每个路口在 IntersectionDataSource 表中创建 type='simulation' 的记录
    """
    created_configs = []
    errors = []

    for config_in in bulk_in.configs:
        # 检查路口是否已存在配置
        existing = await crud.traffic_simulator_config.get_by_intersection(
            db, intersection_id=config_in.intersection_id
        )
        if existing:
            errors.append(f"路口 {config_in.intersection_id} 的配置已存在，跳过")
            continue

        # 确保 IntersectionDataSource 记录存在
        await _ensure_simulation_data_source(db, config_in.intersection_id)

        # 如果没有提供 camera_id，自动生成
        config_data = config_in.model_dump()
        if not config_data.get('camera_id'):
            config_data['camera_id'] = f"cam-{config_in.intersection_id}"
        config_data['name'] = config_data.get('name') or config_in.intersection_id
        from app.schemas.simulator import SimulatorConfigCreate
        config_in = SimulatorConfigCreate(**config_data)

        config = await crud.traffic_simulator_config.create(db, obj_in=config_in)
        created_configs.append(config)

    await db.commit()
    if errors:
        return created_configs
    return created_configs


@router.get("/configs/{config_id}", response_model=SimulatorConfig)
async def read_simulator_config(
    *,
    db: AsyncSession = Depends(deps.get_db),
    config_id: str,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    获取单个模拟器配置详情
    """
    config = await crud.traffic_simulator_config.get(db, id=config_id)
    if not config:
        raise HTTPException(status_code=404, detail="模拟器配置不存在")
    return config


@router.put("/configs/{config_id}", response_model=SimulatorConfig)
async def update_simulator_config(
    *,
    db: AsyncSession = Depends(deps.get_db),
    config_id: str,
    config_in: SimulatorConfigUpdate,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    更新模拟器配置
    """
    config = await crud.traffic_simulator_config.get(db, id=config_id)
    if not config:
        raise HTTPException(status_code=404, detail="模拟器配置不存在")

    config = await crud.traffic_simulator_config.update(
        db, db_obj=config, obj_in=config_in
    )
    return config


@router.delete("/configs/{config_id}")
async def delete_simulator_config(
    *,
    db: AsyncSession = Depends(deps.get_db),
    config_id: str,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    删除模拟器配置
    """
    config = await crud.traffic_simulator_config.get(db, id=config_id)
    if not config:
        raise HTTPException(status_code=404, detail="模拟器配置不存在")

    await crud.traffic_simulator_config.remove(db, id=config_id)
    return {"message": "配置已删除"}


@router.post("/configs/{config_id}/activate")
async def activate_simulator_config(
    *,
    db: AsyncSession = Depends(deps.get_db),
    config_id: str,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    激活模拟器配置
    """
    config = await crud.traffic_simulator_config.get(db, id=config_id)
    if not config:
        raise HTTPException(status_code=404, detail="模拟器配置不存在")

    config = await crud.traffic_simulator_config.update_active_status(
        db, config_id=config_id, is_active=True
    )
    return {"message": "配置已激活", "config": config}


@router.post("/configs/{config_id}/deactivate")
async def deactivate_simulator_config(
    *,
    db: AsyncSession = Depends(deps.get_db),
    config_id: str,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    停用模拟器配置
    """
    config = await crud.traffic_simulator_config.get(db, id=config_id)
    if not config:
        raise HTTPException(status_code=404, detail="模拟器配置不存在")

    config = await crud.traffic_simulator_config.update_active_status(
        db, config_id=config_id, is_active=False
    )
    return {"message": "配置已停用", "config": config}


# ==================== 模拟器状态与控制 ====================

@router.get("/status", response_model=SimulatorStatus)
async def get_simulator_status(
    db: AsyncSession = Depends(deps.get_db),
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    获取模拟器全局状态
    """
    status = await crud.simulator_status.get_global_status(db)
    return status


@router.post("/control", response_model=SimulatorControlResponse)
async def control_simulator(
    *,
    db: AsyncSession = Depends(deps.get_db),
    command: SimulatorControlCommand,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    控制模拟器（启动/停止/重启）
    """
    action = command.action
    interval = command.interval_seconds or 300
    
    logger.info(f"[API] 收到控制命令: action={action}, interval={interval}")
    logger.info(f"[API] 当前模拟器状态: _is_running={simulator_service._is_running}, scheduler={simulator_service.scheduler}, scheduler.running={simulator_service.scheduler.running if simulator_service.scheduler else 'N/A'}")

    if action == "start":
        if simulator_service.is_running:
            logger.info("[API] 模拟器已在运行")
            return SimulatorControlResponse(
                success=False,
                message="模拟器已经在运行中",
                current_status=await crud.simulator_status.get_global_status(db)
            )

        try:
            await simulator_service.start(db, interval_seconds=interval)
            message = f"模拟器已启动，执行间隔 {interval} 秒"
            logger.info(f"[API] 启动成功: {message}")
        except Exception as e:
            logger.error(f"[API] 启动失败: {e}")
            import traceback
            logger.error(f"[API] 详细错误: {traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"启动失败: {str(e)}")

    elif action == "stop":
        if not simulator_service.is_running:
            return SimulatorControlResponse(
                success=False,
                message="模拟器未运行",
                current_status=await crud.simulator_status.get_global_status(db)
            )

        try:
            await simulator_service.stop(db)
            message = "模拟器已停止"
            logger.info(f"[API] 停止成功: {message}")
        except Exception as e:
            logger.error(f"[API] 停止失败: {e}")
            import traceback
            logger.error(f"[API] 详细错误: {traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"停止失败: {str(e)}")

    elif action == "restart":
        try:
            await simulator_service.restart(db, interval_seconds=interval)
            message = f"模拟器已重启，新的执行间隔 {interval} 秒"
        except Exception as e:
            logger.error(f"[API] 重启失败: {e}")
            import traceback
            logger.error(f"[API] 详细错误: {traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"重启失败: {str(e)}")

    else:
        raise HTTPException(status_code=400, detail=f"未知动作: {action}")

    current_status = await crud.simulator_status.get_global_status(db)
    return SimulatorControlResponse(
        success=True,
        message=message,
        current_status=current_status
    )


@router.post("/trigger")
async def trigger_immediate_run(
    db: AsyncSession = Depends(deps.get_db),
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    立即触发一次模拟执行（手动触发）
    """
    if not simulator_service.is_running:
        raise HTTPException(status_code=400, detail="模拟器未运行，请先启动")

    await simulator_service.trigger_immediate_run(db)
    return {"message": "已触发立即执行"}


@router.post("/reset")
async def reset_simulator_stats(
    db: AsyncSession = Depends(deps.get_db),
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    重置模拟器统计数据
    """
    status = await crud.simulator_status.reset_statistics(db)
    await db.commit()
    return {"message": "统计数据已重置", "status": status}


@router.post("/generate-historical")
async def generate_historical_data(
    hours: int = Query(24, ge=1, le=168, description="回溯小时数（1-168小时）"),
    interval_minutes: int = Query(5, ge=1, le=60, description="生成间隔（分钟）"),
    intersection_id: str = Query(None, description="指定路口ID，不指定则对所有激活配置生成"),
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    """
    生成过去N小时的模拟数据（用于训练预测模型）
    
    - 根据当前时间间隔，一次性生成过去N小时的数据
    - 数据会标记为历史数据，不影响实时统计
    - 建议先生成24小时数据后再训练预测模型
    """
    configs = await crud.traffic_simulator_config.get_multi(db, skip=0, limit=100)
    active_configs = [c for c in configs if c.is_active]
    
    if not active_configs:
        raise HTTPException(status_code=400, detail="没有激活的模拟器配置")
    
    # 过滤指定路口
    if intersection_id:
        active_configs = [c for c in active_configs if c.intersection_id == intersection_id]
        if not active_configs:
            raise HTTPException(status_code=404, detail=f"找不到路口 {intersection_id} 的激活配置")
    
    results = []
    total_records = 0
    
    for config in active_configs:
        try:
            result = await simulator_service.generate_historical_data(
                db, config, hours=hours, interval_minutes=interval_minutes
            )
            results.append({
                "intersection_id": config.intersection_id,
                "success": True,
                **result
            })
            total_records += result["total_records"]
        except Exception as e:
            results.append({
                "intersection_id": config.intersection_id,
                "success": False,
                "error": str(e)
            })
    
    await db.commit()
    
    return {
        "message": f"已生成过去{hours}小时的模拟数据",
        "total_records": total_records,
        "configs_processed": len(active_configs),
        "results": results
    }


# ==================== 模拟数据预览 ====================

@router.get("/preview/{config_id}", response_model=SimulatorDataPreviewResponse)
async def preview_simulator_data(
    *,
    db: AsyncSession = Depends(deps.get_db),
    config_id: str,
    # current_user: models.User = Depends(deps.get_current_active_user),  # 演示环境不做认证
) -> Any:
    """
    预览模拟器将生成的数据（不保存到数据库）
    """
    config = await crud.traffic_simulator_config.get(db, id=config_id)
    if not config:
        raise HTTPException(status_code=404, detail="模拟器配置不存在")

    # 手动生成一条数据用于预览
    flow_data = await simulator_service.generate_traffic_data(db, config)
    await db.rollback()  # 不保存，只是预览

    preview = SimulatorDataPreview(
        intersection_id=config.intersection_id,
        camera_id=config.camera_id,
        timestamp=flow_data.timestamp,
        detection_data=flow_data.detection_data,
        data_source="simulation"
    )

    return SimulatorDataPreviewResponse(
        config_id=str(config.id),
        intersection_id=config.intersection_id,
        preview_data=preview
    )
