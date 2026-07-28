"""
路口数据来源相关Pydantic模式
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class IntersectionDataSourceBase(BaseModel):
    """
    路口数据来源基础模式
    """
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    data_source_type: str = Field(
        ...,
        description="数据来源类型",
        pattern="^(real|simulation)$"
    )
    device_id: Optional[str] = Field(None, description="绑定的设备ID", max_length=50)
    notes: Optional[str] = Field(None, description="备注")
    is_active: bool = Field(True, description="是否启用")


class IntersectionDataSourceCreate(IntersectionDataSourceBase):
    """
    路口数据来源创建模式
    """
    pass


class IntersectionDataSourceUpdate(BaseModel):
    """
    路口数据来源更新模式
    """
    data_source_type: Optional[str] = Field(
        None,
        description="数据来源类型",
        pattern="^(real|simulation)$"
    )
    device_id: Optional[str] = Field(None, description="绑定的设备ID", max_length=50)
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class IntersectionDataSourceInDBBase(IntersectionDataSourceBase):
    """
    数据库中的路口数据来源基础模式
    """
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IntersectionDataSource(IntersectionDataSourceInDBBase):
    """
    路口数据来源模式
    """
    pass


class IntersectionDataSourceWithIntersection(IntersectionDataSource):
    """
    包含路口信息的路口数据来源模式
    """
    intersection_name: Optional[str] = None
    intersection_type: Optional[str] = None
    intersection_status: Optional[str] = None
