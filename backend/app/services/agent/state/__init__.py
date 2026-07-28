"""
Agent 状态管理模块
包含Typed State定义、Reducer函数和状态持久化
"""
from .agent_state import (
    # Enums
    ReasoningStatus,
    StepStatus,
    ToolCategory,
    ActionType,
    # TypedDict
    AgentStateDict,
    ReasoningStepDict,
    ToolCallDict,
    ContextItemDict,
    # Pydantic Models
    ToolParameterSchema,
    ToolSchema,
    ToolCallRequest,
    ToolCallResult,
    LLMMessage,
    LLMResponse,
    ReasoningStepModel,
    AgentStateSnapshot,
    AgentMetricsSnapshot,
    # Factory functions
    create_initial_state,
    state_to_json,
    state_from_json,
    # Constants
    DEFAULT_MAX_STEPS,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_RETRY_COUNT,
    DEFAULT_TEMPERATURE,
    DEFAULT_MAX_TOKENS
)
from .reducers import (
    # Basic Reducers
    add_messages,
    replace_messages,
    last_n_messages,
    # Reasoning Step Reducers
    add_reasoning_step,
    update_reasoning_step,
    complete_reasoning_step,
    remove_last_step,
    # Context Reducers
    add_context_item,
    add_context_items,
    prune_context,
    # Working Memory Reducers
    add_working_memory,
    clear_working_memory,
    extract_key_findings,
    # Tool Stats Reducers
    increment_tool_stats,
    record_tool_call,
    reset_tool_stats,
    # State Reducers
    update_reasoning_status,
    increment_step,
    increment_error_count,
    reset_error_count,
    open_circuit_breaker,
    close_circuit_breaker,
    set_ended_at,
    set_total_duration,
    # Composite Reducers
    create_step_complete_reducer,
    create_final_answer_reducer,
    create_failure_reducer,
    # Validation
    validate_state,
    is_terminal_state,
    can_continue,
    merge_state_updates,
    apply_state_diff
)
from .state_persistence import (
    StateManager,
    StateDiff,
    BatchStateWriter,
    get_state_manager
)

__all__ = [
    # From agent_state
    "ReasoningStatus",
    "StepStatus",
    "ToolCategory",
    "ActionType",
    "AgentStateDict",
    "ReasoningStepDict",
    "ToolCallDict",
    "ContextItemDict",
    "ToolParameterSchema",
    "ToolSchema",
    "ToolCallRequest",
    "ToolCallResult",
    "LLMMessage",
    "LLMResponse",
    "ReasoningStepModel",
    "AgentStateSnapshot",
    "AgentMetricsSnapshot",
    "create_initial_state",
    "state_to_json",
    "state_from_json",
    "DEFAULT_MAX_STEPS",
    "DEFAULT_TIMEOUT_SECONDS",
    "DEFAULT_RETRY_COUNT",
    "DEFAULT_TEMPERATURE",
    "DEFAULT_MAX_TOKENS",
    # From reducers
    "add_messages",
    "replace_messages",
    "last_n_messages",
    "add_reasoning_step",
    "update_reasoning_step",
    "complete_reasoning_step",
    "remove_last_step",
    "add_context_item",
    "add_context_items",
    "prune_context",
    "add_working_memory",
    "clear_working_memory",
    "extract_key_findings",
    "increment_tool_stats",
    "record_tool_call",
    "reset_tool_stats",
    "update_reasoning_status",
    "increment_step",
    "increment_error_count",
    "reset_error_count",
    "open_circuit_breaker",
    "close_circuit_breaker",
    "set_ended_at",
    "set_total_duration",
    "create_step_complete_reducer",
    "create_final_answer_reducer",
    "create_failure_reducer",
    "validate_state",
    "is_terminal_state",
    "can_continue",
    "merge_state_updates",
    "apply_state_diff",
    # From state_persistence
    "StateManager",
    "StateDiff",
    "BatchStateWriter",
    "get_state_manager",
]
