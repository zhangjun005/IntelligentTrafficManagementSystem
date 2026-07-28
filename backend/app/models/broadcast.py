"""
语音播报表 - 存储播报记录
"""
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.sql import func

from app.db.base import Base


class BroadcastRecord(Base):
    """语音播报记录表"""
    __tablename__ = "broadcast_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    # 位置信息
    intersection_id = Column(String(50), nullable=False, index=True)
    device_id = Column(String(50), nullable=True, index=True)

    # 播报内容
    text = Column(Text, nullable=False, comment="播报文本内容")

    # 播报参数
    volume = Column(Integer, default=80, comment="音量 0-100")
    repeat = Column(Integer, default=1, comment="重复次数")

    # 状态: pending=待发送, sent=已发送, failed=失败
    status = Column(String(20), default="pending")

    # 时间
    sent_at = Column(DateTime(timezone=True), nullable=True, comment="发送时间")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # 创建人
    created_by = Column(String(100), nullable=True, comment="创建人")

    # 关联的命令记录（走 HTTP 命令系统后用于追踪）
    command_id = Column(String(50), nullable=True, index=True, comment="关联的 device_command ID")

    # 错误信息
    error_message = Column(Text, nullable=True, comment="错误信息")

    def __repr__(self):
        return f"<BroadcastRecord(id={self.id}, intersection_id={self.intersection_id}, status={self.status})>"
