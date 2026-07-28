"""
Agent 结构化日志配置
集成 structlog，提供统一的日志格式和输出

功能：
1. 结构化JSON日志
2. 请求上下文追踪
3. 日志级别控制
4. 多输出目标支持
"""

import logging
import sys
import json
import traceback
from datetime import datetime
from typing import Any, Dict, Optional
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
import os

# Structlog导入
try:
    import structlog
    from structlog.types import EventDict, Processor
    STRUCTLOG_AVAILABLE = True
except ImportError:
    STRUCTLOG_AVAILABLE = False

# Context变量用于请求追踪
request_id_var: ContextVar[str] = ContextVar('request_id', default='')
session_id_var: ContextVar[str] = ContextVar('session_id', default='')
trace_id_var: ContextVar[str] = ContextVar('trace_id', default='')


class AgentLogProcessor:
    """
    Agent日志处理器

    为日志添加额外的上下文信息
    """

    def __init__(self, include_trace: bool = True):
        self.include_trace = include_trace

    def __call__(self, logger: logging.Logger, method: str, event_dict: EventDict) -> EventDict:
        # 添加时间戳
        if 'timestamp' not in event_dict:
            event_dict['timestamp'] = datetime.now().isoformat()

        # 添加日志级别
        event_dict['level'] = method.upper()

        # 添加请求上下文
        request_id = request_id_var.get()
        if request_id:
            event_dict['request_id'] = request_id

        session_id = session_id_var.get()
        if session_id:
            event_dict['session_id'] = session_id

        trace_id = trace_id_var.get()
        if trace_id and self.include_trace:
            event_dict['trace_id'] = trace_id

        # 添加服务信息
        event_dict['service'] = 'agent'
        event_dict['version'] = '1.0.0'

        # 处理异常
        if 'exception' in event_dict:
            event_dict['error'] = {
                'type': type(event_dict['exception']).__name__,
                'message': str(event_dict['exception']),
                'traceback': traceback.format_exc()
            }
            del event_dict['exception']

        return event_dict


class JSONRenderer:
    """JSON渲染器"""

    def __call__(self, logger: logging.Logger, method: str, event_dict: EventDict) -> str:
        # 移除特殊的_record和_name字段
        event_dict.pop('_record', None)
        event_dict.pop('_name', None)

        return json.dumps(event_dict, ensure_ascii=False, default=str)


def add_app_context(logger: logging.Logger, method: str, event_dict: EventDict) -> EventDict:
    """添加应用上下文"""
    event_dict['app'] = 'traffic-management'
    event_dict['component'] = 'agent'
    return event_dict


def setup_structlog(
    log_level: str = "INFO",
    log_file: Optional[str] = None,
    enable_json: bool = True
) -> None:
    """
    配置structlog

    Args:
        log_level: 日志级别
        log_file: 日志文件路径
        enable_json: 是否启用JSON格式
    """
    if not STRUCTLOG_AVAILABLE:
        # 回退到标准logging
        setup_basic_logging(log_level, log_file)
        return

    # 配置处理器链
    processors = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        AgentLogProcessor(),
        add_app_context,
    ]

    if enable_json:
        processors.append(JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    # 配置structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # 配置标准logging
    handlers = []

    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    handlers.append(console_handler)

    # 文件处理器
    if log_file:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5
        )
        handlers.append(file_handler)

    # 配置根日志器
    logging.basicConfig(
        format="%(message)s",
        level=getattr(logging, log_level.upper()),
        handlers=handlers,
        force=True
    )

    # 设置第三方库日志级别
    logging.getLogger("uvicorn").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def setup_basic_logging(log_level: str = "INFO", log_file: Optional[str] = None) -> None:
    """基础日志配置（无structlog时使用）"""

    class StructuredFormatter(logging.Formatter):
        """结构化格式器"""

        def format(self, record: logging.LogRecord) -> str:
            log_data = {
                'timestamp': datetime.now().isoformat(),
                'level': record.levelname,
                'logger': record.name,
                'message': record.getMessage(),
                'service': 'agent'
            }

            # 添加请求上下文
            request_id = request_id_var.get()
            if request_id:
                log_data['request_id'] = request_id

            session_id = session_id_var.get()
            if session_id:
                log_data['session_id'] = session_id

            # 添加异常信息
            if record.exc_info:
                log_data['error'] = {
                    'type': record.exc_info[0].__name__,
                    'message': str(record.exc_info[1])
                }

            return json.dumps(log_data, ensure_ascii=False, default=str)

    # 配置根日志器
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))

    # 清除现有处理器
    root_logger.handlers.clear()

    # 添加控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(StructuredFormatter())
    root_logger.addHandler(console_handler)

    # 添加文件处理器
    if log_file:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=10 * 1024 * 1024,
            backupCount=5
        )
        file_handler.setFormatter(StructuredFormatter())
        root_logger.addHandler(file_handler)


