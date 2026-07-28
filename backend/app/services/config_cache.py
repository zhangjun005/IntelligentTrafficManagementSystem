"""
配置数据 Redis 缓存服务
用于缓存路口、道路、设备等相对稳定的配置数据
"""
import json
import logging
from typing import Any, Dict, List, Optional

from app.services.redis_model_store import redis_model_store

logger = logging.getLogger(__name__)


class ConfigCache:
    """配置数据 Redis 缓存"""

    # 缓存 key 前缀
    INTERSECTIONS_PREFIX = "config:intersections"
    ROADS_PREFIX = "config:roads"
    DEVICES_PREFIX = "config:devices"

    # 缓存过期时间（秒）
    INTERSECTIONS_TTL = 300  # 5分钟
    ROADS_TTL = 300  # 5分钟
    DEVICES_TTL = 120  # 2分钟

    async def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        try:
            redis = await redis_model_store.get_redis()
            data = await redis.get(key)
            if data:
                logger.debug(f"[ConfigCache] 命中: {key}")
                return json.loads(data)
            logger.debug(f"[ConfigCache] 未命中: {key}")
            return None
        except Exception as e:
            logger.warning(f"[ConfigCache] 获取缓存失败: {e}")
            return None

    async def set(self, key: str, data: Any, ttl: int = 300) -> bool:
        """设置缓存"""
        try:
            redis = await redis_model_store.get_redis()
            serialized = self._serialize_data(data)
            await redis.setex(key, ttl, json.dumps(serialized, ensure_ascii=False))
            logger.debug(f"[ConfigCache] 已缓存: {key} (TTL: {ttl}s)")
            return True
        except Exception as e:
            logger.warning(f"[ConfigCache] 设置缓存失败: {e}")
            return False

    def _serialize_data(self, data: Any, depth: int = 0) -> Any:
        """递归序列化数据（带深度限制防止递归）"""
        from decimal import Decimal
        # 防止无限递归
        if depth > 10:
            return str(data)
        
        if isinstance(data, dict):
            return {k: self._serialize_data(v, depth + 1) for k, v in data.items()}
        elif isinstance(data, (list, tuple)):
            return [self._serialize_data(item, depth + 1) for item in data]
        elif isinstance(data, Decimal):
            return float(data)
        elif isinstance(data, str):
            return data
        elif isinstance(data, (int, float, bool, type(None))):
            return data
        elif hasattr(data, 'isoformat'):
            return data.isoformat()
        elif hasattr(data, 'model_dump'):
            return self._serialize_data(data.model_dump(), depth + 1)
        elif hasattr(data, '__dict__'):
            # 过滤私有属性
            result = {}
            for k, v in data.__dict__.items():
                if not k.startswith('_') and not hasattr(v, '__call__'):
                    try:
                        result[k] = self._serialize_data(v, depth + 1)
                    except:
                        result[k] = str(v)
            return result
        else:
            try:
                json.dumps(data)
                return data
            except:
                return str(data)

    async def delete(self, key: str) -> bool:
        """删除缓存"""
        try:
            redis = await redis_model_store.get_redis()
            await redis.delete(key)
            logger.debug(f"[ConfigCache] 已删除: {key}")
            return True
        except Exception as e:
            logger.warning(f"[ConfigCache] 删除缓存失败: {e}")
            return False

    async def invalidate_by_prefix(self, prefix: str) -> int:
        """按前缀失效缓存，返回删除的 key 数量"""
        try:
            redis = await redis_model_store.get_redis()
            count = 0
            cursor = 0
            while True:
                cursor, keys = await redis.scan(cursor, match=f"{prefix}*", count=100)
                if keys:
                    await redis.delete(*keys)
                    count += len(keys)
                if cursor == 0:
                    break
            logger.info(f"[ConfigCache] 已失效 {prefix}* : {count} 个 key")
            return count
        except Exception as e:
            logger.warning(f"[ConfigCache] 失效缓存失败: {e}")
            return 0

    # ========== 路口缓存 ==========

    def _make_intersections_key(self, **kwargs) -> str:
        """生成路口缓存 key"""
        if not kwargs or all(v is None for v in kwargs.values()):
            return f"{self.INTERSECTIONS_PREFIX}:all"
        params = sorted((k, v) for k, v in kwargs.items() if v is not None)
        params_str = "_".join(f"{k}={v}" for k, v in params)
        return f"{self.INTERSECTIONS_PREFIX}:{params_str}"

    async def get_intersections(
        self,
        skip: int = 0,
        limit: int = 100,
        intersection_type: Optional[str] = None,
        status: Optional[str] = None
    ) -> Optional[Dict]:
        """获取缓存的路口列表"""
        key = self._make_intersections_key(
            skip=skip,
            limit=limit,
            intersection_type=intersection_type,
            status=status
        )
        return await self.get(key)

    async def set_intersections(
        self,
        data: Dict,
        skip: int = 0,
        limit: int = 100,
        intersection_type: Optional[str] = None,
        status: Optional[str] = None
    ) -> bool:
        """缓存路口列表"""
        key = self._make_intersections_key(
            skip=skip,
            limit=limit,
            intersection_type=intersection_type,
            status=status
        )
        return await self.set(key, data, self.INTERSECTIONS_TTL)

    async def invalidate_intersections(self) -> int:
        """失效所有路口缓存"""
        return await self.invalidate_by_prefix(self.INTERSECTIONS_PREFIX)

    # ========== 道路缓存 ==========

    def _make_roads_key(self, **kwargs) -> str:
        """生成道路缓存 key"""
        if not kwargs or all(v is None for v in kwargs.values()):
            return f"{self.ROADS_PREFIX}:all"
        params = sorted((k, v) for k, v in kwargs.items() if v is not None)
        params_str = "_".join(f"{k}={v}" for k, v in params)
        return f"{self.ROADS_PREFIX}:{params_str}"

    async def get_roads(
        self,
        skip: int = 0,
        limit: int = 100,
        road_type: Optional[str] = None,
        status: Optional[str] = None,
        intersection_id: Optional[str] = None
    ) -> Optional[List[Dict]]:
        """获取缓存的道路列表"""
        key = self._make_roads_key(
            skip=skip,
            limit=limit,
            road_type=road_type,
            status=status,
            intersection_id=intersection_id
        )
        return await self.get(key)

    async def set_roads(
        self,
        data: List[Dict],
        skip: int = 0,
        limit: int = 100,
        road_type: Optional[str] = None,
        status: Optional[str] = None,
        intersection_id: Optional[str] = None
    ) -> bool:
        """缓存道路列表"""
        key = self._make_roads_key(
            skip=skip,
            limit=limit,
            road_type=road_type,
            status=status,
            intersection_id=intersection_id
        )
        return await self.set(key, data, self.ROADS_TTL)

    async def invalidate_roads(self) -> int:
        """失效所有道路缓存"""
        return await self.invalidate_by_prefix(self.ROADS_PREFIX)

    # ========== 设备缓存 ==========

    def _make_devices_key(self, **kwargs) -> str:
        """生成设备缓存 key"""
        if not kwargs or all(v is None for v in kwargs.values()):
            return f"{self.DEVICES_PREFIX}:all"
        params = sorted((k, v) for k, v in kwargs.items() if v is not None)
        params_str = "_".join(f"{k}={v}" for k, v in params)
        return f"{self.DEVICES_PREFIX}:{params_str}"

    async def get_devices(
        self,
        skip: int = 0,
        limit: int = 100,
        status: Optional[str] = None,
        device_type: Optional[str] = None
    ) -> Optional[Dict]:
        """获取缓存的设备列表"""
        key = self._make_devices_key(
            skip=skip,
            limit=limit,
            status=status,
            device_type=device_type
        )
        return await self.get(key)

    async def set_devices(
        self,
        data: Dict,
        skip: int = 0,
        limit: int = 100,
        status: Optional[str] = None,
        device_type: Optional[str] = None
    ) -> bool:
        """缓存设备列表"""
        key = self._make_devices_key(
            skip=skip,
            limit=limit,
            status=status,
            device_type=device_type
        )
        return await self.set(key, data, self.DEVICES_TTL)

    async def invalidate_devices(self) -> int:
        """失效所有设备缓存"""
        return await self.invalidate_by_prefix(self.DEVICES_PREFIX)

    async def invalidate_all(self) -> Dict[str, int]:
        """失效所有配置缓存"""
        return {
            "intersections": await self.invalidate_intersections(),
            "roads": await self.invalidate_roads(),
            "devices": await self.invalidate_devices()
        }


# 全局缓存实例
config_cache = ConfigCache()
