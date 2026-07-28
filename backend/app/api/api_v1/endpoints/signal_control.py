"""
信号控制 API 端点
"""
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core import deps
from app.core.config import settings
from app.models.signal_control import SignalCommand
from app.models.device import Device, DeviceCommand, DeviceIntersection
from app.schemas.signal_control import (
    SignalCommandCreate,
    SignalCommandResponse,
    SignalControlConfigCreate,
    SignalControlConfigUpdate,
    SignalControlConfig
)
from app.services.signal_decision import (
    SignalDecisionService,
    SignalCommand as SignalCmd,
)
from app.services.device_command_service import device_command_service

router = APIRouter(dependencies=[Depends(deps.get_current_active_user)])
logger = logging.getLogger(__name__)


# adjust_signal 整数 -> 兼容 command_type 字符串 (用于历史日志字段)
_ADJUST_TO_COMMAND_TYPE = {
    0: "keep_current",
    1: "extend_green",
    2: "force_red",
    3: "force_green",
    4: "force_yellow",
    5: "flash_yellow",
    6: "all_red",
    7: "lights_off",
}


def _adjust_to_command_type(adjust_signal: int) -> str:
    return _ADJUST_TO_COMMAND_TYPE.get(adjust_signal, "unknown")


def _as_utc(value: Optional[datetime]) -> datetime:
    if value is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class SignalDecisionResponse(BaseModel):
    """信号决策响应"""
    intersection_id: str
    decisions: List[dict]
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S"))


