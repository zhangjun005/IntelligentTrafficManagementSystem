"""
Agent 通用工具函数
提供统一的时间、格式化等工具
"""

from datetime import datetime, timezone
from typing import Optional, Any
import uuid
import hashlib


def now_utc() -> datetime:
    """
    获取当前UTC时间

    推荐使用此函数获取当前时间，确保时区一致性
    """
    return datetime.now(timezone.utc)


def now_local() -> datetime:
    """
    获取当前本地时间

    用于日志和显示目的
    """
    return datetime.now()


def datetime_to_iso(dt: Optional[datetime]) -> Optional[str]:
    """
    将datetime转换为ISO格式字符串

    Args:
        dt: datetime对象

    Returns:
        ISO格式字符串或None
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def iso_to_datetime(iso_str: Optional[str]) -> Optional[datetime]:
    """
    将ISO格式字符串转换为datetime

    Args:
        iso_str: ISO格式字符串

    Returns:
        datetime对象或None
    """
    if iso_str is None:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def generate_trace_id(prefix: str = "trace") -> str:
    """
    生成追踪ID

    Args:
        prefix: ID前缀

    Returns:
        唯一追踪ID
    """
    return f"{prefix}-{uuid.uuid4().hex[:16]}"


def generate_session_id() -> str:
    """
    生成会话ID

    Returns:
        唯一会话ID
    """
    return str(uuid.uuid4())


def hash_text(text: str) -> str:
    """
    计算文本的MD5哈希

    Args:
        text: 输入文本

    Returns:
        MD5哈希（16字符）
    """
    return hashlib.md5(text.encode()).hexdigest()[:16]


def truncate_text(text: str, max_length: int, suffix: str = "...") -> str:
    """
    截断文本

    Args:
        text: 输入文本
        max_length: 最大长度
        suffix: 截断后缀

    Returns:
        截断后的文本
    """
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def safe_dict_get(d: dict, *keys: Any, default: Any = None) -> Any:
    """
    安全获取嵌套字典值

    Args:
        d: 字典
        *keys: 嵌套键
        default: 默认值

    Returns:
        嵌套值或默认值
    """
    result = d
    for key in keys:
        if isinstance(result, dict):
            result = result.get(key)
        else:
            return default
        if result is None:
            return default
    return result


def merge_dicts(*dicts: Optional[dict]) -> dict:
    """
    合并多个字典

    Args:
        *dicts: 要合并的字典

    Returns:
        合并后的字典
    """
    result = {}
    for d in dicts:
        if d:
            result.update(d)
    return result


def format_duration_ms(ms: int) -> str:
    """
    格式化毫秒为可读字符串

    Args:
        ms: 毫秒数

    Returns:
        格式化字符串，如 "1.5s", "250ms"
    """
    if ms >= 1000:
        return f"{ms / 1000:.2f}s"
    return f"{ms}ms"


def calculate_duration_minutes(start_time: datetime, end_time: Optional[datetime] = None) -> float:
    """
    计算持续时间（分钟）

    Args:
        start_time: 开始时间
        end_time: 结束时间，默认为当前时间

    Returns:
        持续分钟数
    """
    if end_time is None:
        end_time = now_utc()

    # 确保时区一致
    if start_time.tzinfo is None:
        start_time = start_time.replace(tzinfo=timezone.utc)
    if end_time.tzinfo is None:
        end_time = end_time.replace(tzinfo=timezone.utc)

    delta = end_time - start_time
    return round(delta.total_seconds() / 60, 1)