# ============ 日志工具函数 ============

def get_logger(name: str) -> logging.Logger:
    """获取logger实例"""
    if STRUCTLOG_AVAILABLE:
        return structlog.get_logger(name)
    return logging.getLogger(name)


def set_request_context(request_id: str, session_id: str = "", trace_id: str = "") -> None:
    """设置请求上下文"""
    request_id_var.set(request_id)
    session_id_var.set(session_id)
    trace_id_var.set(trace_id)


def clear_request_context() -> None:
    """清除请求上下文"""
    request_id_var.set('')
    session_id_var.set('')
    trace_id_var.set('')


class LogContext:
    """日志上下文管理器"""

    def __init__(self, request_id: str = "", session_id: str = "", trace_id: str = ""):
        self.request_id = request_id
        self.session_id = session_id
        self.trace_id = trace_id
        self.previous_request = None
        self.previous_session = None
        self.previous_trace = None

    def __enter__(self):
        self.previous_request = request_id_var.get()
        self.previous_session = session_id_var.get()
        self.previous_trace = trace_id_var.get()

        if self.request_id:
            request_id_var.set(self.request_id)
        if self.session_id:
            session_id_var.set(self.session_id)
        if self.trace_id:
            trace_id_var.set(self.trace_id)

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        request_id_var.set(self.previous_request or '')
        session_id_var.set(self.previous_session or '')
        trace_id_var.set(self.previous_trace or '')


# ============ 日志装饰器 ============

def log_entry_exit(logger: Optional[logging.Logger] = None):
    """
    函数入口/出口日志装饰器

    用法:
    @log_entry_exit()
    async def my_function():
        pass
    """
    def decorator(func):
        async def async_wrapper(*args, **kwargs):
            func_logger = logger or get_logger(func.__module__)
            func_logger.debug(f"Entering {func.__name__}", args=args, kwargs=kwargs)

            try:
                result = await func(*args, **kwargs)
                func_logger.debug(f"Exiting {func.__name__}", success=True)
                return result
            except Exception as e:
                func_logger.error(f"Exception in {func.__name__}", exception=e)
                raise

        def sync_wrapper(*args, **kwargs):
            func_logger = logger or get_logger(func.__module__)
            func_logger.debug(f"Entering {func.__name__}", args=args, kwargs=kwargs)

            try:
                result = func(*args, **kwargs)
                func_logger.debug(f"Exiting {func.__name__}", success=True)
                return result
            except Exception as e:
                func_logger.error(f"Exception in {func.__name__}", exception=e)
                raise

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


# ============ 预配置的日志器 ============

def get_agent_logger() -> logging.Logger:
    """获取Agent专用日志器"""
    return get_logger("agent")


def get_llm_logger() -> logging.Logger:
    """获取LLM调用日志器"""
    return get_logger("agent.llm")


def get_tool_logger() -> logging.Logger:
    """获取工具执行日志器"""
    return get_logger("agent.tool")


def get_middleware_logger() -> logging.Logger:
    """获取中间件日志器"""
    return get_logger("agent.middleware")
