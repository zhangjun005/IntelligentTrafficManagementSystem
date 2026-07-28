"""
路口数据来源管理表
用于区分哪些路口是真实数据，哪些是模拟数据
"""
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy.sql import func

from app.db.base import Base


class IntersectionDataSource(Base):
    """
    路口数据来源配置表

    使用说明：
    - 每个路口在此表中最多有一条记录
    - data_source_type = 'real' 表示真实路口（开发板数据）
    - data_source_type = 'simulation' 表示模拟路口（模拟器数据）
    """
    __tablename__ = "intersection_data_sources"

    # 主键关联到 intersections 表（一对一关系）
    intersection_id = Column(
        String(50),
        ForeignKey("intersections.id", ondelete="CASCADE"),
        primary_key=True
    )

    # 数据来源类型
    data_source_type = Column(
        String(20),
        nullable=False,
        default="simulation",
        comment="'real' 真实路口(开发板) | 'simulation' 模拟路口"
    )

    # 关联的设备ID（真实路口才有）
    device_id = Column(
        String(50),
        nullable=True,
        comment="绑定的摄像头/设备ID"
    )

    # 备注
    notes = Column(Text, nullable=True)

    # 状态
    is_active = Column(Boolean, default=True)

    # 时间戳
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<IntersectionDataSource(intersection={self.intersection_id}, type={self.data_source_type})>"
