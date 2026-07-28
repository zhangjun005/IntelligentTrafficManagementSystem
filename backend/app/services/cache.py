"""
缓存服务
提供简单的内存缓存/Redis缓存功能
"""
import asyncio
import hashlib
import json
from datetime import datetime, timedelta
from typing import Any, Optional
import logging

logger = logging.getLogger(__name__)


class CacheEntry:
    """缓存条目"""
    def __init__(self, value: Any, ttl: int = 60):
        self.value = value
        self.expires_at = datetime.now() + timedelta(seconds=ttl)
    
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at


class SimpleCache:
    """
    简单的内存缓存实现
    适用于单实例部署，生产环境建议使用 Redis
    """
    
    def __init__(self):
        self._cache: dict[str, CacheEntry] = {}
        self._lock = asyncio.Lock()
    
    def _make_key(self, prefix: str, *args, **kwargs) -> str:
        """生成缓存键"""
        key_data = f"{prefix}:{args}:{sorted(kwargs.items())}"
        return hashlib.md5(key_data.encode()).hexdigest()
    
    async def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        async with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            if entry.is_expired():
                del self._cache[key]
                return None
            return entry.value
    
    async def set(self, key: str, value: Any, ttl: int = 60) -> None:
        """设置缓存值"""
        async with self._lock:
            self._cache[key] = CacheEntry(value, ttl)
    
    async def delete(self, key: str) -> None:
        """删除缓存"""
        async with self._lock:
            self._cache.pop(key, None)
    
    async def clear(self, pattern: Optional[str] = None) -> None:
        """清除缓存"""
        async with self._lock:
            if pattern is None:
                self._cache.clear()
            else:
                keys_to_delete = [k for k in self._cache.keys() if pattern in k]
                for key in keys_to_delete:
                    del self._cache[key]
    
    async def get_or_compute(
        self, 
        key: str, 
        compute_fn, 
        ttl: int = 60,
        *args, 
        **kwargs
    ) -> Any:
        """
        获取缓存或计算并存入缓存
        如果缓存存在且未过期，直接返回
        否则调用 compute_fn 计算结果并缓存
        """
        cached = await self.get(key)
        if cached is not None:
            logger.debug(f"[Cache] 命中: {key[:16]}...")
            return cached
        
        logger.debug(f"[Cache] 未命中: {key[:16]}..., 正在计算...")
        result = await compute_fn(*args, **kwargs)
        await self.set(key, result, ttl)
        return result


# 全局缓存实例
_cache = SimpleCache()


async def get_cached_aggregated_stats(
    intersection_id: Optional[str],
    hours: int,
    group_by: str,
    db_session
) -> dict:
    """
    获取聚合统计数据（带缓存）
    """
    cache_key = _cache._make_key(
        "aggregated_stats",
        intersection_id=intersection_id,
        hours=hours,
        group_by=group_by
    )
    
    async def compute_stats():
        # 动态导入避免循环依赖
        from app.api.api_v1.endpoints.traffic import get_aggregated_flow_stats
        from fastapi import Depends
        from app.core import deps
        
        # 重新计算统计数据
        result = await get_aggregated_flow_stats(
            db=db_session,
            intersection_id=intersection_id,
            hours=hours,
            group_by=group_by
        )
        return result
    
    return await _cache.get_or_compute(
        cache_key,
        compute_stats,
        ttl=60,  # 缓存60秒
        intersection_id=intersection_id,
        hours=hours,
        group_by=group_by,
        db_session=db_session
    )


async def invalidate_aggregated_cache(intersection_id: Optional[str] = None):
    """
    使聚合统计缓存失效
    """
    if intersection_id:
        # 只清除特定路口的缓存（通过前缀匹配）
        await _cache.clear(pattern=f"aggregated_stats:{intersection_id}")
    else:
        # 清除所有聚合统计缓存
        await _cache.clear(pattern="aggregated_stats")
    
    logger.info(f"[Cache] 缓存已失效: intersection_id={intersection_id}")


# 导出缓存实例
cache = _cache
