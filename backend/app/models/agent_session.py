"""
Agent 会话表 - 记录用户触发和自主触发的 Agent 会话
支持手动触发 / 自动触发（big/medium/small）/ 系统触发
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text, Index
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base


class AgentSession(Base):
    """
    Agent 会话表

    - 用户手动触发: trigger_type='user', user_query 填用户消息
    - 自动调度触发: trigger_type='big'/'medium'/'small', auto_prompt 填 prompt 模板
    - 系统触发: trigger_type='system'
    """
    __tablename__ = "agent_sessions"

    id = Column(String(50), primary_key=True, index=True, comment="会话ID")
    trigger_type = Column(String(20), nullable=False, index=True, comment="user/big/medium/small/system/manual")
    priority = Column(Integer, default=5, comment="1=user, 2=big, 3=medium, 4=small")

    intersection_id = Column(String(50), nullable=True, index=True, comment="作用域路口")
    user_query = Column(Text, nullable=True, comment="用户原始查询")
    auto_prompt = Column(Text, nullable=True, comment="系统自动 prompt")

    status = Column(String(20), default="running", index=True, comment="running/done/failed")
    started_at = Column(DateTime, default=datetime.utcnow, index=True, comment="开始时间")
    finished_at = Column(DateTime, nullable=True, comment="结束时间")
    duration_ms = Column(Integer, nullable=True, comment="耗时毫秒")

    steps_total = Column(Integer, default=0, comment="ReAct 步数")
    tokens_used = Column(Integer, default=0, comment="LLM token 总数")

    summary = Column(Text, nullable=True, comment="简报（自主触发用，1-2 句话）")
    error_message = Column(Text, nullable=True, comment="错误信息")
    session_metadata = Column(JSONB().with_variant(JSON(), "sqlite"), nullable=True, comment="元数据 {tools_called: [...]}")

    __table_args__ = (
        Index("idx_agent_sessions_started_desc", "started_at"),
        Index("idx_agent_sessions_trigger_started", "trigger_type", "started_at"),
    )

    def __repr__(self):
        return f"<AgentSession(id={self.id}, type={self.trigger_type}, status={self.status})>"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trigger_type": self.trigger_type,
            "priority": self.priority,
            "intersection_id": self.intersection_id,
            "user_query": self.user_query,
            "auto_prompt": self.auto_prompt,
            "status": self.status,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "duration_ms": self.duration_ms,
            "steps_total": self.steps_total,
            "tokens_used": self.tokens_used,
            "summary": self.summary,
            "error_message": self.error_message,
            "session_metadata": self.session_metadata,
        }
