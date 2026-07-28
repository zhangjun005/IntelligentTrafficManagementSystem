"""
⚠️ [兼容壳] cache_system - 2026-07-20 阶段 3 子任务 C

原 984 行单文件已拆分为 app/services/cache/ 子包：
  - cache.config    - 配置/枚举/数据类
  - cache.backend   - 存储后端
  - cache.adapter   - 设备级适配器
  - cache.manager   - 全局缓存管理器

本壳仅做"重新导出全部"。阶段 4 完成后本壳将删除。

用法:
    # 新代码 (推荐)
    from app.services.cache import CacheManager, DatabaseStorageBackend

    # 旧代码 (兼容)
    from app.services.cache_system import CacheManager  # 仍可用
"""
import warnings as _w

_w.warn(
    "app.services.cache_system 已迁移至 app.services.cache 子包，请改用新路径",
    DeprecationWarning,
    stacklevel=2,
)

from app.services.cache import (
    CacheConfig,
    CacheStatus,
    CacheEntry,
    DeviceCacheState,
    CacheStats,
    IStorageBackend,
    DatabaseStorageBackend,
    DeviceCacheAdapter,
    CacheManager,
    json_dumps,
)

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
    "json_dumps",
]
