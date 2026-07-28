"""
缓存子包 (阶段 3 子任务 C - 2026-07-20)

将原 984 行 cache_system.py 拆为 4 个职责单一子模块：
- config    配置/枚举/数据类
- backend   存储后端 (IStorageBackend + DatabaseStorageBackend)
- adapter   设备级缓存适配器
- manager   全局缓存管理器 (单例)
- distributed_lock  Redis 分布式锁 (从 rtsp_proxy 抽离)

外部仍可通过 from app.services.cache_system import X 访问（兼容壳）
"""
from app.services.cache.config import (
    CacheConfig,
    CacheStatus,
    CacheEntry,
    DeviceCacheState,
    CacheStats,
)
from app.services.cache.backend import (
    IStorageBackend,
    DatabaseStorageBackend,
    json_dumps,
)
from app.services.cache.adapter import DeviceCacheAdapter
from app.services.cache.manager import CacheManager
from app.services.cache.distributed_lock import DistributedLock

__all__ = [
    "CacheConfig",
    "CacheStatus",
    "CacheEntry",
    "DeviceCacheState",
    "CacheStats",
    "IStorageBackend",
    "DatabaseStorageBackend",
    "DeviceCacheAdapter",
    "CacheManager",
    "DistributedLock",
    "json_dumps",
]
