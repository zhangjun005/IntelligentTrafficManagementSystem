"""
原生 Tool Calling 实现
支持OpenAI Function Calling格式

功能：
1. 工具Schema自动生成
2. 工具执行
3. 结果格式化
4. 多轮工具调用
"""

import json
import logging
from typing import Optional, List, Dict, Any, Callable, Awaitable, Union
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import uuid

from .client import Message, MessageRole, ToolCall, LLMResponse

logger = logging.getLogger(__name__)


class ToolExecutionMode(str, Enum):
    """工具执行模式"""
    AUTO = "auto"           # 自动决定
    REQUIRED = "required"  # 必须调用工具
    NONE = "none"          # 不使用工具


@dataclass
class ToolDefinition:
    """工具定义"""
    name: str
    description: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    examples: List[str] = field(default_factory=list)

    def to_openai_format(self) -> dict:
        """转换为OpenAI格式"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters or {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        }


@dataclass
class ToolResult:
    """工具执行结果"""
    tool_call_id: str
    tool_name: str
    success: bool
    result: Any
    error: Optional[str] = None
    duration_ms: int = 0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_message_content(self) -> str:
        """转换为消息内容"""
        if self.success:
            result_str = self.result
            if isinstance(result_str, (dict, list)):
                result_str = json.dumps(result_str, ensure_ascii=False, indent=2)
            return result_str
        else:
            return f"错误: {self.error}"


class Tool:
    """
    工具基类

    定义工具的接口和行为
    """

    def __init__(
        self,
        name: str,
        description: str,
        parameters: Optional[Dict[str, Any]] = None,
        is_async: bool = True
    ):
        self.name = name
        self.description = description
        self.parameters = parameters or self._generate_parameters()
        self.is_async = is_async

    def _generate_parameters(self) -> Dict[str, Any]:
        """从函数签名生成参数定义"""
        import inspect
        sig = inspect.signature(self.execute)
        params = {
            "type": "object",
            "properties": {},
            "required": []
        }

        for param_name, param in sig.parameters.items():
            if param_name in ('self', 'cls', 'db'):
                continue

            # 获取类型
            param_type = "string"
            if param.annotation != inspect.Parameter.empty:
                if param.annotation in (int, 'int'):
                    param_type = "integer"
                elif param.annotation in (float, 'float'):
                    param_type = "number"
                elif param.annotation in (bool, 'bool'):
                    param_type = "boolean"
                elif param.annotation in (list, 'list', List):
                    param_type = "array"
                elif param.annotation in (dict, 'dict', Dict):
                    param_type = "object"

            params["properties"][param_name] = {
                "type": param_type,
                "description": param_name
            }

            # 检查是否有默认值
            if param.default == inspect.Parameter.empty:
                params["required"].append(param_name)

        return params

    def to_definition(self) -> ToolDefinition:
        """转换为工具定义"""
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=self.parameters
        )

    async def execute(self, **kwargs) -> Any:
        """执行工具"""
        raise NotImplementedError("Subclasses must implement execute()")


class ToolRegistry:
    """
    工具注册表

    管理所有可用工具，支持原生Tool Calling
    """

    def __init__(self):
        self._tools: Dict[str, Callable] = {}
        self._definitions: Dict[str, ToolDefinition] = {}

    def register(
        self,
        name: str = None,
        description: str = "",
        parameters: Optional[Dict[str, Any]] = None
    ):
        """
        装饰器：注册工具

        用法:
        @registry.register(
            name="get_weather",
            description="获取天气信息",
            parameters={...}
        )
        async def get_weather(city: str):
            ...
        """
        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__

            self._tools[tool_name] = func
            self._definitions[tool_name] = ToolDefinition(
                name=tool_name,
                description=description,
                parameters=parameters or {}
            )

            return func

        return decorator

    def register_tool(self, tool: Tool):
        """注册工具实例"""
        self._tools[tool.name] = tool.execute
        self._definitions[tool.name] = tool.to_definition()

    def get_tool(self, name: str) -> Optional[Callable]:
        """获取工具函数"""
        return self._tools.get(name)

    def get_definition(self, name: str) -> Optional[ToolDefinition]:
        """获取工具定义"""
        return self._definitions.get(name)

    def get_all_definitions(self) -> List[ToolDefinition]:
        """获取所有工具定义"""
        return list(self._definitions.values())

    def to_openai_format(self) -> List[dict]:
        """转换为OpenAI格式"""
        return [d.to_openai_format() for d in self._definitions.values()]

    async def execute_tool(
        self,
        tool_call: ToolCall,
        db=None
    ) -> ToolResult:
        """
        执行工具

        Args:
            tool_call: 工具调用
            db: 数据库会话

        Returns:
            ToolResult
        """
        start_time = datetime.now()
        tool_name = tool_call.name

        tool_func = self._tools.get(tool_name)
        if not tool_func:
            return ToolResult(
                tool_call_id=tool_call.id,
                tool_name=tool_name,
                success=False,
                result=None,
                error=f"Tool '{tool_name}' not found",
                duration_ms=0
            )

        try:
            # 准备参数
            args = tool_call.arguments.copy()
            if db is not None:
                args['db'] = db

            # 执行
            if hasattr(tool_func, 'execute'):
                # Tool实例
                result = await tool_func.execute(**args)
            else:
                # 普通函数
                result = await tool_func(**args)

            duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)

            # 序列化结果
            if isinstance(result, (dict, list)):
                result_str = json.dumps(result, ensure_ascii=False, indent=2)
            else:
                result_str = str(result)

            return ToolResult(
                tool_call_id=tool_call.id,
                tool_name=tool_name,
                success=True,
                result=result_str,
                duration_ms=duration_ms
            )

        except Exception as e:
            duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            logger.error(f"Tool execution failed: {tool_name}, error: {e}")
            return ToolResult(
                tool_call_id=tool_call.id,
                tool_name=tool_name,
                success=False,
                result=None,
                error=str(e),
                duration_ms=duration_ms
            )


class ToolCallingSession:
    """
    工具调用会话

    管理多轮工具调用对话
    """

    def __init__(
        self,
        llm_client,
        tool_registry: ToolRegistry,
        max_turns: int = 10
    ):
        self.llm_client = llm_client
        self.tool_registry = tool_registry
        self.max_turns = max_turns
        self.messages: List[Dict[str, Any]] = []

    def add_message(self, role: MessageRole, content: str):
        """添加消息"""
        self.messages.append(Message(role=role, content=content).to_dict())

    def add_system_message(self, content: str):
        """添加系统消息"""
        self.add_message(MessageRole.SYSTEM, content)

    def add_user_message(self, content: str):
        """添加用户消息"""
        self.add_message(MessageRole.USER, content)

    async def run(self) -> str:
        """
        运行工具调用会话

        Returns:
            最终回复内容
        """
        tools = self.tool_registry.to_openai_format()

        for turn in range(self.max_turns):
            # 调用LLM
            response = await self.llm_client.chat(
                messages=self.messages,
                tools=tools
            )

            # 添加助手回复
            if response.content:
                self.add_message(MessageRole.ASSISTANT, response.content)

            # 检查是否有工具调用
            if response.has_tool_calls:
                # 添加助手消息（包含工具调用）
                for tc in response.tool_calls:
                    self.messages.append({
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [tc.to_dict()]
                    })

                # 执行工具
                for tc in response.tool_calls:
                    tool_result = await self.tool_registry.execute_tool(tc)

                    # 添加工具结果消息
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_result.to_message_content()
                    })
            else:
                # 没有工具调用，返回结果
                return response.content or ""

        # 达到最大轮次
        return response.content or "工具调用达到最大轮次限制"

    def reset(self):
        """重置会话"""
        self.messages = []


# 创建全局工具注册表
default_tool_registry = ToolRegistry()


def create_tool_registry() -> ToolRegistry:
    """创建新的工具注册表"""
    return ToolRegistry()
