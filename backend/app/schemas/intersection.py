"""
路口和道路相关Pydantic模式
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


# 路口相关模式
class IntersectionBase(BaseModel):
    """
    路口基础模式
    """
    id: str = Field(..., description="路口ID", max_length=50)
    name: str = Field(..., description="路口名称", max_length=100)
    type: str = Field(..., description="路口类型", pattern="^(crossroad|threeway)$")
    latitude: Optional[Decimal] = Field(None, description="纬度", ge=-90, le=90)
    longitude: Optional[Decimal] = Field(None, description="经度", ge=-180, le=180)
    status: str = Field("active", description="状态", pattern="^(active|inactive|maintenance)$")


class IntersectionCreate(IntersectionBase):
    """
    路口创建模式
    """
    pass


class IntersectionUpdate(BaseModel):
    """
    路口更新模式
    """
    name: Optional[str] = Field(None, max_length=100)
    type: Optional[str] = Field(None, pattern="^(crossroad|threeway)$")
    latitude: Optional[Decimal] = Field(None, ge=-90, le=90)
    longitude: Optional[Decimal] = Field(None, ge=-180, le=180)
    status: Optional[str] = Field(None, pattern="^(active|inactive|maintenance)$")


class IntersectionInDBBase(IntersectionBase):
    """
    数据库中的路口基础模式
    """
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Intersection(IntersectionInDBBase):
    """
    路口模式
    """
    device_id: Optional[str] = Field(None, description="绑定的设备ID（从 device_intersections 表查询）")
    device_status: Optional[str] = Field(None, description="设备在线状态: online/offline/error")


class IntersectionListResponse(BaseModel):
    """
    路口列表响应模式
    """
    total: int = Field(..., description="路口总数")
    intersections: List[Intersection] = Field(..., description="路口列表")


# 道路相关模式
class CoordinatePoint(BaseModel):
    """
    坐标点
    """
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class RoadBase(BaseModel):
    """
    道路基础模式
    """
    id: str = Field(..., description="道路ID", max_length=50)
    name: str = Field(..., description="道路名称", max_length=100)
    type: str = Field(..., description="道路类型", pattern="^(main_road|secondary|branch)$")
    start_intersection_id: Optional[str] = Field(None, description="起始路口ID", max_length=50)
    end_intersection_id: Optional[str] = Field(None, description="结束路口ID", max_length=50)
    length: Optional[Decimal] = Field(None, description="道路长度(米)", gt=0)
    coordinates: Optional[List[CoordinatePoint]] = Field(None, description="道路坐标点")
    speed_limit: Optional[int] = Field(None, description="限速(km/h)", gt=0, le=200)
    road_width: Optional[Decimal] = Field(None, description="道路宽度(米)", gt=0)
    lane_count: Optional[int] = Field(None, description="车道数量", ge=1)
    surface_type: Optional[str] = Field(None, description="路面类型", pattern="^(asphalt|concrete|gravel|other)$")
    status: str = Field("normal", description="道路状态", pattern="^(normal|construction|closed|maintenance)$")
    congestion_level: Decimal = Field(Decimal("0.0"), description="拥堵程度", ge=0, le=1)


class RoadCreate(RoadBase):
    """
    道路创建模式
    """
    pass


class RoadUpdate(BaseModel):
    """
    道路更新模式
    """
    name: Optional[str] = Field(None, max_length=100)
    type: Optional[str] = Field(None, pattern="^(main_road|secondary|branch)$")
    start_intersection_id: Optional[str] = Field(None, max_length=50)
    end_intersection_id: Optional[str] = Field(None, max_length=50)
    length: Optional[Decimal] = Field(None)
    coordinates: Optional[List[CoordinatePoint]] = None
    speed_limit: Optional[int] = Field(None)
    road_width: Optional[Decimal] = Field(None)
    lane_count: Optional[int] = Field(None)
    surface_type: Optional[str] = Field(None, pattern="^(asphalt|concrete|gravel|other)$")
    status: Optional[str] = Field(None, pattern="^(normal|construction|closed|maintenance)$")
    congestion_level: Optional[Decimal] = Field(None, ge=0, le=1)


class RoadInDBBase(RoadBase):
    """
    数据库中的道路基础模式
    """
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Road(RoadInDBBase):
    """
    道路模式
    """
    pass


# 车道相关模式
class LaneBase(BaseModel):
    """
    车道基础模式
    """
    id: str = Field(..., description="车道ID", max_length=50)
    road_id: str = Field(..., description="道路ID", max_length=50)
    lane_number: int = Field(..., description="车道编号", gt=0)
    direction: str = Field(..., description="行驶方向", pattern="^(forward|backward|bidirectional)$")
    lane_type: str = Field(..., description="车道类型", pattern="^(motor|bus|emergency|turning)$")
    width: Optional[Decimal] = Field(None, description="车道宽度(米)", gt=0)
    is_active: bool = Field(True, description="是否启用")


class LaneCreate(LaneBase):
    """
    车道创建模式
    """
    pass


class LaneUpdate(BaseModel):
    """
    车道更新模式
    """
    lane_number: Optional[int] = Field(None, gt=0)
    direction: Optional[str] = Field(None, pattern="^(forward|backward|bidirectional)$")
    lane_type: Optional[str] = Field(None, pattern="^(motor|bus|emergency|turning)$")
    width: Optional[Decimal] = Field(None, gt=0)
    is_active: Optional[bool] = None


class LaneInDBBase(LaneBase):
    """
    数据库中的车道基础模式
    """
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Lane(LaneInDBBase):
    """
    车道模式
    """
    pass


# 摄像头相关模式
class CameraBase(BaseModel):
    """
    摄像头基础模式
    """
    id: str = Field(..., description="摄像头ID", max_length=50)
    name: str = Field(..., description="摄像头名称", max_length=100)
    intersection_id: Optional[str] = Field(None, description="路口ID", max_length=50)
    road_id: Optional[str] = Field(None, description="道路ID", max_length=50)
    rtsp_url: Optional[str] = Field(None, description="RTSP流地址", max_length=500)
    stream_id: Optional[str] = Field(None, description="关联的视频流ID", max_length=100)
    position: Optional[Dict[str, Any]] = Field(None, description="位置信息")
    status: str = Field("offline", description="状态", pattern="^(online|offline|error)$")
    video_source_type: Optional[str] = Field("rtsp", description="视频源类型: rtsp/static/test")
    video_source_id: Optional[str] = Field(None, description="视频源ID")
    video_quality: Optional[str] = Field("720p", description="视频质量: 720p/480p")


class CameraCreate(CameraBase):
    """
    摄像头创建模式
    """
    pass


class CameraUpdate(BaseModel):
    """
    摄像头更新模式
    """
    name: Optional[str] = Field(None, max_length=100)
    intersection_id: Optional[str] = Field(None, max_length=50)
    road_id: Optional[str] = Field(None, max_length=50)
    rtsp_url: Optional[str] = Field(None, max_length=500)
    position: Optional[Dict[str, Any]] = None
    status: Optional[str] = Field(None, pattern="^(online|offline|error)$")
    video_source_type: Optional[str] = Field(None, description="视频源类型")
    video_source_id: Optional[str] = Field(None, description="视频源ID")
    video_quality: Optional[str] = Field(None, description="视频质量")


class CameraInDBBase(CameraBase):
    """
    数据库中的摄像头基础模式
    """
    last_heartbeat: Optional[datetime]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Camera(CameraInDBBase):
    """
    摄像头模式
    """
    pass


class CameraListResponse(BaseModel):
    """
    摄像头列表响应模式
    """
    total: int = Field(..., description="摄像头总数")
    cameras: List[Camera] = Field(..., description="摄像头列表")
