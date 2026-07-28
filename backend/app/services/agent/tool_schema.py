"""
Schema化工具定义
从字符串解析迁移到原生Pydantic Tool Schema

核心改进：
1. 使用Pydantic定义工具参数
2. 自动生成OpenAI格式的工具定义
3. 支持工具参数验证
4. 支持工具执行隔离
"""

from typing import Optional, Any, Callable, Awaitable, List, Dict, get_type_hints, Union
from pydantic import BaseModel, Field, field_validator, ValidationError
import json
import logging
from datetime import datetime
from enum import Enum

from .state.agent_state import (
    ToolCategory,
    ToolSchema,
    ToolParameterSchema,
    ToolCallRequest,
    ToolCallResult
)

logger = logging.getLogger(__name__)


class ToolExecutionError(Exception):
    """工具执行错误"""
    def __init__(self, tool_name: str, message: str):
        self.tool_name = tool_name
        self.message = message
        super().__init__(f"Tool '{tool_name}' error: {message}")


class ToolNotFoundError(Exception):
    """工具未找到错误"""
    def __init__(self, tool_name: str):
        self.tool_name = tool_name
        super().__init__(f"Tool '{tool_name}' not found")


class ToolValidationError(Exception):
    """工具参数验证错误"""
    def __init__(self, tool_name: str, errors: List[str]):
        self.tool_name = tool_name
        self.errors = errors
        super().__init__(f"Tool '{tool_name}' validation failed: {errors}")


class Tool:
    """
    工具定义类

    封装工具的元数据和执行逻辑
    """

    def __init__(
        self,
        name: str,
        description: str,
        category: ToolCategory = ToolCategory.QUERY,
        parameters: Optional[List[ToolParameterSchema]] = None,
        examples: Optional[List[str]] = None,
        tags: Optional[List[str]] = None,
        handler: Optional[Callable] = None,
        is_async: bool = True
    ):
        self.name = name
        self.description = description
        self.category = category
        self.parameters = parameters or []
        self.examples = examples or []
        self.tags = tags or []
        self.handler = handler
        self.is_async = is_async

        # 构建Schema
        self._schema = ToolSchema(
            name=name,
            description=description,
            category=category,
            parameters=self.parameters,
            examples=self.examples,
            tags=self.tags
        )

    @property
    def schema(self) -> ToolSchema:
        """获取工具Schema"""
        return self._schema

    def to_openai_format(self) -> dict:
        """转换为OpenAI格式"""
        return self._schema.to_openai_format()

    def validate_arguments(self, arguments: Dict[str, Any]) -> tuple[bool, List[str]]:
        """
        验证参数

        Returns:
            (is_valid, error_messages)
        """
        errors = []
        validated_args = {}

        for param in self.parameters:
            value = arguments.get(param.name)

            # 检查必需参数
            if param.required and value is None:
                errors.append(f"Missing required parameter: {param.name}")
                continue

            if value is None:
                # 使用默认值
                validated_args[param.name] = param.default
                continue

            # 类型检查
            if not self._check_type(param.name, value, param.type):
                errors.append(
                    f"Invalid type for '{param.name}': expected {param.type}, got {type(value).__name__}"
                )
                continue

            # 枚举检查
            if param.enum and value not in param.enum:
                errors.append(
                    f"Invalid value for '{param.name}': must be one of {param.enum}"
                )
                continue

            # 范围检查
            if isinstance(value, (int, float)):
                if param.minimum is not None and value < param.minimum:
                    errors.append(
                        f"Value for '{param.name}' must be >= {param.minimum}"
                    )
                    continue
                if param.maximum is not None and value > param.maximum:
                    errors.append(
                        f"Value for '{param.name}' must be <= {param.maximum}"
                    )
                    continue

            validated_args[param.name] = value

        return len(errors) == 0, errors

    def _check_type(self, name: str, value: Any, expected_type: str) -> bool:
        """检查类型"""
        type_map = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "array": list,
            "object": dict
        }

        expected = type_map.get(expected_type)
        if expected is None:
            logger.warning(f"Unknown type '{expected_type}' for parameter '{name}'")
            return True  # 未知类型，跳过检查

        return isinstance(value, expected)

    async def execute(
        self,
        arguments: Dict[str, Any],
        db=None,
        **context
    ) -> Any:
        """
        执行工具

        Args:
            arguments: 工具参数
            db: 数据库会话
            **context: 额外的执行上下文

        Returns:
            工具执行结果
        """
        if not self.handler:
            raise ToolExecutionError(self.name, "No handler registered")

        # 验证参数
        is_valid, errors = self.validate_arguments(arguments)
        if not is_valid:
            raise ToolValidationError(self.name, errors)

        # 执行
        try:
            # 准备参数
            exec_args = arguments.copy()

            # 如果handler需要db参数，添加db
            if db is not None:
                hints = get_type_hints(self.handler)
                if 'db' in hints:
                    exec_args['db'] = db

            # 添加上下文
            exec_args.update(context)

            if self.is_async:
                result = await self.handler(**exec_args)
            else:
                result = self.handler(**exec_args)

            return result

        except ValidationError as e:
            errors = [f"{err['loc']}: {err['msg']}" for err in e.errors()]
            raise ToolValidationError(self.name, errors)
        except Exception as e:
            raise ToolExecutionError(self.name, str(e))


