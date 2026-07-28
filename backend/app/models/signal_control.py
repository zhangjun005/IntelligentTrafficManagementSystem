"""
信号控制相关模型

注意：后端只管理业务层面的路口ID和道路ID，
具体的 STM32 映射 (junction + road) 由开发板根据配置表自行转换。
"""
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, DECIMAL, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.db.base import Base


class SignalCommand(Base):
    """
    信号控制指令记录表 - 仅用于日志/追溯
    
    注意：后端只管理业务层面的路口ID和道路ID，
    具体的 STM32 映射 (junction + road) 由开发板根据配置表自行转换。
    """
    __tablename__ = "signal_commands"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # 目标位置 (业务层面标识)
    intersection_id = Column(String(50), nullable=False, index=True)
    road_id = Column(Integer, nullable=False, index=True)  # 方向枚举 0-3 (开发板内部约定)

    # 调整信号 (后端只下发这个，STM32映射由开发板处理)
    adjust_signal = Column(Integer, default=0)  # 0=保持 1=延长绿灯 2=强制红灯 3=强制绿灯 4=强制黄灯 5=黄闪 6=全红 7=关灯
    congestion_reason = Column(String(100))  # prediction, incident, emergency, manual
    
    # 指令信息
    command_type = Column(String(30))  # extend_green, hold_red, release
    priority = Column(Integer, default=5)  # 1-10
    
    # 来源
    source = Column(String(50))  # auto_prediction, incident_response, 
                                  # emergency_vehicle, manual_override
    
    # 发送状态
    status = Column(String(20), default="pending")
    # pending, sent, delivered, failed, timeout, cancelled
    
    # 有效期 (信号持续时间)
    valid_from = Column(DateTime(timezone=True), nullable=False)
    valid_until = Column(DateTime(timezone=True))
    
    # 时间戳
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    sent_at = Column(DateTime(timezone=True))
    executed_at = Column(DateTime(timezone=True))

    def __repr__(self):
        return f"<SignalCommand(id={self.id}, intersection_id={self.intersection_id}, road_id={self.road_id}, adjust_signal={self.adjust_signal})>"


class SignalControlConfig(Base):
    """
    信号控制配置表
    
    此配置表主要用于开关控制和阈值配置，
    具体STM32映射关系由开发板固件管理。
    """
    __tablename__ = "signal_control_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # 关联路口
    intersection_id = Column(String(50), nullable=False, unique=True)
    
    # 控制模式开关
    control_mode = Column(String(30), default="auto")
    # auto, manual, flash, off
    
    # 各功能开关
    enable_prediction_adjustment = Column(Boolean, default=True)
    enable_incident_response = Column(Boolean, default=True)
    enable_emergency_priority = Column(Boolean, default=True)
    
    # 响应阈值
    congestion_threshold = Column(DECIMAL(3, 2), default=0.6)  # 拥堵判定阈值
    prediction_confidence_threshold = Column(DECIMAL(3, 2), default=0.7)  # 预测置信度阈值
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    def __repr__(self):
        return f"<SignalControlConfig(intersection_id={self.intersection_id}, control_mode={self.control_mode})>"
