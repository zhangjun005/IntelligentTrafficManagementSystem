"""
事故相关 Pydantic 模式
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class IncidentBase(BaseModel):
    """事故基础模式"""
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    road_id: Optional[str] = Field(None, description="道路ID", max_length=50)
    incident_type: str = Field(..., description="事故类型")
    severity: str = Field("medium", description="严重程度")
    latitude: Optional[float] = Field(None, description="纬度")
    longitude: Optional[float] = Field(None, description="经度")
    description: Optional[str] = Field(None, description="描述")
    source: Optional[str] = Field(None, description="来源")
    estimated_duration: Optional[int] = Field(None, description="预计持续分钟数")


class IncidentCreate(IncidentBase):
    """事故创建模式"""
    pass


class IncidentUpdate(BaseModel):
    """事故更新模式"""
    status: Optional[str] = Field(None, description="状态")
    severity: Optional[str] = Field(None, description="严重程度")
    description: Optional[str] = Field(None, description="描述")
    end_time: Optional[datetime] = Field(None, description="结束时间")


class IncidentInDBBase(IncidentBase):
    """数据库中的事故基础模式"""
    id: UUID
    status: str
    impact_level: int
    start_time: datetime
    end_time: Optional[datetime]
    created_at: datetime
    updated_at: Optional[datetime]

    model_config = ConfigDict(from_attributes=True)


# ==================== 事故图片模式 ====================

class IncidentImageResponse(BaseModel):
    """事故图片响应模式"""
    id: UUID
    incident_id: UUID
    file_name: str
    file_path: str
    file_url: Optional[str] = None
    file_size: Optional[int] = None
    mime_type: Optional[str] = "image/jpeg"
    image_hash: Optional[str] = None
    capture_time: Optional[datetime] = None
    camera_id: Optional[str] = None
    location_lat: Optional[float] = None
    location_lng: Optional[float] = None
    is_verified: bool = False
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IncidentImageCreate(BaseModel):
    """事故图片创建模式"""
    incident_id: UUID = Field(..., description="事故ID")
    file_name: str = Field(..., description="原始文件名")
    file_path: str = Field(..., description="文件存储路径")
    file_url: Optional[str] = Field(None, description="访问URL")
    file_size: Optional[int] = Field(None, description="文件大小(字节)")
    mime_type: Optional[str] = Field("image/jpeg", description="MIME类型")
    image_hash: Optional[str] = Field(None, description="图片Hash")
    capture_time: Optional[datetime] = Field(None, description="拍摄时间")
    camera_id: Optional[str] = Field(None, description="摄像头ID")


class Incident(IncidentInDBBase):
    """事故模式"""
    images: List[IncidentImageResponse] = Field(default_factory=list)


# 导出别名
IncidentResponse = Incident


class IncidentResolve(BaseModel):
    """解决事故请求"""
    notes: Optional[str] = Field(None, description="解决备注")


# ==================== 图片上传请求 ====================

class ImageUploadRequest(BaseModel):
    """图片上传请求（用于 Base64 方式）"""
    incident_id: Optional[UUID] = Field(None, description="事故ID（可选，关联操作时必填）")
    file_name: str = Field(..., description="原始文件名")
    mime_type: str = Field("image/jpeg", description="MIME类型")
    capture_time: Optional[datetime] = Field(None, description="拍摄时间")
    camera_id: Optional[str] = Field(None, description="摄像头ID")
    location_lat: Optional[float] = Field(None, description="拍摄位置纬度")
    location_lng: Optional[float] = Field(None, description="拍摄位置经度")


class ImageUploadResponse(BaseModel):
    """图片上传响应"""
    success: bool
    image_id: Optional[UUID] = None
    file_url: Optional[str] = None
    file_path: Optional[str] = None
    message: str
