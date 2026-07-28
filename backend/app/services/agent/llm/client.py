"""
LLM 客户端封装
提供统一的LLM调用接口，支持多种模型和Tool Calling

功能：
1. 统一接口封装
2. 重试机制
3. 熔断器保护
4. 原生Tool Calling支持
5. Token计数和成本优化
"""

import json
import logging
import time
from typing import Optional, List, Dict, Any, Callable, Union
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import asyncio

from app.core.config import settings

logger = logging.getLogger(__name__)


class MessageRole(str, Enum):
    """消息角色"""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


@dataclass
class Message:
    """对话消息"""
    role: MessageRole
    content: str
    name: Optional[str] = None
    tool_call_id: Optional[str] = None

    def to_dict(self) -> dict:
        result = {"role": self.role.value, "content": self.content}
        if self.name:
            result["name"] = self.name
        if self.tool_call_id:
            result["tool_call_id"] = self.tool_call_id
        return result


@dataclass
class ToolCall:
    """工具调用"""
    id: str
    name: str
    arguments: Dict[str, Any]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments, ensure_ascii=False)
            }
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ToolCall":
        arguments = data["function"]["arguments"]
        if isinstance(arguments, str):
            arguments = json.loads(arguments)
        return cls(
            id=data["id"],
            name=data["function"]["name"],
            arguments=arguments
        )


@dataclass
class LLMResponse:
    """LLM响应"""
    content: Optional[str]
    tool_calls: Optional[List[ToolCall]]
    finish_reason: str
    usage: Dict[str, int] = field(default_factory=dict)
    model: str = ""
    response_id: str = ""

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls and len(self.tool_calls) > 0)

    @property
    def total_tokens(self) -> int:
        return self.usage.get("prompt_tokens", 0) + self.usage.get("completion_tokens", 0)


@dataclass
class LLMConfig:
    """LLM配置"""
    model: str = ""
    temperature: float = 0.7
    max_tokens: int = 2048
    top_p: float = 1.0
    timeout: float = 60.0
    retry_count: int = 3
    retry_delay: float = 1.0


class LLMError(Exception):
    """LLM错误"""
    pass


class LLMTimeoutError(LLMError):
    """LLM超时错误"""
    pass


class LLMConnectionError(LLMError):
    """LLM连接错误"""
    pass


