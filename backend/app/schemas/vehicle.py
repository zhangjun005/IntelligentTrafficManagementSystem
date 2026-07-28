"""
车辆相关Pydantic模式
"""
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# 车辆相关模式
class VehicleBase(BaseModel):
    """
    车辆基础模式
    """
    license_plate: str = Field(..., description="车牌号", max_length=20)
    type: str = Field(..., description="车辆类型", pattern="^(car|truck|bus|motorcycle|emergency|dangerous|taxi|rideshare|private)$")
    owner_name: Optional[str] = Field(None, description="车主姓名", max_length=100)
    owner_phone: Optional[str] = Field(None, description="车主电话", max_length=20)
    is_dangerous: bool = Field(False, description="是否为危险品车辆")
    dangerous_goods_type: Optional[str] = Field(None, description="危险品类型", max_length=100)
    priority_level: int = Field(1, description="优先级", ge=1, le=10)
    registration_date: Optional[date] = Field(None, description="注册日期")


class VehicleCreate(VehicleBase):
    """
    车辆创建模式
    """
    pass


class VehicleUpdate(BaseModel):
    """
    车辆更新模式
    """
    type: Optional[str] = Field(None, pattern="^(car|truck|bus|motorcycle|emergency|dangerous|taxi|rideshare|private)$")
    owner_name: Optional[str] = Field(None, max_length=100)
    owner_phone: Optional[str] = Field(None, max_length=20)
    is_dangerous: Optional[bool] = None
    dangerous_goods_type: Optional[str] = Field(None, max_length=100)
    priority_level: Optional[int] = Field(None, ge=1, le=10)
    registration_date: Optional[date] = None


class VehicleInDBBase(VehicleBase):
    """
    数据库中的车辆基础模式
    """
    id: str
    last_seen: Optional[datetime]
    violation_count: int
    created_at: datetime
    passage_count: int = 0  # 通行记录数量

    model_config = ConfigDict(from_attributes=True)

    @field_validator('id', mode='before')
    @classmethod
    def parse_uuid(cls, v):
        if isinstance(v, UUID):
            return str(v)
        return v


class Vehicle(VehicleInDBBase):
    """
    车辆模式
    """
    pass


# 车流数据相关模式
class TrafficFlowDataBase(BaseModel):
    """
    车流数据基础模式
    """
    timestamp: datetime = Field(..., description="时间戳")
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    camera_id: str = Field(..., description="摄像头ID", max_length=50)
    detection_data: Dict[str, Any] = Field(..., description="检测数据")
    detection_metadata: Optional[Dict[str, Any]] = Field(None, description="元数据")


class TrafficFlowDataCreate(TrafficFlowDataBase):
    """
    车流数据创建模式
    """
    pass


class TrafficFlowDataInDBBase(TrafficFlowDataBase):
    """
    数据库中的车流数据基础模式
    """
    id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator('timestamp', mode='before')
    @classmethod
    def convert_timestamp_to_beijing(cls, v):
        """将时间戳转换为北京时间"""
        if v is None:
            return v
        from datetime import datetime, timezone, timedelta
        if isinstance(v, str):
            v = datetime.fromisoformat(v.replace('Z', '+00:00'))
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        beijing_tz = timezone(timedelta(hours=8))
        return v.astimezone(beijing_tz)


class TrafficFlowData(TrafficFlowDataInDBBase):
    """
    车流数据模式
    """
    pass


# 车辆通行记录相关模式
class VehiclePassageBase(BaseModel):
    """
    车辆通行记录基础模式
    """
    vehicle_id: UUID = Field(..., description="车辆ID")
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    camera_id: str = Field(..., description="摄像头ID", max_length=50)
    timestamp: datetime = Field(..., description="时间戳")
    direction: Optional[str] = Field(None, description="行驶方向")
    speed: Optional[int] = Field(None, description="速度(km/h)", ge=0)
    confidence: int = Field(..., description="置信度", ge=0, le=100)
    # 车辆跟踪相关字段
    track_id: Optional[str] = Field(None, description="跟踪批次ID", max_length=50)
    sequence: Optional[int] = Field(None, description="轨迹顺序")
    road_id: Optional[str] = Field(None, description="道路段ID", max_length=50)
    prev_intersection_id: Optional[str] = Field(None, description="上一个路口ID", max_length=50)
    next_intersection_id: Optional[str] = Field(None, description="下一个路口ID", max_length=50)


