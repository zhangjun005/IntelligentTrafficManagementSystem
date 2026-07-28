"""
缓存配置与状态枚举 (阶段 3 子任务 C - 2026-07-20)

> 从 app/services/cache_system.py 拆分而来。
  CacheConfig 数值已与 app.constants.cache 同步兜底。
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from app.constants.cache import (
    CACHE_FLUSH_INTERVAL,
    CACHE_IDLE_TIMEOUT,
    CACHE_MAX_QUEUE_SIZE,
    CACHE_BATCH_SIZE,
    CACHE_CLEANUP_INTERVAL,
)


class CacheConfig:
    """缓存运行时配置（与 constants.cache 同步）"""
    FLUSH_INTERVAL = CACHE_FLUSH_INTERVAL
    IDLE_TIMEOUT = CACHE_IDLE_TIMEOUT
    MAX_QUEUE_SIZE = CACHE_MAX_QUEUE_SIZE
    BATCH_SIZE = CACHE_BATCH_SIZE
    CLEANUP_INTERVAL = CACHE_CLEANUP_INTERVAL


class CacheStatus(Enum):
    """缓存生命周期状态"""
    IDLE = "idle"
    ACTIVE = "active"
    FLUSHING = "flushing"
    CLOSING = "closing"
    CLOSED = "closed"


@dataclass
class CacheEntry:
    """单条缓存记录"""
    device_id: str
    intersection_id: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    data: Dict[str, Any] = field(default_factory=dict)
    sequence: int = 0
    retry_count: int = 0


@dataclass
class DeviceCacheState:
    """设备缓存状态（用于监控）"""
    device_id: str
    status: CacheStatus
    queue_size: int
    oldest_entry_time: Optional[str]
    newest_entry_time: Optional[str]
    last_flush_time: Optional[str]
    last_activity_time: Optional[str]
    flush_count: int
    error_count: int
    is_auto_flush_enabled: bool


@dataclass
class CacheStats:
    """缓存全局统计"""
    total_devices: int
    active_devices: int
    idle_devices: int
    total_entries: int
    total_flushes: int
    total_errors: int
    memory_usage_bytes: int
