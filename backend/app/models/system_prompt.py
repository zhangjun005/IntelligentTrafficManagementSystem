"""
系统 Prompt 配置表 - 大中小巡检的 prompt 模板

后台可改，无需发版。改完下次调度即生效。
"""
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, JSON, String, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base


class SystemPrompt(Base):
    """
    系统 Prompt 配置表

    - prompt_key: 'big'/'medium'/'small'/'manual'
    - enabled_tools: None = 全部 tool 允许; list = 仅允许指定 tool
    """
    __tablename__ = "system_prompts"

    id = Column(String(50), primary_key=True)
    prompt_key = Column(String(50), unique=True, nullable=False, index=True, comment="big/medium/small/manual")
    name = Column(String(100), nullable=False, comment="显示名")
    content = Column(Text, nullable=False, comment="Prompt 内容（支持 {query} 占位）")
    enabled_tools = Column(JSONB().with_variant(JSON(), "sqlite"), nullable=True, comment="允许的 tool 列表；null=全部")
    enabled = Column(Boolean, default=True, comment="是否启用")

    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")

    def __repr__(self):
        return f"<SystemPrompt(key={self.prompt_key}, enabled={self.enabled})>"
