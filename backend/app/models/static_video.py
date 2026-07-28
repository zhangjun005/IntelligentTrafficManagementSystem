"""
静态视频数据模型

用于存储用户上传的静态视频文件信息，支持与 RTSP 流自由切换播放。
"""
from datetime import datetime
from typing import Optional
from sqlalchemy import Column, String, Integer, DateTime, Float, Text
from sqlalchemy.orm import relationship

from app.db.base import Base


class StaticVideo(Base):
    """
    静态视频文件表

    存储用户上传的视频文件信息，供演示模式或 RTSP 流不可用时播放。
    """
    __tablename__ = "static_videos"

    id = Column(String(50), primary_key=True, index=True, comment="视频唯一ID")
    name = Column(String(255), nullable=False, comment="视频显示名称")
    filename = Column(String(255), nullable=False, comment="原始文件名")
    file_path = Column(String(500), nullable=False, unique=True, comment="服务器存储路径")
    file_size = Column(Integer, nullable=False, comment="文件大小(字节)")

    # 视频元数据
    duration = Column(Float, nullable=True, comment="视频时长(秒)")
    width = Column(Integer, nullable=True, comment="视频宽度(像素)")
    height = Column(Integer, nullable=True, comment="视频高度(像素)")
    fps = Column(Float, nullable=True, comment="帧率")
    codec = Column(String(50), nullable=True, comment="视频编码")

    # 状态
    status = Column(String(20), default="ready", comment="状态: ready/encoding/error")
    error_message = Column(Text, nullable=True, comment="错误信息")

    # 统计
    play_count = Column(Integer, default=0, comment="播放次数")

    # 标签/分类
    tags = Column(String(500), nullable=True, comment="标签，逗号分隔")
    description = Column(Text, nullable=True, comment="视频描述")

    # 时间戳
    created_at = Column(DateTime, default=datetime.now, comment="上传时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    def __repr__(self):
        return f"<StaticVideo(id={self.id}, name={self.name}, status={self.status})>"
