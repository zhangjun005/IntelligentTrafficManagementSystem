"""
信号控制相关 Pydantic 模式
"""
from datetime import datetime
from enum import IntEnum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SignalDirection(IntEnum):
    """
    路口方向（开发板内部约定；后端只透传，含义由 STM32 固件负责）
    0=东(→东西向), 1=西, 2=南, 3=北
    """
    EAST = 0
    WEST = 1
    SOUTH = 2
    NORTH = 3


class AdjustSignal(IntEnum):
    """
    信号动作枚举（8 态）

    设计原则：后端不硬编码业务含义，约束范围即可，便于后续扩展。
    0=保持当前状态（默认）

    绿灯类:
      1=延长绿灯(拥堵)
      3=强制绿灯

    红灯类:
      2=强制红灯
      6=全红清场

    黄灯类:
      4=强制黄灯
      5=黄闪(夜间模式)

    控制类:
      7=关闭信号灯(维护)
    """
    KEEP_CURRENT = 0      # 保持当前（默认）
    EXTEND_GREEN = 1      # 延长绿灯
    FORCE_RED = 2         # 强制红灯
    FORCE_GREEN = 3       # 强制绿灯
    FORCE_YELLOW = 4      # 强制黄灯
    FLASH_YELLOW = 5      # 黄闪
    ALL_RED = 6           # 全红清场
    LIGHTS_OFF = 7        # 关灯（维护）


class SignalCommandBase(BaseModel):
    """信号指令基础模式
    - road_id: 方向枚举值(0-3, 开发板内部映射)
    - adjust_signal: 动作枚举值(0-7, 后端只校验范围)
    """
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    road_id: SignalDirection = Field(
        SignalDirection.EAST,
        description="方向: 0=东 1=西 2=南 3=北（开发板内部约定）"
    )
    adjust_signal: AdjustSignal = Field(
        AdjustSignal.KEEP_CURRENT,
        description=(
            "信号动作: 0=保持 1=延长绿灯 2=强制红灯 3=强制绿灯 "
            "4=强制黄灯 5=黄闪 6=全红 7=关灯"
        )
    )
    congestion_reason: Optional[str] = Field(None, description="原因")
    command_type: Optional[str] = Field(None, description="指令类型")
    priority: int = Field(5, description="优先级", ge=1, le=10)
    source: Optional[str] = Field(None, description="来源")
    valid_seconds: int = Field(300, description="有效期秒数", ge=10, le=3600)


class SignalCommandCreate(SignalCommandBase):
    """信号指令创建模式"""
    pass


class SignalCommandInDBBase(SignalCommandBase):
    """数据库中的信号指令基础模式"""
    id: UUID
    status: str
    valid_from: datetime
    valid_until: Optional[datetime]
    created_at: datetime
    sent_at: Optional[datetime]
    executed_at: Optional[datetime]

    model_config = ConfigDict(from_attributes=True)


class SignalCommand(SignalCommandInDBBase):
    """信号指令模式"""
    pass


class SignalCommandResponse(BaseModel):
    """信号指令响应"""
    success: bool
    command_id: str
    message: str
    sent_to_device: bool


class SignalControlConfigBase(BaseModel):
    """信号控制配置基础模式"""
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    control_mode: str = Field("auto", description="控制模式")
    enable_prediction_adjustment: bool = Field(True, description="启用预测调整")
    enable_incident_response: bool = Field(True, description="启用事故响应")
    enable_emergency_priority: bool = Field(True, description="启用紧急车辆优先级")
    congestion_threshold: float = Field(0.6, description="拥堵阈值", ge=0, le=1)
    prediction_confidence_threshold: float = Field(0.7, description="预测置信度阈值", ge=0, le=1)


class SignalControlConfigCreate(SignalControlConfigBase):
    """信号控制配置创建模式"""
    pass


class SignalControlConfigUpdate(BaseModel):
    """信号控制配置更新模式"""
    control_mode: Optional[str] = Field(None, description="控制模式")
    enable_prediction_adjustment: Optional[bool] = Field(None, description="启用预测调整")
    enable_incident_response: Optional[bool] = Field(None, description="启用事故响应")
    enable_emergency_priority: Optional[bool] = Field(None, description="启用紧急车辆优先级")
    congestion_threshold: Optional[float] = Field(None, description="拥堵阈值", ge=0, le=1)
    prediction_confidence_threshold: Optional[float] = Field(None, description="预测置信度阈值", ge=0, le=1)


class SignalControlConfigInDBBase(SignalControlConfigBase):
    """数据库中的信号控制配置基础模式"""
    id: UUID
    created_at: datetime
    updated_at: Optional[datetime]

    model_config = ConfigDict(from_attributes=True)


class SignalControlConfig(SignalControlConfigInDBBase):
    """信号控制配置模式"""
    pass
