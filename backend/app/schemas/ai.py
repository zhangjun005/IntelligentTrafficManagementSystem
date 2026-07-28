"""
AI 智能决策系统 Pydantic 模型
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime


class AIQueryRequest(BaseModel):
    """自然语言查询请求"""
    query: str = Field(..., description="用户的自然语言查询", min_length=1)
    intersection_id: Optional[str] = Field(None, description="指定路口ID（可选）")


class AIQueryResponse(BaseModel):
    """查询响应"""
    answer: str = Field(..., description="LLM 生成的回答")
    sources: Optional[List[str]] = Field(None, description="数据来源")
    usage: Optional[dict] = Field(None, description="Token 使用量")


class AIReportRequest(BaseModel):
    """报告生成请求"""
    report_type: Literal["daily", "weekly", "monthly"] = Field(
        ..., description="报告类型: daily(日报) / weekly(周报) / monthly(月报)"
    )
    intersection_id: Optional[str] = Field(None, description="指定路口ID（可选）")
    start_date: Optional[str] = Field(None, description="开始日期 YYYY-MM-DD")
    end_date: Optional[str] = Field(None, description="结束日期 YYYY-MM-DD")
    include_forecast: bool = Field(True, description="是否包含预测数据")


class AIReportResponse(BaseModel):
    """报告响应"""
    report: str = Field(..., description="生成的报告内容（Markdown 格式）")
    report_type: str = Field(..., description="报告类型")
    period: str = Field(..., description="报告时间段")
    summary: Optional[dict] = Field(None, description="报告摘要数据")


class AISettingsResponse(BaseModel):
    """AI 配置查询响应"""
    enabled: bool = Field(..., description="LLM 功能是否启用")
    model: Optional[str] = Field(None, description="当前使用的模型")
    capabilities: List[str] = Field(..., description="支持的功能列表")


class AISpeechRequest(BaseModel):
    """语音合成请求"""
    text: str = Field(..., min_length=1, max_length=1000, description="需要播报的文本")


class AIVoiceSettingsResponse(BaseModel):
    """语音能力状态"""
    recognition: str
    tts_enabled: bool
    voice: Optional[str] = None
