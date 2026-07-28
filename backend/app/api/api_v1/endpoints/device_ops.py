"""
设备运维 API 端点

提供设备运维相关功能：
- 健康状态查询
- 运维操作管理
- 设备日志查看
- 批量操作
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core import deps
from app.schemas.device_ops import (
    HealthStatus, DeviceOpsStatus, ProcessInfo,
    OperationInfo, OperationRequest, OperationResponse, OperationTask,
    DeviceLogEntry, DeviceLogsResponse,
    DeviceHealthSummary, HealthReport,
    BatchOperationRequest, BatchOperationResponse,
    DeviceUpgradeRequest, DeviceUpgradeResponse, FirmwareVersion
)
from app.services.device_ops import device_ops_service, HealthLevel
from app.services.device_command_service import device_command_service

router = APIRouter(dependencies=[Depends(deps.get_current_active_user)])
logger = logging.getLogger(__name__)


# ==================== 健康状态 ====================

@router.get("/health", response_model=HealthReport)
async def get_health_report(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    status: Optional[str] = Query(None, description="按状态筛选"),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取设备健康报告

    返回所有设备的健康状态汇总和各设备的详细健康信息。
    """
    # 获取设备列表
    devices = await crud.device.get_multi(
        db, skip=skip, limit=limit, status=status
    )

    # 计算健康状态
    device_statuses = []
    summary_data = {
        "total": len(devices),
        "online": 0,
        "offline": 0,
        "excellent": 0,
        "good": 0,
        "warning": 0,
        "danger": 0,
        "critical": 0,
        "total_score": 0
    }

    for device in devices:
        status = device_ops_service.get_device_status_summary(device)
        device_statuses.append(status)

        # 统计
        if device.status == "online":
            summary_data["online"] += 1
        else:
            summary_data["offline"] += 1

        level = status["health_level"]
        if level == HealthLevel.EXCELLENT.value:
            summary_data["excellent"] += 1
        elif level == HealthLevel.GOOD.value:
            summary_data["good"] += 1
        elif level == HealthLevel.WARNING.value:
            summary_data["warning"] += 1
        elif level == HealthLevel.DANGER.value:
            summary_data["danger"] += 1
        else:
            summary_data["critical"] += 1

        summary_data["total_score"] += status["health_score"]

    # 计算平均分
    avg_score = summary_data["total_score"] / len(devices) if devices else 0

    summary = DeviceHealthSummary(
        total_devices=summary_data["total"],
        online_devices=summary_data["online"],
        offline_devices=summary_data["offline"],
        excellent_count=summary_data["excellent"],
        good_count=summary_data["good"],
        warning_count=summary_data["warning"],
        danger_count=summary_data["danger"],
        critical_count=summary_data["critical"],
        avg_health_score=round(avg_score, 1)
    )

    return HealthReport(
        summary=summary,
        devices=device_statuses,
        generated_at=datetime.now().isoformat()
    )


