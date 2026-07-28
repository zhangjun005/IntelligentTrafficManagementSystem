"""
Agent 状态模式定义
采用 Pydantic + TypedDict 混合模式，兼顾类型安全和灵活性

核心概念：
- TypedDict: 用于定义状态结构，在LangGraph风格的状态机中使用
- Pydantic: 用于API验证、工具参数、消息格式
- Reducer: 定义状态更新逻辑，确保不可变性
"""

from typing import Annotated, Literal, Optional, Any, List, Dict, Union
try:
    from typing import TypedDict
except ImportError:
    from typing_extensions import TypedDict

from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime
from enum import Enum
import json


# ============ Enum 定义 ============

class ReasoningStatus(str, Enum):
    """推理状态"""
    IDLE = "idle"
    PENDING = "pending"
    RUNNING = "running"
    WAITING_TOOL = "waiting_tool"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CIRCUIT_BROKEN = "circuit_broken"


class StepStatus(str, Enum):
    """推理步骤状态"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class ToolCategory(str, Enum):
    """工具分类"""
    QUERY = "query"               # 查询类
    ANALYZE = "analyze"          # 分析类
    EXECUTE = "execute"          # 执行类
    NAVIGATION = "navigation"     # 导航类
    SYSTEM = "system"             # 系统类


class ActionType(str, Enum):
    """行动类型"""
    TOOL_CALL = "tool_call"
    FINAL_ANSWER = "final_answer"
    ASK_CLARIFICATION = "ask_clarification"
    TRANSFER = "transfer"


# ============ TypedDict 定义（用于状态机）============

class ReasoningStepDict(TypedDict, total=False):
    """推理步骤 - TypedDict版本"""
    step: int
    thought: str
    action_type: Optional[str]
    tool_name: Optional[str]
    args: Optional[Dict[str, Any]]
    observation: Optional[str]
    status: StepStatus
    started_at: Optional[str]
    completed_at: Optional[str]
    duration_ms: Optional[int]
    error: Optional[str]


class ToolCallDict(TypedDict, total=False):
    """工具调用记录"""
    tool_name: str
    arguments: Dict[str, Any]
    call_id: str
    started_at: str
    completed_at: Optional[str]
    duration_ms: Optional[int]
    success: bool
    result: Optional[Any]
    error: Optional[str]


class ContextItemDict(TypedDict, total=False):
    """上下文项"""
    tool_name: str
    observation: str
    timestamp: str


class AgentStateDict(TypedDict, total=False):
    """
    Agent 主状态 - TypedDict版本

    这是Agent的核心状态结构，贯穿整个推理过程
    """
    # 标识
    session_id: str
    trace_id: str

    # 用户输入
    user_query: str
    intersection_id: Optional[str]

    # 推理状态
    reasoning_status: ReasoningStatus
    reasoning_steps: List[ReasoningStepDict]
    current_step: int
    max_steps: int

    # 上下文（工具调用结果）
    context: List[ContextItemDict]

    # 工作记忆（最近的关键发现）
    working_memory: List[str]

    # LLM配置
    model: str
    temperature: float
    max_tokens: int

    # 执行信息
    started_at: Optional[str]
    ended_at: Optional[str]
    total_duration_ms: Optional[int]

    # 错误和熔断
    retry_count: int
    error_count: int
    circuit_breaker_open: bool
    last_error: Optional[str]

    # 工具使用统计
    tools_used: List[str]
    tool_call_stats: Dict[str, int]

    # 元数据
    metadata: Dict[str, Any]


# ============ Pydantic 模型定义 ============

class ToolParameterSchema(BaseModel):
    """工具参数Schema"""
    name: str = Field(..., description="参数名称")
    type: str = Field(default="string", description="参数类型")
    description: str = Field(default="", description="参数描述")
    required: bool = Field(default=False, description="是否必需")
    default: Optional[Any] = Field(default=None, description="默认值")
    enum: Optional[List[str]] = Field(default=None, description="枚举值")
    minimum: Optional[float] = Field(default=None, description="最小值")
    maximum: Optional[float] = Field(default=None, description="最大值")


class ToolSchema(BaseModel):
    """工具Schema定义"""
    name: str = Field(..., description="工具名称")
    description: str = Field(..., description="工具描述")
    category: ToolCategory = Field(default=ToolCategory.QUERY, description="工具分类")
    parameters: List[ToolParameterSchema] = Field(default_factory=list, description="参数列表")
    examples: List[str] = Field(default_factory=list, description="使用示例")
    tags: List[str] = Field(default_factory=list, description="标签")

    def to_openai_format(self) -> dict:
        """转换为OpenAI格式的工具定义"""
        properties = {}
        required = []

        for param in self.parameters:
            prop = {"type": param.type, "description": param.description}
            if param.enum:
                prop["enum"] = param.enum
            if param.minimum is not None:
                prop["minimum"] = param.minimum
            if param.maximum is not None:
                prop["maximum"] = param.maximum
            properties[param.name] = prop
            if param.required:
                required.append(param.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required
                }
            }
        }

    @field_validator("category", mode="before")
    @classmethod
    def validate_category(cls, v):
        if isinstance(v, str):
            return ToolCategory(v)
        return v


class ToolCallRequest(BaseModel):
    """工具调用请求"""
    name: str = Field(..., description="工具名称")
    arguments: Dict[str, Any] = Field(default_factory=dict, description="工具参数")
    call_id: Optional[str] = Field(None, description="调用ID，用于追踪")
    session_id: Optional[str] = Field(None, description="会话ID")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "get_traffic_status",
                "arguments": {"intersection_id": "001"},
                "call_id": "call_abc123"
            }
        }
    )


class ToolCallResult(BaseModel):
    """工具执行结果"""
    call_id: str = Field(..., description="调用ID")
    tool_name: str = Field(..., description="工具名称")
    success: bool = Field(..., description="是否成功")
    result: Any = Field(..., description="执行结果")
    error: Optional[str] = Field(None, description="错误信息")
    duration_ms: int = Field(..., description="执行耗时")
    timestamp: datetime = Field(default_factory=datetime.now)


class LLMMessage(BaseModel):
    """LLM消息"""
    role: Literal["system", "user", "assistant", "tool"] = Field(..., description="角色")
    content: str = Field(..., description="消息内容")
    name: Optional[str] = Field(None, description="名称（用于tool角色）")
    tool_call_id: Optional[str] = Field(None, description="工具调用ID（用于tool角色）")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "role": "user",
                "content": "查看当前最拥堵的路口"
            }
        }
    )


class LLMResponse(BaseModel):
    """LLM响应"""
    content: Optional[str] = Field(None, description="文本内容")
    tool_calls: Optional[List[Dict[str, Any]]] = Field(None, description="工具调用列表")
    finish_reason: str = Field(..., description="结束原因")
    usage: Dict[str, int] = Field(default_factory=dict, description="Token使用量")

    @property
    def has_tool_calls(self) -> bool:
        """是否有工具调用"""
        return bool(self.tool_calls and len(self.tool_calls) > 0)


class ReasoningStepModel(BaseModel):
    """推理步骤模型"""
    step: int = Field(..., description="步骤编号")
    thought: str = Field(..., description="思考内容")
    action_type: ActionType = Field(default=ActionType.TOOL_CALL, description="行动类型")
    tool_name: Optional[str] = Field(None, description="工具名称")
    args: Optional[Dict[str, Any]] = Field(None, description="工具参数")
    observation: Optional[str] = Field(None, description="观察结果")
    status: StepStatus = Field(default=StepStatus.PENDING, description="状态")
    started_at: Optional[datetime] = Field(None, description="开始时间")
    completed_at: Optional[datetime] = Field(None, description="完成时间")
    duration_ms: Optional[int] = Field(None, description="耗时（毫秒）")
    error: Optional[str] = Field(None, description="错误信息")

    @field_validator("action_type", mode="before")
    @classmethod
    def validate_action_type(cls, v):
        if isinstance(v, str):
            return ActionType(v)
        return v

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, v):
        if isinstance(v, str):
            return StepStatus(v)
        return v

    def to_dict(self) -> ReasoningStepDict:
        """转换为TypedDict"""
        return {
            "step": self.step,
            "thought": self.thought,
            "action_type": self.action_type.value if self.action_type else None,
            "tool_name": self.tool_name,
            "args": self.args,
            "observation": self.observation,
            "status": self.status.value if self.status else StepStatus.PENDING,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_ms": self.duration_ms,
            "error": self.error
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "ReasoningStepModel":
        """从TypedDict创建"""
        data = data.copy()
        if data.get("started_at") and isinstance(data["started_at"], str):
            data["started_at"] = datetime.fromisoformat(data["started_at"])
        if data.get("completed_at") and isinstance(data["completed_at"], str):
            data["completed_at"] = datetime.fromisoformat(data["completed_at"])
        return cls(**data)


class AgentStateSnapshot(BaseModel):
    """状态快照 - 用于Checkpoint"""
    session_id: str
    trace_id: str
    state: Dict[str, Any]  # 使用Dict替代TypedDict以兼容Pydantic
    checkpoint_id: str
    step: int
    created_at: datetime = Field(default_factory=datetime.now)
    expires_at: datetime

    @property
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at


class AgentMetricsSnapshot(BaseModel):
    """Agent指标快照"""
    session_id: str
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    avg_duration_ms: float = 0
    total_steps: int = 0
    total_tool_calls: int = 0
    tool_call_stats: Dict[str, int] = Field(default_factory=dict)
    circuit_breaker_trips: int = 0
    last_updated: datetime = Field(default_factory=datetime.now)


# ============ 状态工厂函数 ============

def create_initial_state(
    session_id: str,
    user_query: str,
    intersection_id: Optional[str] = None,
    max_steps: int = 10,
    trace_id: str = ""
) -> AgentStateDict:
    """
    创建初始状态

    这是创建新Agent会话状态的工厂函数
    """
    return AgentStateDict(
        session_id=session_id,
        trace_id=trace_id,
        user_query=user_query,
        intersection_id=intersection_id,
        reasoning_status=ReasoningStatus.IDLE,
        reasoning_steps=[],
        current_step=0,
        max_steps=max_steps,
        context=[],
        working_memory=[],
        model="Qwen3-Next-80B-A3B-Instruct",
        temperature=0.7,
        max_tokens=2048,
        started_at=datetime.now().isoformat(),
        ended_at=None,
        total_duration_ms=None,
        retry_count=0,
        error_count=0,
        circuit_breaker_open=False,
        last_error=None,
        tools_used=[],
        tool_call_stats={},
        metadata={}
    )


def state_to_json(state: AgentStateDict) -> str:
    """将状态序列化为JSON"""
    return json.dumps(state, ensure_ascii=False, default=str)


def state_from_json(json_str: str) -> AgentStateDict:
    """从JSON反序列化状态"""
    data = json.loads(json_str)
    return AgentStateDict(**data)


# ============ 类型别名 ============

# 用于Reducer的类型别名
StateUpdate = Union[Dict[str, Any], None]
ReducerFunc = callable


# ============ 默认配置 ============
# (阶段 2.B 2026-07-20 迁移) 从 app.constants.agent 重新导出
# 真源已迁至 app/core/config.py (settings)，可通过 env 覆盖
from app.constants.agent import (
    DEFAULT_MAX_STEPS,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_RETRY_COUNT,
    DEFAULT_TEMPERATURE,
    DEFAULT_MAX_TOKENS,
)