@router.post("/send", response_model=SignalCommandResponse)
async def send_signal_command(
    command: SignalCommandCreate,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    发送信号指令到设备

    协议变更 (v2):
    - road_id: 方向枚举 0-3 (0=东 1=西 2=南 3=北, 开发板内部约定)
    - adjust_signal: 动作枚举 0-7 (含义见 AdjustSignal)
    - 后端不再硬编码业务动作映射, 仅校验范围, 真正含义由开发板固件 + 前端 UI 协议定义
    - 默认值: road_id=0 (东), adjust_signal=0 (保持)
    """
    # 归一化为整数 (兼容旧字符串入参)
    road_id_int = int(command.road_id)
    adjust_int = int(command.adjust_signal)

    # 创建命令记录
    db_command = SignalCommand(
        intersection_id=command.intersection_id,
        road_id=road_id_int,
        adjust_signal=adjust_int,
        congestion_reason=command.congestion_reason or command.source,
        command_type=command.command_type or _adjust_to_command_type(adjust_int),
        source=command.source,
        priority=command.priority,
        status="pending",
        valid_from=datetime.now(),
        valid_until=datetime.now() + timedelta(seconds=command.valid_seconds)
    )
    db.add(db_command)
    await db.commit()
    await db.refresh(db_command)

    # 写入 HTTP 命令队列
    success = False
    try:
        # 转换为服务层命令 (归一化为整型)
        svc_command = SignalCmd(
            intersection_id=command.intersection_id,
            road_id=road_id_int,
            adjust_signal=adjust_int,
            reason=command.congestion_reason or command.source,
            source=command.source,
            priority=command.priority,
            valid_seconds=command.valid_seconds,
            extra={"signal_command_id": str(db_command.id)},
        )

        queued_command = await device_command_service.create_signal_command(
            db,
            signal_command=svc_command,
            log_result="queued"
        )
        success = queued_command is not None

        if success:
            db_command.status = "queued"
            db_command.sent_at = datetime.now()
            await db.commit()
    except ValueError as e:
        logger.error(f"信号命令入队失败: {e}")
        db_command.status = "failed"
        db_command.congestion_reason = f"入队失败: {e}"[:100]
        await db.commit()
    except Exception as e:
        logger.error(f"信号命令入队异常: {e}")
        db_command.status = "failed"
        db_command.congestion_reason = f"入队异常: {e}"[:100]
        await db.commit()

    return SignalCommandResponse(
        success=success,
        command_id=str(db_command.id),
        message="指令发送成功" if success else "指令发送失败",
        sent_to_device=success
    )


@router.get("/decisions/{intersection_id}", response_model=SignalDecisionResponse)
async def get_signal_decisions(
    intersection_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取当前信号决策建议 (用于前端展示)
    """
    # 获取活跃事故
    incidents = await crud.incident.get_active_by_intersection(db, intersection_id)
    incident_dicts = [
        {
            "id": str(i.id),
            "incident_type": i.incident_type,
            "severity": i.severity,
            "road_id": i.road_id,
            "estimated_duration": i.estimated_duration
        }
        for i in incidents
    ]

    # 获取紧急车辆
    vehicles = await crud.emergency_vehicle.get_approaching(db, intersection_id)
    vehicle_dicts = [
        {
            "id": str(v.id),
            "vehicle_type": v.vehicle_type,
            "road_id": v.road_id,
            "eta_seconds": v.eta_seconds
        }
        for v in vehicles
    ]

    # 获取预测数据
    from app.services.prediction_hybrid import traffic_predictor
    
    prediction_dicts = []
    try:
        # 获取最近的车流数据
        flow_data = await crud.traffic_flow_data.get_recent_data(
            db, intersection_id=intersection_id, hours=1
        )
        
        if flow_data and len(flow_data) >= 3:
            # 转换为预测服务需要的格式
            data_list = [
                {
                    'intersection_id': d.intersection_id,
                    'timestamp': d.timestamp,
                    'total_count': d.detection_data.get('total_count', 0),
                    'avg_speed': d.detection_data.get('avg_speed', 45),
                    'congestion_level': d.detection_data.get('congestion_level', 0),
                }
                for d in flow_data
            ]
            
            # 生成预测 (未来6个周期 = 30分钟)
            predictions = await traffic_predictor.predict_next_n_periods(
                data_list, n_periods=6, intersection_id=intersection_id
            )
            
            # 获取路口的道路信息用于映射
            roads = await crud.road.get_by_intersection(db, intersection_id=intersection_id)
            road_ids = [r.id for r in roads] if roads else []
            
            # 转换为决策服务格式 (预测数据应用到所有道路)
            for pred in predictions:
                for road_id in road_ids:
                    prediction_dicts.append({
                        'road_id': road_id,
                        'congestion_level': pred.get('congestion_level', 0),
                        'predicted_flow': pred.get('predicted_flow', 0),
                        'timestamp': pred.get('timestamp')
                    })
    except Exception as e:
        logger.warning(f"预测数据获取失败: {e}")
        prediction_dicts = []

    # 新增：获取道路两端数据用于拥堵逆推
    from app.services.road_congestion_calculator import road_congestion_calculator
    roads_data = {}
    
    try:
        roads = await crud.road.get_by_intersection(db, intersection_id=intersection_id)
        
        for road in roads:
            road_id = road.id
            
            # 获取起点路口的检测数据
            start_data = await crud.traffic_flow_data.get_recent_data(
                db, intersection_id=road.start_intersection_id, hours=1
            )
            start_data_list = [
                {
                    'congestion_level': d.detection_data.get('congestion_level', 0),
                    'avg_speed': d.detection_data.get('avg_speed', 45),
                    'total_count': d.detection_data.get('total_count', 0),
                }
                for d in (start_data[-10:] if start_data else [])
            ]
            
            # 获取终点路口的检测数据
            end_data = await crud.traffic_flow_data.get_recent_data(
                db, intersection_id=road.end_intersection_id, hours=1
            )
            end_data_list = [
                {
                    'congestion_level': d.detection_data.get('congestion_level', 0),
                    'avg_speed': d.detection_data.get('avg_speed', 45),
                    'total_count': d.detection_data.get('total_count', 0),
                }
                for d in (end_data[-10:] if end_data else [])
            ]
            
            # 计算道路拥堵（双向逆推）
            congestion_info = road_congestion_calculator.calculate(
                road_id=road_id,
                start_intersection_id=road.start_intersection_id,
                end_intersection_id=road.end_intersection_id,
                start_data=start_data_list,
                end_data=end_data_list
            )
            
            roads_data[road_id] = {
                'road_id': road_id,
                'start_intersection_id': road.start_intersection_id,
                'end_intersection_id': road.end_intersection_id,
                'congestion_info': congestion_info,
                'start_data': start_data_list,
                'end_data': end_data_list,
            }
    except Exception as e:
        logger.warning(f"道路拥堵计算失败: {e}")
        roads_data = {}

    # 生成决策（传入道路两端数据）
    service = SignalDecisionService()
    commands = await service.decide_signals(
        intersection_id,
        prediction_dicts,
        incident_dicts,
        vehicle_dicts,
        roads_data=roads_data if roads_data else None
    )

    return SignalDecisionResponse(
        intersection_id=intersection_id,
        decisions=[
            {
                "road_id": cmd.road_id,
                "adjust_signal": cmd.adjust_signal,
                "reason": cmd.reason,
                "priority": cmd.priority,
                "source": cmd.source,
                "valid_seconds": cmd.valid_seconds,
                "generated_at": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
            }
            for cmd in commands
        ]
    )


@router.get("/commands")
async def get_signal_commands(
    intersection_id: str,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(deps.get_db),
):
    """获取信号指令历史"""
    commands = await crud.signal_command.get_history(
        db, intersection_id, skip=skip, limit=limit
    )
    return commands


@router.get("/config/{intersection_id}")
async def get_signal_config(
    intersection_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """获取信号控制配置"""
    config = await crud.signal_control_config.get_by_intersection(db, intersection_id)
    if not config:
        # 返回默认配置
        return SignalControlConfig(
            intersection_id=intersection_id,
            control_mode="auto",
            enable_prediction_adjustment=True,
            enable_incident_response=True,
            enable_emergency_priority=True,
            congestion_threshold=0.6,
            prediction_confidence_threshold=0.7
        )
    return config


@router.post("/config", response_model=SignalControlConfig)
async def create_or_update_config(
    config: SignalControlConfigCreate,
    db: AsyncSession = Depends(deps.get_db),
):
    """创建或更新信号控制配置"""
    db_config = await crud.signal_control_config.create_or_update(
        db,
        intersection_id=config.intersection_id,
        config_data=config.model_dump(exclude={"intersection_id"})
    )
    return db_config


@router.patch("/config/{intersection_id}")
async def update_signal_config(
    intersection_id: str,
    config: SignalControlConfigUpdate,
    db: AsyncSession = Depends(deps.get_db),
):
    """更新信号控制配置"""
    db_config = await crud.signal_control_config.create_or_update(
        db,
        intersection_id=intersection_id,
        config_data=config.model_dump(exclude_unset=True)
    )
    return db_config


@router.get("/device-status")
async def get_device_status(
    intersection_id: Optional[str] = None,
    db: AsyncSession = Depends(deps.get_db),
):
    """返回心跳和命令回执确认过的真实状态。"""
    await crud.device.expire_stale_devices(db)
    query = (
        select(Device, DeviceIntersection)
        .join(DeviceIntersection, Device.id == DeviceIntersection.device_id)
        .where(DeviceIntersection.status == "active")
    )
    if intersection_id:
        query = query.where(DeviceIntersection.intersection_id == intersection_id)
    query = query.order_by(
        DeviceIntersection.is_primary.desc(),
        Device.last_heartbeat.desc().nullslast(),
    )
    row = (await db.execute(query.limit(1))).first()
    now = datetime.now(timezone.utc)
    if not row:
        return {
            "status": "offline",
            "mode": "http",
            "edge_device": {"online": False},
            "cloud_platform": True,
            "stm32": {"online": False, "confirmed": False},
            "signal_state": "unknown",
            "countdown": 0,
            "last_update": now.isoformat(),
        }

    edge_device, binding = row
    control_device_id = settings.SC171_CONTROL_DEVICE_ID
    control_device = edge_device
    preferred_device = await crud.device.get(db, device_id=control_device_id)
    if preferred_device:
        preferred_binding = (
            await db.execute(
                select(DeviceIntersection)
                .where(DeviceIntersection.device_id == preferred_device.id)
                .where(DeviceIntersection.intersection_id == binding.intersection_id)
                .where(DeviceIntersection.status == "active")
                .limit(1)
            )
        ).scalar_one_or_none()
        if preferred_binding:
            control_device = preferred_device
    command = (
        await db.execute(
            select(DeviceCommand)
            .where(DeviceCommand.device_id == control_device.id)
            .where(DeviceCommand.command.in_(["adjust_signal", "clear_signal"]))
            .order_by(DeviceCommand.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    edge_signal = (
        await db.execute(
            select(SignalCommand)
            .where(SignalCommand.intersection_id == binding.intersection_id)
            .order_by(
                func.coalesce(
                    SignalCommand.sent_at,
                    SignalCommand.created_at,
                ).desc()
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    use_edge_signal = bool(
        edge_signal
        and _as_utc(edge_signal.sent_at or edge_signal.created_at)
        >= _as_utc(command.created_at if command else None)
    )

    result_data = {}
    if command and command.result:
        try:
            result_data = json.loads(command.result)
        except (TypeError, json.JSONDecodeError):
            result_data = {}

    params = command.params if command and command.params else {}
    action = int(edge_signal.adjust_signal or 0) if use_edge_signal else (
        int(params.get("adjust_signal", 0)) if command else 0
    )
    countdown = 0
    if use_edge_signal and edge_signal.status == "executed" and edge_signal.valid_until:
        countdown = max(0, int((_as_utc(edge_signal.valid_until) - now).total_seconds()))
    elif command and command.status == "executed" and action:
        release_at = result_data.get("release_at")
        if release_at is not None:
            countdown = max(0, int(float(release_at) - now.timestamp()))
        elif command.executed_at:
            executed_at = command.executed_at
            if executed_at.tzinfo is None:
                executed_at = executed_at.replace(tzinfo=timezone.utc)
            elapsed = (now - executed_at).total_seconds()
            countdown = max(0, int(params.get("valid_seconds", 0) - elapsed))

    state_by_action = {
        0: "automatic",
        1: "green",
        2: "red",
        3: "green",
        4: "yellow",
        5: "yellow_flash",
        6: "red",
        7: "off",
    }
    signal_state = state_by_action.get(action, "unknown")
    if use_edge_signal and edge_signal.status != "executed":
        signal_state = "pending"
    elif action and countdown <= 0:
        signal_state = "automatic"

    stm32_confirmed = (
        edge_signal.status == "executed" if use_edge_signal
        else bool(result_data.get("stm32_confirmed"))
    )
    stm32_online = bool(
        control_device.status == "online"
        and control_device.power_status == "stm32_online"
    )
    return {
        "status": control_device.status,
        "mode": "http",
        "edge_device": {
            "id": edge_device.id,
            "online": edge_device.status == "online",
            "last_heartbeat": edge_device.last_heartbeat.isoformat() if edge_device.last_heartbeat else None,
        },
        "control_device": {
            "id": control_device.id,
            "online": control_device.status == "online",
            "last_heartbeat": control_device.last_heartbeat.isoformat() if control_device.last_heartbeat else None,
        },
        "cloud_platform": True,
        "stm32": {
            "online": stm32_online,
            "confirmed": stm32_confirmed,
            "ack_hex": None if use_edge_signal else result_data.get("ack_hex"),
        },
        "signal_state": signal_state,
        "countdown": countdown,
        "last_command": ({
            "id": str(edge_signal.id),
            "status": edge_signal.status,
            "action": action,
            "road_id": edge_signal.road_id,
            "error": None,
            "source": edge_signal.source,
            "reason": edge_signal.congestion_reason,
        } if use_edge_signal else ({
            "id": command.id,
            "status": command.status,
            "action": action,
            "road_id": params.get("road_id"),
            "error": command.error_message,
            "source": "cloud_command",
            "reason": params.get("reason"),
        } if command else None)),
        "last_update": now.isoformat(),
    }
