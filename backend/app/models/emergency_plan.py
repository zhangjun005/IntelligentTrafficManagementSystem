"""
应急预案管理 - 交通应急预案表
"""
from datetime import datetime
from typing import Optional, List
from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.db.base import Base


class EmergencyPlan(Base):
    """应急预案表"""
    __tablename__ = "emergency_plans"

    id = Column(String(50), primary_key=True, default=lambda: f"plan_{uuid4().hex[:12]}")
    
    # 预案基本信息
    name = Column(String(100), nullable=False, comment="预案名称")
    code = Column(String(50), unique=True, nullable=False, comment="预案编码")
    description = Column(Text, comment="预案描述")
    
    # 预案类型
    plan_type = Column(String(50), nullable=False, index=True)
    # congestion_relief(拥堵疏导), accident_response(事故响应),
    # weather_emergency(恶劣天气), large_event(大型活动),
    # emergency_evacuation(紧急疏散), green_corridor(绿波通道)
    
    # 严重程度级别
    severity_level = Column(String(20), default="medium")
    # critical, high, medium, low
    
    # 适用条件
    trigger_conditions = Column(JSON, comment="触发条件配置")
    # 示例: {"congestion_level_min": 0.7, "incident_types": ["accident"]}
    
    # 预案执行配置
    actions = Column(JSON, nullable=False, comment="执行动作列表")
    # 示例: [{"type": "adjust_signal", "params": {...}}, {"type": "send_broadcast"}]
    
    # 涉及路口列表
    intersection_ids = Column(JSON, comment="涉及的路口ID列表")
    
    # 优先级
    priority = Column(Integer, default=50)
    
    # 状态
    is_active = Column(Boolean, default=True, comment="是否启用")
    is_auto_trigger = Column(Boolean, default=False, comment="是否支持自动触发")
    
    # 生效时间
    effective_hours = Column(JSON, comment="生效时段配置")
    # 示例: {"weekdays": "07:00-22:00", "weekends": "09:00-20:00"}
    
    # 启用时间
    activated_at = Column(DateTime(timezone=True), comment="最近一次启用时间")
    activation_count = Column(Integer, default=0, comment="累计启用次数")
    
    # 元数据
    created_by = Column(String(50), comment="创建人")
    updated_by = Column(String(50), comment="更新人")
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    def __repr__(self):
        return f"<EmergencyPlan(id={self.id}, name={self.name}, type={self.plan_type}, active={self.is_active})>"


class PlanActivationLog(Base):
    """预案激活日志表"""
    __tablename__ = "plan_activation_logs"

    id = Column(String(50), primary_key=True, default=lambda: f"log_{uuid4().hex[:12]}")
    
    # 关联预案
    plan_id = Column(String(50), nullable=False, index=True)
    plan_name = Column(String(100), nullable=False)
    
    # 触发信息
    trigger_type = Column(String(30), nullable=False)
    # manual(手动), auto(自动), agent(Agent触发)
    
    trigger_source = Column(String(100), comment="触发来源/操作人")
    
    # 触发条件
    trigger_reason = Column(Text, comment="触发原因")
    context_data = Column(JSON, comment="触发时的上下文数据")
    
    # 执行状态
    status = Column(String(20), default="pending")
    # pending, executing, completed, cancelled, failed
    
    # 执行结果
    executed_actions = Column(JSON, comment="已执行的动作列表")
    result_summary = Column(Text, comment="执行结果摘要")
    
    # 时间
    started_at = Column(DateTime(timezone=True), nullable=False)
    ended_at = Column(DateTime(timezone=True))
    duration_seconds = Column(Integer, comment="执行耗时(秒)")

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<PlanActivationLog(id={self.id}, plan_id={self.plan_id}, status={self.status})>"
