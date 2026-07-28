"""
车流数据缓存服务
使用 Redis 缓存车流查询结果，减少数据库压力
"""
import json
import hashlib
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.services.redis_model_store import redis_model_store

logger = logging.getLogger(__name__)


class TrafficCache:
    """车流数据 Redis 缓存"""
    
    # 缓存 key 前缀
    FLOW_PREFIX = "traffic:flow:"
    RECENT_PREFIX = "traffic:recent:"
    RECENT_ALL_PREFIX = "traffic:recent_all:"
    ROAD_FLOW_PREFIX = "traffic:road_flow:"
    TIMELINE_PREFIX = "traffic:timeline:"

    # 缓存过期时间（秒）
    FLOW_TTL = 30  # 30秒，用于实时查询
    RECENT_TTL = 30
    RECENT_ALL_TTL = 60  # 全局数据量较大，缓存稍长
    ROAD_FLOW_TTL = 60
    TIMELINE_TTL = 30  # 历史+预测时间轴，仅缓存历史部分（预测实时算）
    
    def _make_key(self, prefix: str, **kwargs) -> str:
        """生成缓存 key"""
        # 排序确保相同参数生成相同 key
        sorted_items = sorted(kwargs.items())
        key_data = json.dumps(sorted_items, sort_keys=True)
        key_hash = hashlib.md5(key_data.encode()).hexdigest()[:16]
        return f"{prefix}{key_hash}"
    
    def _serialize(self, data: Any) -> str:
        """序列化数据"""
        if hasattr(data, 'isoformat'):
            return data.isoformat()
        return data
    
    async def get(self, key: str) -> Optional[Dict]:
        """获取缓存"""
        try:
            redis = await redis_model_store.get_redis()
            data = await redis.get(key)
            if data:
                logger.debug(f"[TrafficCache] 命中: {key}")
                return json.loads(data)
            logger.debug(f"[TrafficCache] 未命中: {key}")
            return None
        except Exception as e:
            logger.warning(f"[TrafficCache] 获取缓存失败: {e}")
            return None
    
    async def set(self, key: str, data: Dict, ttl: int = 60) -> bool:
        """设置缓存"""
        try:
            redis = await redis_model_store.get_redis()
            # 序列化 datetime 对象
            serialized = self._serialize_data(data)
            await redis.setex(key, ttl, json.dumps(serialized, ensure_ascii=False))
            logger.debug(f"[TrafficCache] 已缓存: {key} (TTL: {ttl}s)")
            return True
        except Exception as e:
            logger.warning(f"[TrafficCache] 设置缓存失败: {e}")
            return False
    
    def _serialize_data(self, data: Any) -> Any:
        """递归序列化数据中的 datetime"""
        if isinstance(data, dict):
            return {k: self._serialize_data(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._serialize_data(item) for item in data]
        elif hasattr(data, 'isoformat'):
            return data.isoformat()
        return data
    
    async def delete(self, key: str) -> bool:
        """删除缓存"""
        try:
            redis = await redis_model_store.get_redis()
            await redis.delete(key)
            logger.debug(f"[TrafficCache] 已删除: {key}")
            return True
        except Exception as e:
            logger.warning(f"[TrafficCache] 删除缓存失败: {e}")
            return False
    
    async def invalidate_flow(self, intersection_id: Optional[str] = None, camera_id: Optional[str] = None):
        """失效车流相关缓存"""
        try:
            redis = await redis_model_store.get_redis()
            patterns = [
                f"{self.FLOW_PREFIX}*",
                f"{self.RECENT_PREFIX}*",
                f"{self.RECENT_ALL_PREFIX}*",
            ]
            if intersection_id:
                patterns.append(f"{self.RECENT_PREFIX}*{intersection_id}*")
            
            for pattern in patterns:
                cursor = 0
                while True:
                    cursor, keys = await redis.scan(cursor, match=pattern, count=100)
                    if keys:
                        await redis.delete(*keys)
                        logger.debug(f"[TrafficCache] 失效模式 {pattern}: {len(keys)} 个 key")
                    if cursor == 0:
                        break
        except Exception as e:
            logger.warning(f"[TrafficCache] 失效缓存失败: {e}")
    
    async def invalidate_road_flow(self, road_id: Optional[str] = None):
        """失效道路流量缓存"""
        try:
            redis = await redis_model_store.get_redis()
            pattern = f"{self.ROAD_FLOW_PREFIX}*" if road_id is None else f"{self.ROAD_FLOW_PREFIX}*{road_id}*"
            cursor = 0
            while True:
                cursor, keys = await redis.scan(cursor, match=pattern, count=100)
                if keys:
                    await redis.delete(*keys)
                    logger.debug(f"[TrafficCache] 失效道路缓存: {len(keys)} 个 key")
                if cursor == 0:
                    break
        except Exception as e:
            logger.warning(f"[TrafficCache] 失效道路缓存失败: {e}")
    
    # ========== 车流列表缓存 ==========
    
    async def get_flow_list(
        self, 
        intersection_id: Optional[str] = None, 
        camera_id: Optional[str] = None,
        skip: int = 0,
        limit: int = 100
    ) -> Optional[List[Dict]]:
        """获取缓存的车流列表"""
        key = self._make_key(
            self.FLOW_PREFIX,
            intersection_id=intersection_id,
            camera_id=camera_id,
            skip=skip,
            limit=limit
        )
        return await self.get(key)
    
    async def set_flow_list(
        self,
        data: List[Dict],
        intersection_id: Optional[str] = None,
        camera_id: Optional[str] = None,
        skip: int = 0,
        limit: int = 100
    ) -> bool:
        """缓存车流列表"""
        key = self._make_key(
            self.FLOW_PREFIX,
            intersection_id=intersection_id,
            camera_id=camera_id,
            skip=skip,
            limit=limit
        )
        return await self.set(key, {"items": data}, self.FLOW_TTL)
    
    # ========== 最近车流缓存 ==========
    
    async def get_recent_flow(
        self,
        intersection_id: str,
        hours: int = 24
    ) -> Optional[List[Dict]]:
        """获取缓存的最近车流"""
        key = self._make_key(
            self.RECENT_PREFIX,
            intersection_id=intersection_id,
            hours=hours
        )
        return await self.get(key)
    
    async def set_recent_flow(
        self,
        data: List[Dict],
        intersection_id: str,
        hours: int = 24
    ) -> bool:
        """缓存最近车流"""
        key = self._make_key(
            self.RECENT_PREFIX,
            intersection_id=intersection_id,
            hours=hours
        )
        return await self.set(key, {"items": data}, self.RECENT_TTL)
    
    # ========== 全量最近车流缓存 ==========
    
    async def get_recent_all_flow(
        self,
        hours: int = 24,
        intersection_id: Optional[str] = None
    ) -> Optional[List[Dict]]:
        """获取缓存的全量最近车流"""
        key = self._make_key(
            self.RECENT_ALL_PREFIX,
            hours=hours,
            intersection_id=intersection_id
        )
        return await self.get(key)
    
    async def set_recent_all_flow(
        self,
        data: List[Dict],
        hours: int = 24,
        intersection_id: Optional[str] = None
    ) -> bool:
        """缓存全量最近车流"""
        key = self._make_key(
            self.RECENT_ALL_PREFIX,
            hours=hours,
            intersection_id=intersection_id
        )
        return await self.set(key, {"items": data}, self.RECENT_ALL_TTL)
    
    # ========== 道路流量缓存 ==========
    
    async def get_road_flow(
        self,
        road_id: str,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        hours: Optional[int] = None
    ) -> Optional[Dict]:
        """获取缓存的道路流量"""
        key = self._make_key(
            self.ROAD_FLOW_PREFIX,
            road_id=road_id,
            start_time=start_time,
            end_time=end_time,
            hours=hours
        )
        return await self.get(key)
    
    async def set_road_flow(
        self,
        data: Dict,
        road_id: str,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        hours: Optional[int] = None
    ) -> bool:
        """缓存道路流量"""
        key = self._make_key(
            self.ROAD_FLOW_PREFIX,
            road_id=road_id,
            start_time=start_time,
            end_time=end_time,
            hours=hours
        )
        return await self.set(key, data, self.ROAD_FLOW_TTL)

    # ========== 历史+预测时间轴缓存 ==========

    async def get_timeline(
        self,
        intersection_id: str,
        past_hours: float,
        future_hours: float,
        anchor_window: str,
    ) -> Optional[Dict]:
        """获取时间轴缓存（仅命中历史部分；预测部分会被接口层覆盖为实时）

        anchor_window 是 5 分钟整点的字符串（如 "202607251500"），用于在
        同一 5 分钟窗口内复用缓存结果，避免每次请求都重算历史。
        """
        key = self._make_key(
            self.TIMELINE_PREFIX,
            intersection_id=intersection_id,
            past_hours=past_hours,
            future_hours=future_hours,
            anchor_window=anchor_window,
        )
        return await self.get(key)

    async def set_timeline(
        self,
        data: Dict,
        intersection_id: str,
        past_hours: float,
        future_hours: float,
        anchor_window: str,
    ) -> bool:
        """缓存时间轴（包含 history + metadata）"""
        key = self._make_key(
            self.TIMELINE_PREFIX,
            intersection_id=intersection_id,
            past_hours=past_hours,
            future_hours=future_hours,
            anchor_window=anchor_window,
        )
        return await self.set(key, data, self.TIMELINE_TTL)


# 全局缓存实例
traffic_cache = TrafficCache()