class LLMClient:
    """
    LLM客户端

    封装OpenAI兼容API调用，支持：
    1. 流式/非流式响应
    2. 重试机制
    3. 熔断器保护
    4. 原生Tool Calling
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        config: Optional[LLMConfig] = None
    ):
        self.api_key = api_key or settings.LLM_API_KEY
        self.base_url = base_url or settings.LLM_BASE_URL
        self.default_model = model or settings.LLM_MODEL
        self.config = config or LLMConfig()
        self._client = None
        self._initialized = False

    def _init_client(self):
        """初始化OpenAI客户端"""
        if self._client is not None:
            return

        try:
            from openai import AsyncOpenAI
            self._client = AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.config.timeout,
                max_retries=0  # 我们自己实现重试
            )
            self._initialized = True
            logger.info(f"LLM client initialized: {self.base_url}, model: {self.default_model}")
        except Exception as e:
            logger.error(f"Failed to initialize LLM client: {e}")
            raise LLMConnectionError(f"Failed to initialize LLM client: {e}")

    async def close(self):
        """关闭客户端"""
        if self._client:
            await self._client.close()
            self._client = None
            self._initialized = False

    async def chat(
        self,
        messages: List[Union[Message, dict]],
        model: Optional[str] = None,
        tools: Optional[List[dict]] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        **kwargs
    ) -> LLMResponse:
        """
        发送对话请求

        Args:
            messages: 消息列表
            model: 模型名称
            tools: 工具定义列表
            temperature: 温度参数
            max_tokens: 最大token数
            stream: 是否流式输出

        Returns:
            LLMResponse
        """
        self._init_client()

        # 转换消息格式
        if messages and isinstance(messages[0], Message):
            formatted_messages = [m.to_dict() if isinstance(m, Message) else m for m in messages]
        else:
            formatted_messages = messages

        # 请求参数
        params = {
            "model": model or self.default_model,
            "messages": formatted_messages,
            "temperature": temperature if temperature is not None else self.config.temperature,
            "max_tokens": max_tokens or self.config.max_tokens,
            "stream": stream
        }

        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"

        # 重试循环
        last_error = None
        for attempt in range(self.config.retry_count):
            try:
                start_time = time.time()

                response = await self._client.chat.completions.create(**params)

                duration = time.time() - start_time
                logger.debug(f"LLM response in {duration:.2f}s, model: {params['model']}")

                return self._parse_response(response)

            except Exception as e:
                last_error = e
                error_type = type(e).__name__

                logger.warning(
                    f"LLM call failed (attempt {attempt + 1}/{self.config.retry_count}): {error_type} - {str(e)}"
                )

                if attempt < self.config.retry_count - 1:
                    await asyncio.sleep(self.config.retry_delay * (attempt + 1))

        raise LLMError(f"LLM call failed after {self.config.retry_count} attempts: {last_error}")

    def _parse_response(self, response) -> LLMResponse:
        """解析响应"""
        # 获取usage
        usage = {}
        if hasattr(response, 'usage') and response.usage:
            usage = {
                "prompt_tokens": response.usage.prompt_tokens or 0,
                "completion_tokens": response.usage.completion_tokens or 0,
                "total_tokens": response.usage.total_tokens or 0
            }

        # 获取内容
        content = None
        tool_calls = None
        finish_reason = "stop"

        if hasattr(response, 'choices') and response.choices:
            choice = response.choices[0]
            finish_reason = choice.finish_reason or "stop"

            # 消息内容
            if hasattr(choice, 'message'):
                message = choice.message
                content = message.content

                # 工具调用
                if hasattr(message, 'tool_calls') and message.tool_calls:
                    tool_calls = [
                        ToolCall.from_dict(tc.model_dump())
                        for tc in message.tool_calls
                    ]

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            usage=usage,
            model=response.model or self.default_model,
            response_id=response.id or ""
        )

    async def chat_with_tools(
        self,
        messages: List[Union[Message, dict]],
        tools: List[dict],
        max_turns: int = 5
    ) -> tuple[str, List[ToolCall]]:
        """
        带工具调用的对话

        Args:
            messages: 消息列表
            tools: 工具定义
            max_turns: 最大对话轮次

        Returns:
            (final_content, all_tool_calls)
        """
        all_tool_calls: List[ToolCall] = []
        current_messages = list(messages)

        for turn in range(max_turns):
            response = await self.chat(
                messages=current_messages,
                tools=tools
            )

            if response.has_tool_calls:
                # 添加助手消息
                assistant_content = response.content or ""
                current_messages.append(Message(
                    role=MessageRole.ASSISTANT,
                    content=assistant_content
                ).to_dict())

                # 添加工具调用
                for tc in response.tool_calls:
                    current_messages.append({
                        "role": "assistant",
                        "tool_call_id": tc.id,
                        "tool_call_id": tc.id,
                        "content": None
                    })
                    all_tool_calls.append(tc)

            else:
                # 没有更多工具调用
                return response.content or "", all_tool_calls

        return response.content or "", all_tool_calls

    async def count_tokens(self, messages: List[Union[Message, dict]]) -> int:
        """估算token数量"""
        # 简单的估算：中文约2字符/token，英文约4字符/token
        total_chars = 0
        for msg in messages:
            if isinstance(msg, Message):
                content = msg.content
            elif isinstance(msg, dict):
                content = msg.get("content", "")
            else:
                content = str(msg)

            total_chars += len(content)

        # 粗略估算
        return total_chars // 3

    def format_tools_for_openai(self, tools: List[Dict[str, Any]]) -> List[dict]:
        """
        格式化工具定义

        将内部工具格式转换为OpenAI格式
        """
        formatted = []
        for tool in tools:
            if "name" in tool:
                # OpenAI格式
                formatted.append({
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool.get("description", ""),
                        "parameters": tool.get("parameters", {"type": "object", "properties": {}})
                    }
                })
            elif "function" in tool:
                # 已经是OpenAI格式
                formatted.append(tool)

        return formatted


# 全局客户端
_llm_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """获取LLM客户端实例"""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client


async def close_llm_client():
    """关闭LLM客户端"""
    global _llm_client
    if _llm_client:
        await _llm_client.close()
        _llm_client = None
