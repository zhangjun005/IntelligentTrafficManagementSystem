"""
车辆和车流数据模型
"""
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.db.base import Base


class Vehicle(Base):
    """
    车辆表
    """
    __tablename__ = "vehicles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    license_plate = Column(String(20), unique=True, nullable=False, index=True)
    type = Column(String(20), nullable=False)  # car, truck, bus, motorcycle, emergency, dangerous
    owner_name = Column(String(100))
    owner_phone = Column(String(20))
    is_dangerous = Column(Boolean, default=False)
    dangerous_goods_type = Column(String(100))
    priority_level = Column(Integer, default=1)  # 1-10, 越高优先级越大
    registration_date = Column(Date)
    last_seen = Column(DateTime(timezone=True))
    violation_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Vehicle(id={self.id}, license_plate={self.license_plate}, type={self.type})>"


class TrafficFlowData(Base):
    """
    车流数据表
    """
    __tablename__ = "traffic_flow_data"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    intersection_id = Column(String(50), nullable=False, index=True)
    camera_id = Column(String(50), nullable=False, index=True)
    detection_data = Column(JSON, nullable=False)  # 检测数据
    detection_metadata = Column(JSON)  # 元数据
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<TrafficFlowData(id={self.id}, intersection_id={self.intersection_id}, timestamp={self.timestamp})>"


class VehiclePassage(Base):
    """
    车辆通行记录表
    """
    __tablename__ = "vehicle_passages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    vehicle_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    intersection_id = Column(String(50), nullable=False, index=True)
    camera_id = Column(String(50), nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    direction = Column(String(20))
    speed = Column(Integer)  # km/h
    confidence = Column(Integer)  # 0-100

    # 车辆跟踪相关字段
    track_id = Column(String(50), nullable=True, index=True)  # 跟踪批次ID，一次出行为一个track
    sequence = Column(Integer, nullable=True)  # 在轨迹中的顺序
    road_id = Column(String(50), nullable=True)  # 当前道路段
    prev_intersection_id = Column(String(50), nullable=True)  # 上一个路口
    next_intersection_id = Column(String(50), nullable=True)  # 下一个路口

    # 车牌抓拍图（可选；通过 plate_images 表关联；不与 incident_images 共享）
    image_id = Column(UUID(as_uuid=True), ForeignKey("plate_images.id", ondelete="SET NULL"), nullable=True)
    image_url = Column(String(500), nullable=True)

    def __repr__(self):
        return f"<VehiclePassage(id={self.id}, vehicle_id={self.vehicle_id}, timestamp={self.timestamp})>"


class PlateImage(Base):
    """
    车牌抓拍图片
    - 与 LicensePlateRecord 强绑定（多条车牌记录下的图都归集到 record_id）
    - 与 VehiclePassage 弱绑定（同一过车事件的图；冗余便于查询）
    - 不与 incident_images 共享
    """
    __tablename__ = "plate_images"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    record_id = Column(
        String(50),
        ForeignKey("license_plate_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="关联的 LicensePlateRecord.id (SHA1 str(40))",
    )
    passage_id = Column(
        UUID(as_uuid=True),
        ForeignKey("vehicle_passages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_url = Column(String(500), nullable=True)
    file_size = Column(Integer, nullable=True)
    mime_type = Column(String(50), default="image/jpeg")

    image_hash = Column(String(64), nullable=True, index=True)

    capture_time = Column(DateTime(timezone=True), nullable=True)
    camera_id = Column(String(50), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<PlateImage(id={self.id}, record_id={self.record_id})>"
