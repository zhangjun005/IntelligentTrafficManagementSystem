"""
LLM 模块
提供LLM客户端和原生Tool Calling支持
"""
from .client import (
    LLMClient,
    LLMResponse,
    LLMConfig,
    LLMError,
    LLMTimeoutError,
    LLMConnectionError,
    Message,
    MessageRole,
    ToolCall,
    get_llm_client,
    close_llm_client
)
from .tool_calling import (
    ToolRegistry,
    Tool,
    ToolDefinition,
    ToolResult,
    ToolExecutionMode,
    ToolCallingSession,
    default_tool_registry,
    create_tool_registry
)

__all__ = [
    # Client
    "LLMClient",
    "LLMResponse",
    "LLMConfig",
    "LLMError",
    "LLMTimeoutError",
    "LLMConnectionError",
    "Message",
    "MessageRole",
    "ToolCall",
    "get_llm_client",
    "close_llm_client",
    # Tool Calling
    "ToolRegistry",
    "Tool",
    "ToolDefinition",
    "ToolResult",
    "ToolExecutionMode",
    "ToolCallingSession",
    "default_tool_registry",
    "create_tool_registry",
]
