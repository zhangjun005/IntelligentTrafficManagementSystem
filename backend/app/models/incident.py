"""
事故/事件表 - 独立表管理
"""
from datetime import datetime
from typing import Optional, List
from uuid import uuid4

from sqlalchemy import Boolean, Column, DECIMAL, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.db.base import Base


class Incident(Base):
    """事故/事件表 - 独立表管理"""
    __tablename__ = "incidents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # 位置信息
    intersection_id = Column(String(50), nullable=False, index=True)
    road_id = Column(String(50), nullable=True, index=True)
    
    # 事故类型
    incident_type = Column(String(50), nullable=False)
    # accident(交通事故), breakdown(故障), hazard(障碍物),
    # weather(天气), emergency(紧急车辆), congestion(拥堵事件)
    
    # 严重程度
    severity = Column(String(20), default="medium")
    # critical, high, medium, low
    
    # 位置
    latitude = Column(DECIMAL(10, 8))
    longitude = Column(DECIMAL(11, 8))
    description = Column(Text)
    
    # 状态
    status = Column(String(20), default="active")
    # active, acknowledged, resolving, resolved, false_alarm
    
    # 来源
    source = Column(String(50))  # camera, sensor, manual, device, external
    
    # 时间
    start_time = Column(DateTime(timezone=True), nullable=False)
    end_time = Column(DateTime(timezone=True))
    
    # 影响评估
    impact_level = Column(Integer, default=0)  # 0-10
    estimated_duration = Column(Integer)  # 预计持续分钟数
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # 关系
    images = relationship("IncidentImage", back_populates="incident", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Incident(id={self.id}, intersection_id={self.intersection_id}, type={self.incident_type}, status={self.status})>"


class IncidentImage(Base):
    """事故图片表"""
    __tablename__ = "incident_images"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    incident_id = Column(UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # 图片信息
    file_name = Column(String(255), nullable=False, comment="原始文件名")
    file_path = Column(String(500), nullable=False, comment="文件存储路径")
    file_url = Column(String(500), nullable=True, comment="访问URL")
    file_size = Column(Integer, nullable=True, comment="文件大小(字节)")
    mime_type = Column(String(50), default="image/jpeg", comment="MIME类型")
    
    # 图片内容标识
    image_hash = Column(String(64), nullable=True, comment="图片Hash(用于去重)")
    
    # 元数据
    capture_time = Column(DateTime(timezone=True), nullable=True, comment="拍摄时间")
    camera_id = Column(String(50), nullable=True, comment="摄像头ID")
    location_lat = Column(DECIMAL(10, 8), nullable=True, comment="拍摄位置纬度")
    location_lng = Column(DECIMAL(11, 8), nullable=True, comment="拍摄位置经度")
    
    # 状态
    is_verified = Column(Boolean, default=False, comment="是否已验证")
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # 关系
    incident = relationship("Incident", back_populates="images")

    def __repr__(self):
        return f"<IncidentImage(id={self.id}, incident_id={self.incident_id}, file_name={self.file_name})>"
