"""
Reducer 函数定义
定义状态更新逻辑，确保不可变性和数据一致性

核心概念：
- Reducer: 接收当前状态和更新，返回新状态
- Annotated + operator.add: 用于列表合并
- 不可变性: 永远不修改原状态，总是返回新状态
"""

from typing import Any, List, Dict, Optional, Callable, Annotated, Union
from datetime import datetime
import operator

from .agent_state import (
    AgentStateDict,
    ReasoningStepDict,
    ContextItemDict,
    StepStatus,
    ReasoningStatus,
    create_initial_state
)


# ============ 基础 Reducer 函数 ============

def add_messages(
    existing: List[Dict[str, Any]],
    new_messages: Union[List[Dict[str, Any]], Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    添加消息 - 用于合并消息列表

    这是LangGraph推荐的标准Reducer模式
    """
    if not isinstance(new_messages, list):
        new_messages = [new_messages]
    return existing + new_messages


def replace_messages(
    existing: List[Dict[str, Any]],
    new_messages: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    替换消息 - 完全替换消息列表
    """
    return new_messages


def last_n_messages(
    existing: List[Dict[str, Any]],
    n: int
) -> List[Dict[str, Any]]:
    """
    保留最后N条消息
    """
    return existing[-n:] if len(existing) > n else existing


# ============ 推理步骤 Reducer ============

def add_reasoning_step(
    steps: List[ReasoningStepDict],
    new_step: ReasoningStepDict
) -> List[ReasoningStepDict]:
    """
    添加推理步骤
    """
    return steps + [new_step]


def update_reasoning_step(
    steps: List[ReasoningStepDict],
    update: Dict[str, Any]
) -> List[ReasoningStepDict]:
    """
    更新推理步骤（按步骤号查找）

    update 应包含 'step' 字段
    """
    step_num = update.get("step")
    if step_num is None:
        return steps

    return [
        {**step, **update} if step.get("step") == step_num else step
        for step in steps
    ]


def complete_reasoning_step(
    steps: List[ReasoningStepDict],
    step_num: int,
    observation: str,
    status: StepStatus = StepStatus.COMPLETED,
    error: Optional[str] = None
) -> List[ReasoningStepDict]:
    """
    完成推理步骤
    """
    return [
        {
            **step,
            "status": status.value if isinstance(status, StepStatus) else status,
            "observation": observation,
            "completed_at": datetime.now().isoformat(),
            "error": error
        }
        if step.get("step") == step_num
        else step
        for step in steps
    ]


def remove_last_step(steps: List[ReasoningStepDict]) -> List[ReasoningStepDict]:
    """
    移除最后一个步骤（用于失败回滚）
    """
    return steps[:-1] if steps else steps


# ============ 上下文 Reducer ============

def add_context_item(
    context: List[ContextItemDict],
    tool_name: str,
    observation: str
) -> List[ContextItemDict]:
    """
    添加上下文项
    """
    new_item = ContextItemDict(
        tool_name=tool_name,
        observation=observation,
        timestamp=datetime.now().isoformat()
    )
    return context + [new_item]


def add_context_items(
    context: List[ContextItemDict],
    items: List[ContextItemDict]
) -> List[ContextItemDict]:
    """
    批量添加上下文项
    """
    return context + items


def prune_context(
    context: List[ContextItemDict],
    max_items: int = 50
) -> List[ContextItemDict]:
    """
    裁剪过长的上下文（保留最新的）
    """
    if len(context) <= max_items:
        return context
    return context[-max_items:]


# ============ 工作记忆 Reducer ============

def add_working_memory(
    memory: List[str],
    item: str,
    max_items: int = 10
) -> List[str]:
    """
    添加工作记忆
    """
    if len(memory) >= max_items:
        memory = memory[-(max_items - 1):]
    return memory + [item]


def clear_working_memory(memory: List[str]) -> List[str]:
    """
    清空工作记忆
    """
    return []


def extract_key_findings(
    memory: List[str],
    observation: str,
    max_length: int = 200
) -> List[str]:
    """
    从观察结果中提取关键发现并添加到工作记忆
    """
    # 简单实现：截取观察结果的前max_length个字符
    if len(observation) > max_length:
        finding = observation[:max_length] + "..."
    else:
        finding = observation

    return add_working_memory(memory, finding)


# ============ 工具使用统计 Reducer ============

def increment_tool_stats(
    stats: Dict[str, int],
    tool_name: str,
    count: int = 1
) -> Dict[str, int]:
    """
    增加工具使用统计
    """
    new_stats = stats.copy()
    new_stats[tool_name] = new_stats.get(tool_name, 0) + count
    return new_stats


def record_tool_call(
    tools_used: List[str],
    tool_name: str
) -> List[str]:
    """
    记录工具调用
    """
    if tool_name not in tools_used:
        return tools_used + [tool_name]
    return tools_used


def reset_tool_stats(stats: Dict[str, int]) -> Dict[str, int]:
    """
    重置工具统计
    """
    return {}


# ============ 状态级 Reducer ============

def update_reasoning_status(
    current_status: ReasoningStatus,
    new_status: ReasoningStatus
) -> ReasoningStatus:
    """
    更新推理状态
    """
    return new_status


def increment_step(current_step: int) -> int:
    """
    增加步骤计数
    """
    return current_step + 1


def increment_error_count(current_count: int) -> int:
    """
    增加错误计数
    """
    return current_count + 1


def reset_error_count(current_count: int) -> int:
    """
    重置错误计数
    """
    return 0


def open_circuit_breaker(current_state: bool) -> bool:
    """
    打开熔断器
    """
    return True


def close_circuit_breaker(current_state: bool) -> bool:
    """
    关闭熔断器
    """
    return False


def set_ended_at(
    current_value: Optional[str],
    ended_at: Optional[str] = None
) -> str:
    """
    设置结束时间
    """
    return ended_at or datetime.now().isoformat()


def set_total_duration(
    current_value: Optional[int],
    duration_ms: int
) -> int:
    """
    设置总耗时
    """
    return duration_ms


# ============ 复合 Reducer（组合多个更新）============

def create_step_complete_reducer(
    observation: str,
    status: StepStatus = StepStatus.COMPLETED,
    error: Optional[str] = None
) -> Callable:
    """
    创建步骤完成的Reducer组合

    返回一个函数，接收当前状态，返回更新后的状态
    """
    def reducer(state: AgentStateDict) -> Dict[str, Any]:
        current_step = state.get("current_step", 0)

        return {
            # 更新上下文
            "context": add_context_item(
                state.get("context", []),
                tool_name=state.get("reasoning_steps", [])[-1].get("tool_name", "") if state.get("reasoning_steps") else "",
                observation=observation
            ),
            # 更新步骤状态
            "reasoning_steps": complete_reasoning_step(
                state.get("reasoning_steps", []),
                current_step,
                observation,
                status,
                error
            ),
            # 增加步骤计数
            "current_step": increment_step(current_step),
            # 如果有错误，增加错误计数
            **({"error_count": increment_error_count(state.get("error_count", 0))} if error else {}),
            # 更新错误状态
            **({"last_error": error} if error else {}),
            # 重置错误计数（成功时）
            **({"error_count": 0} if not error else {})
        }

    return reducer


def create_final_answer_reducer(
    answer: str,
    confidence: float = 0.8
) -> Callable:
    """
    创建最终答案的Reducer组合
    """
    def reducer(state: AgentStateDict) -> Dict[str, Any]:
        return {
            "reasoning_status": ReasoningStatus.COMPLETED,
            "ended_at": datetime.now().isoformat(),
            "metadata": {
                **state.get("metadata", {}),
                "final_answer": answer,
                "confidence": confidence
            }
        }

    return reducer


def create_failure_reducer(error_message: str) -> Callable:
    """
    创建失败状态的Reducer组合
    """
    def reducer(state: AgentStateDict) -> Dict[str, Any]:
        current_error_count = state.get("error_count", 0)

        return {
            "reasoning_status": ReasoningStatus.FAILED,
            "last_error": error_message,
            "error_count": increment_error_count(current_error_count),
            "ended_at": datetime.now().isoformat()
        }

    return reducer


# ============ 状态验证函数 ============

def validate_state(state: AgentStateDict) -> List[str]:
    """
    验证状态完整性

    返回错误列表，空列表表示状态有效
    """
    errors = []

    # 必须字段检查
    required_fields = ["session_id", "user_query", "reasoning_status"]
    for field in required_fields:
        if field not in state or state[field] is None:
            errors.append(f"Missing required field: {field}")

    # 步骤数合理性检查
    current_step = state.get("current_step", 0)
    max_steps = state.get("max_steps", 10)
    if current_step > max_steps:
        errors.append(f"current_step ({current_step}) exceeds max_steps ({max_steps})")

    # 推理步骤一致性检查
    steps = state.get("reasoning_steps", [])
    if len(steps) != current_step:
        errors.append(f"Steps count ({len(steps)}) doesn't match current_step ({current_step})")

    return errors


def is_terminal_state(state: AgentStateDict) -> bool:
    """
    检查是否处于终止状态
    """
    terminal_statuses = [
        ReasoningStatus.COMPLETED,
        ReasoningStatus.FAILED,
        ReasoningStatus.TIMEOUT,
        ReasoningStatus.CIRCUIT_BROKEN
    ]
    return state.get("reasoning_status") in terminal_statuses


def can_continue(state: AgentStateDict) -> tuple[bool, Optional[str]]:
    """
    检查是否可以继续执行

    Returns:
        (can_continue, reason_if_not)
    """
    # 检查终止状态
    if is_terminal_state(state):
        return False, "Agent is in terminal state"

    # 检查步骤数
    current_step = state.get("current_step", 0)
    max_steps = state.get("max_steps", 10)
    if current_step >= max_steps:
        return False, "Maximum steps reached"

    # 检查熔断器
    if state.get("circuit_breaker_open"):
        return False, "Circuit breaker is open"

    # 检查错误计数
    error_count = state.get("error_count", 0)
    max_retries = state.get("metadata", {}).get("max_retries", 5)
    if error_count >= max_retries:
        return False, f"Too many errors ({error_count})"

    return True, None


# ============ 状态合并工具 ============

def merge_state_updates(
    base_state: AgentStateDict,
    *updates: Dict[str, Any]
) -> AgentStateDict:
    """
    合并多个状态更新

    最后一个更新优先
    """
    result = base_state.copy()
    for update in updates:
        result.update(update)
    return result


def apply_state_diff(
    old_state: AgentStateDict,
    diff: Dict[str, Any]
) -> AgentStateDict:
    """
    应用状态差异

    diff 格式: {"field": new_value} 或 {"field.subfield": value}
    """
    result = old_state.copy()

    for key, value in diff.items():
        if "." in key:
            # 处理嵌套字段
            parts = key.split(".")
            current = result
            for part in parts[:-1]:
                if part not in current:
                    current[part] = {}
                current = current[part]
            current[parts[-1]] = value
        else:
            result[key] = value

    return result