class VehiclePassageCreate(VehiclePassageBase):
    """
    车辆通行记录创建模式
    """
    pass


class VehiclePassageInDBBase(VehiclePassageBase):
    """
    数据库中的车辆通行记录基础模式
    """
    id: UUID

    model_config = ConfigDict(from_attributes=True)


class VehiclePassage(VehiclePassageInDBBase):
    """
    车辆通行记录模式
    """
    pass


# 车辆轨迹相关模式
class VehicleTrack(BaseModel):
    """
    车辆轨迹模式 - 表示一次完整的出行
    """
    track_id: str = Field(..., description="轨迹ID")
    vehicle_id: str = Field(..., description="车辆ID")
    license_plate: str = Field(..., description="车牌号")
    start_time: datetime = Field(..., description="出行开始时间")
    end_time: Optional[datetime] = Field(None, description="出行结束时间")
    start_intersection_id: Optional[str] = Field(None, description="起点路口")
    end_intersection_id: Optional[str] = Field(None, description="终点路口")
    total_distance: Optional[float] = Field(None, description="总行程(米)")
    total_duration: Optional[int] = Field(None, description="总耗时(秒)")
    point_count: int = Field(..., description="轨迹点数")


class VehicleTrackPoint(BaseModel):
    """
    轨迹点模式
    """
    sequence: int = Field(..., description="顺序号")
    intersection_id: str = Field(..., description="路口ID")
    intersection_name: Optional[str] = Field(None, description="路口名称")
    road_id: Optional[str] = Field(None, description="道路ID")
    road_name: Optional[str] = Field(None, description="道路名称")
    timestamp: datetime = Field(..., description="经过时间")
    speed: Optional[int] = Field(None, description="速度(km/h)")
    direction: Optional[str] = Field(None, description="行驶方向")
    travel_time_from_prev: Optional[int] = Field(None, description="与上一节点的耗时(秒)")
    distance_from_prev: Optional[float] = Field(None, description="与上一节点的距离(米)")


class VehicleTrackResponse(BaseModel):
    """
    车辆轨迹响应模式
    """
    track: VehicleTrack
    points: List[VehicleTrackPoint]


class VehicleTrackListResponse(BaseModel):
    """
    车辆轨迹列表响应
    """
    vehicle_id: str
    license_plate: str
    tracks: List[VehicleTrack]


# 批量操作相关模式
class BulkVehicleCreate(BaseModel):
    """
    批量创建车辆模式
    """
    vehicles: list[VehicleCreate] = Field(..., description="车辆列表", min_length=1, max_length=1000)


class BulkTrafficFlowDataCreate(BaseModel):
    """
    批量创建车流数据模式
    """
    flow_data: list[TrafficFlowDataCreate] = Field(..., description="车流数据列表", min_length=1, max_length=1000)


# 统计相关模式
class VehicleStatistics(BaseModel):
    """
    车辆统计模式
    """
    total_vehicles: int = Field(..., description="总车辆数")
    vehicles_by_type: Dict[str, int] = Field(..., description="按类型统计")
    dangerous_vehicles: int = Field(..., description="危险品车辆数")
    recent_passages: int = Field(..., description="最近通行记录数")
    violation_total: int = Field(0, description="违章总数")


class VehicleListResponse(BaseModel):
    """
    车辆列表响应模式（带分页）
    """
    items: List["Vehicle"] = Field(default_factory=list, description="车辆列表")
    total: int = Field(0, description="总数")
    page: int = Field(1, description="当前页")
    page_size: int = Field(20, description="每页数量")
    pages: int = Field(0, description="总页数")


class TrafficStatistics(BaseModel):
    """
    交通统计模式
    """
    intersection_id: str = Field(..., description="路口ID")
    statistics_date: date = Field(..., description="统计日期", alias="date")
    hour: int = Field(..., description="小时", ge=0, le=23)
    avg_flow: float = Field(..., description="平均车流量")
    peak_flow: float = Field(..., description="峰值车流量")
    min_flow: float = Field(..., description="最小车流量")
    congestion_hours: float = Field(..., description="拥堵时长(小时)")

    model_config = ConfigDict(validate_assignment=True)
