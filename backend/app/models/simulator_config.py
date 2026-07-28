"""
模拟器配置模型
"""
from datetime import datetime
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, JSON, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.db.base import Base


class SimulatorConfig(Base):
    """
    模拟器配置表
    用于存储每个模拟路口的配置参数
    """
    __tablename__ = "simulator_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    intersection_id = Column(String(50), nullable=False, unique=True, index=True)
    camera_id = Column(String(50), nullable=False, unique=True, index=True)
    name = Column(String(100), nullable=False)

    # 流量配置
    base_flow = Column(Integer, default=100, comment="基准流量 (辆/小时)")
    flow_variance = Column(Float, default=0.2, comment="流量波动比例 (±20%)")

    # 高峰配置
    peak_multiplier = Column(Float, default=3.0, comment="高峰流量倍数")
    peak_hours = Column(JSON, default=[7, 8, 17, 18], comment="高峰时段列表 [7, 8, 17, 18]")

    # 速度配置
    base_speed = Column(Integer, default=45, comment="基准速度 (km/h)")
    speed_variance = Column(Integer, default=15, comment="速度波动范围 (±15 km/h)")

    # 状态控制
    is_active = Column(Boolean, default=False, comment="是否激活")
    last_run = Column(DateTime(timezone=True), nullable=True, comment="上次运行时间")

    # 元数据
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<SimulatorConfig(intersection_id={self.intersection_id}, is_active={self.is_active})>"


class SimulatorStatus(Base):
    """
    模拟器全局状态表
    用于跟踪模拟器的整体运行状态
    """
    __tablename__ = "simulator_status"

    id = Column(String(50), primary_key=True, default="global_status")
    is_running = Column(Boolean, default=False, comment="模拟器是否运行中")
    interval_seconds = Column(Integer, default=300, comment="执行间隔 (秒)")
    last_execution = Column(DateTime(timezone=True), nullable=True, comment="上次执行时间")
    total_executions = Column(Integer, default=0, comment="总执行次数")
    total_data_points = Column(Integer, default=0, comment="总生成数据点数")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<SimulatorStatus(is_running={self.is_running}, executions={self.total_executions})>"