@router.get("/{device_id}/status", response_model=DeviceOpsStatus)
async def get_device_ops_status(
    device_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取设备运维状态

    返回设备的详细运维信息，包括健康评分、进程状态、代码版本等。
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    return device_ops_service.get_device_status_summary(device)


@router.get("/{device_id}/health", response_model=HealthStatus)
async def get_device_health(
    device_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取设备健康评分
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    health = device_ops_service.calculate_health_score(device)
    return HealthStatus(**health)


# ==================== 运维操作 ====================

@router.get("/operations", response_model=List[OperationInfo])
async def list_operations():
    """
    获取可用的运维操作列表
    """
    return device_ops_service.get_available_operations()


@router.post("/{device_id}/operate", response_model=OperationResponse)
async def operate_device(
    device_id: str,
    operation_req: OperationRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    对设备执行运维操作

    支持的操作：
    - restart: 重启进程
    - reboot: 重启设备
    - view_log: 查看日志
    - check_process: 检查进程
    - sync_time: 同步时间
    - clear_cache: 清理缓存
    - check_network: 网络检测
    - pull_code: 拉取代码

    注意：设备端未开启时，命令将无法送达，系统会返回任务创建成功。
    """
    # 验证设备存在
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    # 验证操作类型
    if operation_req.operation not in device_ops_service.OPERATIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的操作: {operation_req.operation}"
        )

    task = device_ops_service.create_operation_task(
        device_id=device_id,
        operation=operation_req.operation,
        params=operation_req.params
    )

    # 通过 HTTP 命令队列发送（设备轮询获取）
    try:
        params = {
            "task_id": task["task_id"],
            "operation": operation_req.operation,  # 添加 operation 字段
            **(operation_req.params or {})
        }
        if operation_req.operation == "reboot":
            params["confirm"] = True
        await device_command_service.create_command(
            db,
            device_id=device_id,
            command=operation_req.operation,
            params=params,
            priority=8,
            expired_seconds=600,
        )
        device_ops_service.update_task_status(task["task_id"], "sending")
        message = "命令已入队，等待设备轮询执行"
    except Exception as e:
        device_ops_service.update_task_status(task["task_id"], "failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"命令创建失败: {str(e)}") from e

    return OperationResponse(
        success=True,
        task_id=task["task_id"],
        message=message,
        operation=operation_req.operation,
        device_id=device_id
    )


@router.get("/{device_id}/operations/tasks", response_model=List[OperationTask])
async def get_device_operation_tasks(
    device_id: str,
    limit: int = Query(10, ge=1, le=50),
):
    """
    获取设备最近的运维任务
    """
    return device_ops_service.get_device_tasks(device_id, limit)


@router.get("/tasks/{task_id}", response_model=OperationTask)
async def get_task_status(
    task_id: str,
):
    """
    获取运维任务状态
    """
    task = device_ops_service.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


# ==================== 设备日志 ====================

@router.get("/{device_id}/logs", response_model=DeviceLogsResponse)
async def get_device_logs(
    device_id: str,
    level: Optional[str] = Query(None, description="日志级别筛选"),
    hours: int = Query(24, ge=1, le=168, description="查询时间范围(小时)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(deps.get_db),
):
    """获取设备真实通信和命令执行日志。"""
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    raw_logs = await crud.device.get_communication_logs(
        db,
        device_id=device_id,
        skip=0,
        limit=1000,
    )
    cutoff = datetime.now() - timedelta(hours=hours)
    real_logs = []
    for item in raw_logs:
        if item.timestamp and item.timestamp < cutoff:
            continue
        if item.error_message or item.result in {"failed", "error"}:
            log_level = "ERROR"
        elif item.result in {"timeout", "expired"}:
            log_level = "WARN"
        else:
            log_level = "INFO"
        payload = json.dumps(item.payload or {}, ensure_ascii=False, default=str)
        message = f"{item.command or item.log_type}: {item.result or 'received'}"
        if item.error_message:
            message += f" - {item.error_message}"
        elif payload != "{}":
            message += f" - {payload[:240]}"
        real_logs.append(DeviceLogEntry(
            timestamp=item.timestamp.isoformat() if item.timestamp else datetime.now().isoformat(),
            level=log_level,
            source=f"{item.log_type}/{item.direction}",
            message=message,
        ))

    if level:
        real_logs = [log for log in real_logs if log.level == level.upper()]

    start = (page - 1) * page_size
    end = start + page_size
    paginated_logs = real_logs[start:end]

    return DeviceLogsResponse(
        device_id=device_id,
        logs=paginated_logs,
        total=len(real_logs),
        page=page,
        page_size=page_size
    )


# ==================== 批量操作 ====================

@router.post("/operations/batch", response_model=BatchOperationResponse)
async def batch_operate_devices(
    batch_req: BatchOperationRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    批量对多个设备执行运维操作
    """
    # 验证操作类型
    if batch_req.operation not in device_ops_service.OPERATIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的操作: {batch_req.operation}"
        )

    tasks = []
    accepted = 0

    for device_id in batch_req.device_ids:
        # 验证设备存在
        device = await crud.device.get(db, device_id=device_id)
        if not device:
            continue

        # 创建设任
        task = device_ops_service.create_operation_task(
            device_id=device_id,
            operation=batch_req.operation,
            params=batch_req.params
        )

        try:
            params = {
                "task_id": task["task_id"],
                "operation": batch_req.operation,  # 添加 operation 字段
                **(batch_req.params or {})
            }
            if batch_req.operation == "reboot":
                params["confirm"] = True
            await device_command_service.create_command(
                db,
                device_id=device_id,
                command=batch_req.operation,
                params=params,
                priority=8,
                expired_seconds=600,
            )
            device_ops_service.update_task_status(task["task_id"], "sending")
        except Exception as e:
            device_ops_service.update_task_status(task["task_id"], "failed", error=str(e))
            logger.warning(f"命令入队失败: {e}")
            continue

        tasks.append(OperationResponse(
            success=True,
            task_id=task["task_id"],
            message="任务已创建",
            operation=batch_req.operation,
            device_id=device_id
        ))
        accepted += 1

    return BatchOperationResponse(
        success=accepted > 0,
        total=len(batch_req.device_ids),
        accepted=accepted,
        tasks=tasks,
        message=f"已创建 {accepted}/{len(batch_req.device_ids)} 个任务"
    )


# ==================== 固件版本 ====================

@router.get("/firmware/versions", response_model=List[FirmwareVersion])
async def list_firmware_versions():
    """
    获取可用的固件版本列表

    注意：当前返回空列表，固件上传功能后续实现。
    """
    # TODO: 从数据库或文件系统读取固件版本
    return []


@router.post("/{device_id}/upgrade", response_model=DeviceUpgradeResponse)
async def upgrade_device(
    device_id: str,
    upgrade_req: DeviceUpgradeRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    升级设备固件

    注意：OTA 升级功能后续实现，当前仅记录任务。
    """
    device = await crud.device.get(db, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    current_version = device.firmware_version or "unknown"

    # 创建升级任务
    task = device_ops_service.create_operation_task(
        device_id=device_id,
        operation="upgrade",
        params={
            "version": upgrade_req.version,
            "force": upgrade_req.force,
            "backup": upgrade_req.backup
        }
    )

    return DeviceUpgradeResponse(
        success=True,
        task_id=task["task_id"],
        device_id=device_id,
        current_version=current_version,
        target_version=upgrade_req.version,
        message="升级任务已创建，等待设备响应",
        estimated_time=300  # 预估5分钟
    )
