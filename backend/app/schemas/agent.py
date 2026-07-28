"""
Agent 智能决策系统 Pydantic 模型
基于 ReAct (Reasoning + Acting) 推理框架
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class ActionType(str, Enum):
    """可执行的行动类型"""
    GET_TRAFFIC_STATUS = "get_traffic_status"
    GET_HISTORICAL_FLOW = "get_historical_flow"
    GET_INCIDENT_LIST = "get_incident_list"
    ANALYZE_INCIDENT_IMPACT = "analyze_incident_impact"
    SUGGEST_SIGNAL_TIMING = "suggest_signal_timing"
    GENERATE_REPORT = "generate_report"
    COMPARE_INTERSECTIONS = "compare_intersections"
    GET_CONGESTION_RANKING = "get_congestion_ranking"
    GET_EMERGENCY_VEHICLES = "get_emergency_vehicles"
    GET_TRAFFIC_FORECAST = "get_traffic_forecast"
    FINAL_ANSWER = "final_answer"


class ReasoningStep(BaseModel):
    """推理步骤"""
    step: int = Field(..., description="步骤序号", ge=1)
    thought: str = Field(..., description="思考过程")
    action: Optional[str] = Field(None, description="执行的工具名称")
    args: Optional[Dict[str, Any]] = Field(None, description="工具参数")
    observation: Optional[str] = Field(None, description="观察结果")
    status: str = Field("pending", description="状态: pending/completed/failed")


class AgentQueryRequest(BaseModel):
    """Agent 查询请求"""
    query: str = Field(..., description="用户的自然语言查询", min_length=1)
    session_id: Optional[str] = Field(None, description="会话ID（可选，不传则创建新会话）")
    show_reasoning: bool = Field(True, description="是否返回完整推理过程")
    max_steps: int = Field(10, description="最大推理步数", ge=1, le=20)
    intersection_id: Optional[str] = Field(None, description="指定路口ID（可选）")


class OptionItem(BaseModel):
    """响应选项"""
    id: str = Field(..., description="选项ID")
    label: str = Field(..., description="选项标签")
    description: str = Field(..., description="选项描述")
    action: str = Field(..., description="操作类型: query/navigate/analyze/execute")
    value: str = Field(..., description="选项值")
    icon: Optional[str] = Field(None, description="图标名称")
    priority: int = Field(0, description="优先级，数字越大越靠前")


class AgentQueryResponse(BaseModel):
    """Agent 查询响应"""
    answer: str = Field(..., description="最终答案")
    session_id: str = Field(..., description="会话ID")
    confidence: float = Field(..., description="置信度", ge=0.0, le=1.0)
    reasoning_steps: List[ReasoningStep] = Field(default_factory=list, description="推理步骤列表")
    sources: Optional[List[str]] = Field(None, description="数据来源")
    tools_used: Optional[List[str]] = Field(None, description="使用的工具列表")
    duration_ms: Optional[int] = Field(None, description="执行耗时（毫秒）")
    options: Optional[List[OptionItem]] = Field(None, description="建议的操作选项")
    data_summary: Optional[Dict[str, Any]] = Field(None, description="关键数据摘要（用于图表展示）")


class AgentStreamEvent(BaseModel):
    """Agent 流式事件"""
    event_type: str = Field(..., description="事件类型: thought/action/observation/answer/error")
    step: Optional[int] = Field(None, description="步骤序号")
    content: str = Field(..., description="事件内容")
    is_final: bool = Field(False, description="是否为最终结果")


class SessionInitRequest(BaseModel):
    """会话初始化请求"""
    intersection_id: Optional[str] = Field(None, description="预选的路口ID")
    context: Optional[Dict[str, Any]] = Field(None, description="初始上下文")


class SessionInitResponse(BaseModel):
    """会话初始化响应"""
    session_id: str = Field(..., description="会话ID")
    created_at: datetime = Field(..., description="创建时间")
    tools_count: int = Field(..., description="可用工具数量")
    welcome_message: str = Field(..., description="欢迎消息")


class SessionEndRequest(BaseModel):
    """会话结束请求"""
    session_id: str = Field(..., description="要结束的会话ID")
    save_memory: bool = Field(True, description="是否保存会话记忆")


class SessionEndResponse(BaseModel):
    """会话结束响应"""
    session_id: str = Field(..., description="会话ID")
    saved: bool = Field(..., description="是否已保存")
    memory_summary: Optional[str] = Field(None, description="记忆摘要")


class ReasoningHistoryResponse(BaseModel):
    """推理历史响应"""
    session_id: str = Field(..., description="会话ID")
    steps: List[ReasoningStep] = Field(..., description="推理步骤列表")
    total_steps: int = Field(..., description="总步骤数")


class ToolDefinition(BaseModel):
    """工具定义"""
    name: str = Field(..., description="工具名称")
    description: str = Field(..., description="工具描述")
    parameters: Dict[str, Any] = Field(..., description="参数定义")
    category: str = Field(..., description="工具分类: query/analyze/execute/report")


class ToolsListResponse(BaseModel):
    """可用工具列表响应"""
    tools: List[ToolDefinition] = Field(..., description="工具列表")
    total: int = Field(..., description="工具总数")


class AgentSettingsResponse(BaseModel):
    """Agent 配置响应"""
    enabled: bool = Field(..., description="Agent 功能是否启用")
    model: Optional[str] = Field(None, description="当前使用的模型")
    max_steps: int = Field(..., description="最大推理步数")
    capabilities: List[str] = Field(..., description="支持的功能列表")
    features: Dict[str, bool] = Field(..., description="功能开关")
