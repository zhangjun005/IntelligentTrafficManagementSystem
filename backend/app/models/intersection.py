"""
路口和道路模型
"""
from datetime import datetime
from typing import Dict, List, Optional
from uuid import uuid4

from sqlalchemy import Boolean, Column, DECIMAL, DateTime, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.db.base import Base


class Intersection(Base):
    """
    路口表
    """
    __tablename__ = "intersections"

    id = Column(String(50), primary_key=True)  # 使用字符串ID，如 "crossroad_01"
    name = Column(String(100), nullable=False)
    type = Column(String(20), nullable=False)  # crossroad, threeway
    latitude = Column(DECIMAL(10, 8))
    longitude = Column(DECIMAL(11, 8))
    status = Column(String(20), default="active")  # active, inactive, maintenance
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<Intersection(id={self.id}, name={self.name}, type={self.type})>"


class Road(Base):
    """
    道路表
    """
    __tablename__ = "roads"

    id = Column(String(50), primary_key=True)  # 使用字符串ID，如 "road_01"
    name = Column(String(100), nullable=False)
    type = Column(String(20), nullable=False)  # main_road, secondary, branch
    start_intersection_id = Column(String(50), nullable=True)
    end_intersection_id = Column(String(50), nullable=True)
    length = Column(DECIMAL(8, 2))  # 长度(米)
    coordinates = Column(JSON)  # 坐标点数组
    speed_limit = Column(Integer)
    road_width = Column(DECIMAL(5, 2))
    lane_count = Column(Integer)
    surface_type = Column(String(20))
    status = Column(String(20), default="normal")  # normal, construction, closed, maintenance
    congestion_level = Column(DECIMAL(3, 2), default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<Road(id={self.id}, name={self.name}, type={self.type})>"


class Lane(Base):
    """
    车道表
    """
    __tablename__ = "lanes"

    id = Column(String(50), primary_key=True)
    road_id = Column(String(50), nullable=False, index=True)
    lane_number = Column(Integer, nullable=False)
    direction = Column(String(20), nullable=False)  # forward, backward, bidirectional
    lane_type = Column(String(20), nullable=False)  # motor, bus, emergency, turning
    width = Column(DECIMAL(4, 2))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Lane(id={self.id}, road_id={self.road_id}, lane_number={self.lane_number})>"


class Camera(Base):
    """
    摄像头表
    """
    __tablename__ = "cameras"

    id = Column(String(50), primary_key=True)
    name = Column(String(100), nullable=False)
    intersection_id = Column(String(50), nullable=True, index=True)
    road_id = Column(String(50), nullable=True, index=True)
    rtsp_url = Column(String(500))
    position = Column(JSON)  # 位置信息
    status = Column(String(20), default="offline")  # online, offline, error
    last_heartbeat = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 视频源配置
    video_source_type = Column(String(20), default="rtsp")  # rtsp, static, test
    video_source_id = Column(String(50), nullable=True)  # static_video_id 或 RTSP URL
    video_quality = Column(String(10), default="720p")  # 720p, 480p
    stream_id = Column(String(100), nullable=True)  # 关联的视频流ID

    def __repr__(self):
        return f"<Camera(id={self.id}, name={self.name}, status={self.status})>"
