"""
缓存常量

> 阶段 4 修复 (2026-07-21): 与 settings 真源对齐
  业务代码应通过 settings 读取，本模块兜底重新导出。
"""
from app.core.config import settings


# 缓存刷新间隔（秒）— 业务侧应从 settings.CACHE_FLUSH_INTERVAL 读取
CACHE_FLUSH_INTERVAL: int = settings.CACHE_FLUSH_INTERVAL
# 缓存空闲超时（秒）
CACHE_IDLE_TIMEOUT: int = settings.CACHE_IDLE_TIMEOUT
# 缓存队列最大长度
CACHE_MAX_QUEUE_SIZE: int = settings.CACHE_MAX_QUEUE_SIZE
# 缓存批量写入大小
CACHE_BATCH_SIZE: int = settings.CACHE_BATCH_SIZE
# 缓存清理间隔（秒）
CACHE_CLEANUP_INTERVAL: int = settings.CACHE_CLEANUP_INTERVAL