class TypedTool:
    """
    类型化工具定义

    使用Pydantic BaseModel作为参数类型，提供更强的类型安全
    """

    def __init__(
        self,
        name: str,
        description: str,
        category: ToolCategory = ToolCategory.QUERY,
        param_model: Optional[type[BaseModel]] = None,
        examples: Optional[List[str]] = None,
        tags: Optional[List[str]] = None,
        handler: Optional[Callable] = None,
        is_async: bool = True
    ):
        self.name = name
        self.description = description
        self.category = category
        self.param_model = param_model
        self.examples = examples or []
        self.tags = tags or []
        self.handler = handler
        self.is_async = is_async

        # 从Pydantic模型生成Schema
        self._schema = self._generate_schema()

    def _generate_schema(self) -> ToolSchema:
        """从Pydantic模型生成Schema"""
        parameters = []

        if self.param_model:
            # 从Pydantic模型提取字段
            for field_name, field_info in self.param_model.model_fields.items():
                param = ToolParameterSchema(
                    name=field_name,
                    type=self._pydantic_to_json_type(field_info.annotation),
                    description=field_info.description or "",
                    required=field_info.is_required(),
                    default=field_info.default if not field_info.is_required() else None
                )
                parameters.append(param)

        return ToolSchema(
            name=self.name,
            description=self.description,
            category=self.category,
            parameters=parameters,
            examples=self.examples,
            tags=self.tags
        )

    def _pydantic_to_json_type(self, annotation) -> str:
        """将Pydantic类型转换为JSON Schema类型"""
        type_map = {
            str: "string",
            int: "integer",
            float: "number",
            bool: "boolean",
            list: "array",
            dict: "object"
        }

        # 处理Optional
        origin = getattr(annotation, '__origin__', None)
        if origin is Union:
            args = getattr(annotation, '__args__', [])
            # 取第一个非None类型
            for arg in args:
                if arg is type(None):
                    continue
                return self._pydantic_to_json_type(arg)

        # 基础类型
        for py_type, json_type in type_map.items():
            if annotation is py_type:
                return json_type

        return "string"  # 默认

    @property
    def schema(self) -> ToolSchema:
        return self._schema

    def to_openai_format(self) -> dict:
        return self._schema.to_openai_format()

    async def execute(
        self,
        arguments: Dict[str, Any],
        db=None,
        **context
    ) -> Any:
        """执行类型化工具"""
        if not self.handler:
            raise ToolExecutionError(self.name, "No handler registered")

        try:
            # 使用Pydantic验证参数
            if self.param_model:
                validated = self.param_model(**arguments)
                exec_args = validated.model_dump()
            else:
                exec_args = arguments

            # 添加上下文
            exec_args.update(context)
            if db is not None:
                exec_args['db'] = db

            if self.is_async:
                result = await self.handler(**exec_args)
            else:
                result = self.handler(**exec_args)

            return result

        except ValidationError as e:
            errors = [f"{err['loc']}: {err['msg']}" for err in e.errors()]
            raise ToolValidationError(self.name, errors)
        except Exception as e:
            raise ToolExecutionError(self.name, str(e))


