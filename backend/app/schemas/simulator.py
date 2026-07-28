"""
模拟器相关Pydantic模式
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ==================== 模拟器配置模式 ====================

class SimulatorConfigBase(BaseModel):
    """
    模拟器配置基础模式
    """
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    camera_id: Optional[str] = Field(None, description="摄像头ID（可选）", max_length=50)
    name: Optional[str] = Field(None, description="配置名称（可选，默认使用路口ID）", max_length=100)

    # 流量配置
    base_flow: int = Field(100, description="基准流量 (辆/5分钟)", ge=0)
    flow_variance: float = Field(0.2, description="流量波动比例 (±20%)", ge=0, le=1)

    # 高峰配置
    peak_multiplier: float = Field(3.0, description="高峰流量倍数", ge=1)
    peak_hours: List[int] = Field([7, 8, 17, 18], description="高峰时段列表 [7, 8, 17, 18]")

    # 速度配置
    base_speed: int = Field(45, description="基准速度 (km/h)", ge=0)
    speed_variance: int = Field(15, description="速度波动范围 (±15 km/h)", ge=0)

    # 状态控制
    is_active: bool = Field(False, description="是否激活")

    @field_validator('peak_hours')
    @classmethod
    def validate_peak_hours(cls, v):
        for hour in v:
            if not (0 <= hour <= 23):
                raise ValueError(f"小时值 {hour} 无效，必须在 0-23 之间")
        return sorted(list(set(v)))  # 去重并排序


class SimulatorConfigCreate(SimulatorConfigBase):
    """
    模拟器配置创建模式
    """
    pass


class SimulatorConfigUpdate(BaseModel):
    """
    模拟器配置更新模式
    """
    name: Optional[str] = Field(None, description="配置名称")
    base_flow: Optional[int] = Field(None, description="基准流量", ge=0)
    flow_variance: Optional[float] = Field(None, description="流量波动比例", ge=0, le=1)
    peak_multiplier: Optional[float] = Field(None, description="高峰流量倍数", ge=1)
    peak_hours: Optional[List[int]] = Field(None, description="高峰时段列表")
    base_speed: Optional[int] = Field(None, description="基准速度", ge=0)
    speed_variance: Optional[int] = Field(None, description="速度波动范围", ge=0)
    is_active: Optional[bool] = Field(None, description="是否激活")


class SimulatorConfigInDBBase(SimulatorConfigBase):
    """
    数据库中的模拟器配置基础模式
    """
    id: UUID
    last_run: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator('id', mode='before')
    @classmethod
    def parse_uuid(cls, v):
        if isinstance(v, UUID):
            return str(v)
        return v


class SimulatorConfig(SimulatorConfigInDBBase):
    """
    模拟器配置模式
    """
    pass


class SimulatorConfigBrief(SimulatorConfigInDBBase):
    """
    模拟器配置简要模式（用于列表展示）
    """
    pass


# ==================== 模拟器状态模式 ====================

class SimulatorStatusBase(BaseModel):
    """
    模拟器状态基础模式
    """
    is_running: bool = Field(False, description="是否运行中")
    interval_seconds: int = Field(300, description="执行间隔 (秒)", ge=30, le=3600)


class SimulatorStatusUpdate(BaseModel):
    """
    模拟器状态更新模式
    """
    interval_seconds: Optional[int] = Field(None, description="执行间隔 (秒)", ge=30, le=3600)


class SimulatorStatusInDBBase(SimulatorStatusBase):
    """
    数据库中的模拟器状态基础模式
    """
    id: str
    last_execution: Optional[datetime]
    total_executions: int
    total_data_points: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SimulatorStatus(SimulatorStatusInDBBase):
    """
    模拟器状态模式
    """
    pass


# ==================== 控制命令模式 ====================

class SimulatorControlCommand(BaseModel):
    """
    模拟器控制命令
    """
    action: str = Field(..., description="控制动作", pattern="^(start|stop|restart)$")
    interval_seconds: Optional[int] = Field(None, description="执行间隔 (秒)", ge=30, le=3600)


class SimulatorControlResponse(BaseModel):
    """
    模拟器控制响应
    """
    success: bool = Field(..., description="是否成功")
    message: str = Field(..., description="响应消息")
    current_status: SimulatorStatus = Field(..., description="当前状态")


# ==================== 批量配置模式 ====================

class BulkSimulatorConfigCreate(BaseModel):
    """
    批量创建模拟器配置
    """
    configs: List[SimulatorConfigCreate] = Field(..., description="配置列表", min_length=1, max_length=100)


class SimulatorPreset(BaseModel):
    """
    模拟器预设配置
    """
    name: str = Field(..., description="预设名称")
    description: str = Field(..., description="预设描述")
    base_flow: int = Field(..., description="基准流量")
    peak_multiplier: float = Field(..., description="高峰倍数")
    peak_hours: List[int] = Field(..., description="高峰时段")
    base_speed: int = Field(..., description="基准速度")


# ==================== 模拟数据预览模式 ====================

class SimulatorDataPreview(BaseModel):
    """
    模拟数据预览（单条）
    """
    intersection_id: str
    camera_id: str
    timestamp: datetime
    detection_data: Dict[str, Any]
    data_source: str = Field("simulation", description="数据来源标识")


class SimulatorDataPreviewResponse(BaseModel):
    """
    模拟数据预览响应
    """
    config_id: str
    intersection_id: str
    preview_data: SimulatorDataPreview
