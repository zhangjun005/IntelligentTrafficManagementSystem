"""
紧急车辆相关 Pydantic 模式
"""
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EmergencyVehicleBase(BaseModel):
    """紧急车辆基础模式"""
    vehicle_id: Optional[str] = Field(None, description="车辆ID", max_length=50)
    vehicle_type: Optional[str] = Field(None, description="车辆类型")
    plate_number: Optional[str] = Field(None, description="车牌号", max_length=20)
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    road_id: Optional[str] = Field(None, description="道路ID", max_length=50)
    direction: Optional[str] = Field(None, description="来向方向")
    priority_level: int = Field(5, description="优先级", ge=1, le=10)
    eta_seconds: Optional[int] = Field(None, description="预计到达秒数")
    require_green_corridor: bool = Field(True, description="是否需要绿波通道")


class EmergencyVehicleCreate(EmergencyVehicleBase):
    """紧急车辆创建模式"""
    pass


class EmergencyVehicleUpdate(BaseModel):
    """紧急车辆更新模式"""
    status: Optional[str] = Field(None, description="状态")
    eta_seconds: Optional[int] = Field(None, description="预计到达秒数")


class EmergencyVehicleInDBBase(EmergencyVehicleBase):
    """数据库中的紧急车辆基础模式"""
    id: UUID
    status: str
    detected_at: datetime
    cleared_at: Optional[datetime]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EmergencyVehicle(EmergencyVehicleInDBBase):
    """紧急车辆模式"""
    pass