class ToolRegistry:
    """
    改进的工具注册表

    特点：
    1. Schema化定义工具
    2. 原生Tool Calling支持
    3. 工具执行隔离
    4. 完整的类型校验
    """

    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._categories: Dict[ToolCategory, List[str]] = {}
        self._tags: Dict[str, List[str]] = {}

    def register(
        self,
        name: str = None,
        description: str = "",
        category: ToolCategory = ToolCategory.QUERY,
        parameters: List[ToolParameterSchema] = None,
        examples: List[str] = None,
        tags: List[str] = None
    ):
        """
        装饰器：注册工具

        用法:
        @tool_registry.register(
            name="get_traffic_status",
            description="获取路口实时交通状态",
            category=ToolCategory.QUERY,
            parameters=[
                ToolParameterSchema(
                    name="intersection_id",
                    type="string",
                    required=False,
                    description="路口ID"
                )
            ]
        )
        async def get_traffic_status(intersection_id: Optional[str] = None):
            ...
        """
        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__

            tool = Tool(
                name=tool_name,
                description=description,
                category=category,
                parameters=parameters or [],
                examples=examples or [],
                tags=tags or [],
                handler=func,
                is_async=True
            )

            # 注册
            self._tools[tool_name] = tool

            # 按分类索引
            if category not in self._categories:
                self._categories[category] = []
            self._categories[category].append(tool_name)

            # 按标签索引
            for tag in (tags or []):
                if tag not in self._tags:
                    self._tags[tag] = []
                self._tags[tag].append(tool_name)

            return func

        return decorator

    def register_typed(
        self,
        name: str = None,
        description: str = "",
        category: ToolCategory = ToolCategory.QUERY,
        param_model: type[BaseModel] = None,
        examples: List[str] = None,
        tags: List[str] = None
    ):
        """
        装饰器：注册类型化工具

        用法:
        class GetTrafficStatusParams(BaseModel):
            intersection_id: Optional[str] = None

        @tool_registry.register_typed(
            name="get_traffic_status",
            description="获取路口实时交通状态",
            param_model=GetTrafficStatusParams
        )
        async def get_traffic_status(params: GetTrafficStatusParams):
            ...
        """
        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__

            tool = TypedTool(
                name=tool_name,
                description=description,
                category=category,
                param_model=param_model,
                examples=examples or [],
                tags=tags or [],
                handler=func
            )

            self._tools[tool_name] = tool

            if category not in self._categories:
                self._categories[category] = []
            self._categories[category].append(tool_name)

            for tag in (tags or []):
                if tag not in self._tags:
                    self._tags[tag] = []
                self._tags[tag].append(tool_name)

            return func

        return decorator

    def get_tool(self, name: str) -> Optional[Tool]:
        """获取工具"""
        return self._tools.get(name)

    def get_schema(self, name: str) -> Optional[ToolSchema]:
        """获取工具Schema"""
        tool = self._tools.get(name)
        return tool.schema if tool else None

    def get_all_tools(self) -> List[Tool]:
        """获取所有工具"""
        return list(self._tools.values())

    def get_tools_by_category(self, category: ToolCategory) -> List[Tool]:
        """按分类获取工具"""
        tool_names = self._categories.get(category, [])
        return [self._tools[name] for name in tool_names if name in self._tools]

    def get_tools_by_tags(self, tags: List[str]) -> List[Tool]:
        """按标签获取工具"""
        tool_names = set()
        for tag in tags:
            tool_names.update(self._tags.get(tag, []))
        return [self._tools[name] for name in tool_names if name in self._tools]

    def get_all_schemas(self) -> List[ToolSchema]:
        """获取所有工具Schema"""
        return [tool.schema for tool in self._tools.values()]

    def to_openai_format(self) -> List[dict]:
        """获取OpenAI格式的工具定义"""
        return [tool.to_openai_format() for tool in self._tools.values()]

    def get_categories(self) -> List[ToolCategory]:
        """获取所有分类"""
        return list(self._categories.keys())

    def parse_tool_call(self, raw_call: Union[dict, str]) -> tuple[str, dict]:
        """
        解析原生Tool Call

        Args:
            raw_call: 原始Tool Call

        Returns:
            (tool_name, arguments)
        """
        if isinstance(raw_call, str):
            # 尝试解析JSON字符串
            try:
                raw_call = json.loads(raw_call)
            except json.JSONDecodeError:
                raise ValueError(f"Invalid tool call format: {raw_call}")

        if "function" in raw_call:
            # OpenAI格式
            name = raw_call["function"]["name"]
            arguments = raw_call["function"].get("arguments", {})
            if isinstance(arguments, str):
                arguments = json.loads(arguments)
        elif "name" in raw_call:
            # 简化格式
            name = raw_call["name"]
            arguments = raw_call.get("arguments", {})
        else:
            raise ValueError(f"Invalid tool call format: {raw_call}")

        return name, arguments

    async def execute_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        db=None,
        **context
    ) -> ToolCallResult:
        """
        执行工具

        Args:
            tool_name: 工具名称
            arguments: 参数
            db: 数据库会话
            **context: 额外上下文

        Returns:
            ToolCallResult
        """
        start_time = datetime.now()

        tool = self._tools.get(tool_name)
        if not tool:
            return ToolCallResult(
                call_id="",
                tool_name=tool_name,
                success=False,
                result=None,
                error=f"Tool '{tool_name}' not found",
                duration_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )

        try:
            result = await tool.execute(arguments, db=db, **context)

            return ToolCallResult(
                call_id="",
                tool_name=tool_name,
                success=True,
                result=result,
                duration_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )

        except ToolValidationError as e:
            return ToolCallResult(
                call_id="",
                tool_name=tool_name,
                success=False,
                result=None,
                error=f"Validation error: {e.errors}",
                duration_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )
        except ToolExecutionError as e:
            return ToolCallResult(
                call_id="",
                tool_name=tool_name,
                success=False,
                result=None,
                error=str(e),
                duration_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )
        except Exception as e:
            logger.error(f"Tool execution failed: {tool_name}, error: {e}")
            return ToolCallResult(
                call_id="",
                tool_name=tool_name,
                success=False,
                result=None,
                error=str(e),
                duration_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )

    def list_tools(self) -> List[Dict[str, Any]]:
        """列出所有工具"""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "category": tool.category.value,
                "parameters": [p.model_dump() for p in tool.parameters]
            }
            for tool in self._tools.values()
        ]


# 创建全局工具注册表实例
tool_registry = ToolRegistry()
