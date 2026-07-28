"""
紧急车辆记录表 - 独立表管理
"""
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.db.base import Base


class EmergencyVehicle(Base):
    """紧急车辆记录表 - 独立表管理"""
    __tablename__ = "emergency_vehicles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # 车辆信息
    vehicle_id = Column(String(50))  # 车牌或设备ID
    vehicle_type = Column(String(30))  # ambulance, fire_truck, police
    plate_number = Column(String(20))
    
    # 位置信息
    intersection_id = Column(String(50), nullable=False, index=True)
    road_id = Column(String(50), nullable=True)
    direction = Column(String(20))  # 来向方向
    
    # 优先级
    priority_level = Column(Integer, default=5)  # 1-10
    
    # 状态
    status = Column(String(20), default="approaching")
    # approaching(接近中), at_intersection(已到达), passed(已通过), cancelled
    
    # 预计到达时间 (秒)
    eta_seconds = Column(Integer)
    
    # 对信号的影响
    require_green_corridor = Column(Boolean, default=True)  # 是否需要绿波通道
    
    # 时间
    detected_at = Column(DateTime(timezone=True), nullable=False)
    cleared_at = Column(DateTime(timezone=True))
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<EmergencyVehicle(id={self.id}, intersection_id={self.intersection_id}, type={self.vehicle_type}, status={self.status})>"
