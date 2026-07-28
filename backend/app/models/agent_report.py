"""
Agent 日报表 - 存储生成的日报文件

- scope='single': 单路口日报, intersection_id 必填
- scope='all': 全路口日报, intersection_id 为 None
"""
from datetime import datetime, date
from typing import Optional

from sqlalchemy import Column, Date, DateTime, Integer, JSON, String, Text, Index
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base


class AgentReport(Base):
    """Agent 日报表"""
    __tablename__ = "agent_reports"

    id = Column(String(50), primary_key=True, index=True, comment="报告ID")
    scope = Column(String(10), nullable=False, index=True, comment="single/all")
    intersection_id = Column(String(50), nullable=True, index=True, comment="作用域路口")
    report_date = Column(Date, nullable=False, index=True, comment="报告日期")

    markdown_path = Column(String(255), nullable=False, comment="服务器落盘路径")
    html_preview = Column(Text, nullable=True, comment="简易 HTML 预览")

    summary = Column(Text, nullable=True, comment="一句话总结")
    data_points = Column(Integer, default=0, comment="数据点数")
    tool_calls = Column(JSONB().with_variant(JSON(), "sqlite"), nullable=True, comment="调用的 tool 列表")

    generated_at = Column(DateTime, default=datetime.utcnow, comment="生成时间")
    generated_by = Column(String(50), nullable=True, comment="user/big/medium/small/manual")

    __table_args__ = (
        Index("idx_agent_reports_date_desc", "report_date"),
        Index("idx_agent_reports_intersection_date", "intersection_id", "report_date"),
    )

    def __repr__(self):
        return f"<AgentReport(id={self.id}, scope={self.scope}, date={self.report_date})>"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "scope": self.scope,
            "intersection_id": self.intersection_id,
            "report_date": self.report_date.isoformat() if self.report_date else None,
            "markdown_path": self.markdown_path,
            "summary": self.summary,
            "data_points": self.data_points,
            "tool_calls": self.tool_calls,
            "generated_at": self.generated_at.isoformat() if self.generated_at else None,
            "generated_by": self.generated_by,
        }
