"""
Redis 模型存储服务
用于持久化保存预测模型
"""
import json
import logging
from typing import Dict, Optional, Any
import pickle

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)


class RedisModelStore:
    """Redis 模型存储器"""

    # Redis key 前缀
    GLOBAL_MODEL_KEY = "traffic:model:global"
    PRIVATE_MODEL_PREFIX = "traffic:model:private:"
    MODEL_META_KEY = "traffic:model:meta"
    SCHEDULER_TRAINING_KEY = "traffic:scheduler:last_training"
    PREDICTION_CACHE_PREFIX = "traffic:prediction:"
    REDIS_KEY_EXPIRE = 60 * 60 * 24 * 7  # 7天过期
    PREDICTION_CACHE_EXPIRE = 60 * 10  # 10分钟过期（与预测更新间隔一致）

    def __init__(self):
        self._redis: Optional[aioredis.Redis] = None

    async def get_redis(self) -> aioredis.Redis:
        """获取或创建 Redis 连接"""
        if self._redis is None:
            self._redis = await aioredis.from_url(
                settings.REDIS_URI,
                encoding="utf-8",
                decode_responses=False  # 需要处理二进制数据
            )
        return self._redis

    async def close(self):
        """关闭 Redis 连接"""
        if self._redis:
            await self._redis.close()
            self._redis = None

    async def save_global_model(self, model: Any, meta: Dict) -> bool:
        """
        保存全局模型到 Redis

        Args:
            model: LightGBM 模型对象
            meta: 模型元数据

        Returns:
            是否保存成功
        """
        try:
            redis = await self.get_redis()

            # 序列化模型
            model_data = pickle.dumps(model)
            meta_json = json.dumps(meta)

            # 使用管道批量写入
            pipe = redis.pipeline()
            pipe.set(self.GLOBAL_MODEL_KEY, model_data)
            pipe.set(f"{self.GLOBAL_MODEL_KEY}:meta", meta_json)
            pipe.expire(self.GLOBAL_MODEL_KEY, self.REDIS_KEY_EXPIRE)
            pipe.expire(f"{self.GLOBAL_MODEL_KEY}:meta", self.REDIS_KEY_EXPIRE)
            await pipe.execute()

            logger.info("全局模型已保存到 Redis")
            return True

        except Exception as e:
            logger.error(f"保存全局模型到 Redis 失败: {e}")
            return False

    async def load_global_model(self) -> tuple:
        """
        从 Redis 加载全局模型

        Returns:
            (model, meta) 或 (None, None)
        """
        try:
            redis = await self.get_redis()

            model_data = await redis.get(self.GLOBAL_MODEL_KEY)
            meta_json = await redis.get(f"{self.GLOBAL_MODEL_KEY}:meta")

            if not model_data:
                logger.info("Redis 中没有保存的全局模型")
                return None, None

            model = pickle.loads(model_data)
            meta = json.loads(meta_json) if meta_json else {}

            logger.info("从 Redis 加载全局模型成功")
            return model, meta

        except Exception as e:
            logger.error(f"从 Redis 加载全局模型失败: {e}")
            return None, None

    async def save_private_model(self, intersection_id: str, model: Any, meta: Dict) -> bool:
        """
        保存私有模型到 Redis

        Args:
            intersection_id: 路口ID
            model: LightGBM 模型对象
            meta: 模型元数据

        Returns:
            是否保存成功
        """
        try:
            redis = await self.get_redis()
            key = f"{self.PRIVATE_MODEL_PREFIX}{intersection_id}"
            meta_key = f"{key}:meta"

            # 序列化模型
            model_data = pickle.dumps(model)
            meta_json = json.dumps(meta)

            # 使用管道批量写入
            pipe = redis.pipeline()
            pipe.set(key, model_data)
            pipe.set(meta_key, meta_json)
            pipe.expire(key, self.REDIS_KEY_EXPIRE)
            pipe.expire(meta_key, self.REDIS_KEY_EXPIRE)
            await pipe.execute()

            logger.info(f"路口 {intersection_id} 私有模型已保存到 Redis")
            return True

        except Exception as e:
            logger.error(f"保存私有模型 {intersection_id} 到 Redis 失败: {e}")
            return False

    async def load_private_model(self, intersection_id: str) -> tuple:
        """
        从 Redis 加载私有模型

        Args:
            intersection_id: 路口ID

        Returns:
            (model, meta) 或 (None, None)
        """
        try:
            redis = await self.get_redis()
            key = f"{self.PRIVATE_MODEL_PREFIX}{intersection_id}"
            meta_key = f"{key}:meta"

            model_data = await redis.get(key)
            meta_json = await redis.get(meta_key)

            if not model_data:
                return None, None

            model = pickle.loads(model_data)
            meta = json.loads(meta_json) if meta_json else {}

            logger.info(f"从 Redis 加载路口 {intersection_id} 私有模型成功")
            return model, meta

        except Exception as e:
            logger.error(f"从 Redis 加载私有模型 {intersection_id} 失败: {e}")
            return None, None

    async def load_all_private_models(self) -> Dict[str, tuple]:
        """
        加载所有私有模型

        Returns:
            {intersection_id: (model, meta)}
        """
        try:
            redis = await self.get_redis()

            # 扫描所有私有模型 key
            private_models = {}
            async for key in redis.scan_iter(f"{self.PRIVATE_MODEL_PREFIX}*"):
                # 排除 meta key
                if key.endswith(b":meta"):
                    continue

                intersection_id = key.decode().replace(self.PRIVATE_MODEL_PREFIX, "")
                model, meta = await self.load_private_model(intersection_id)
                if model:
                    private_models[intersection_id] = (model, meta)

            logger.info(f"从 Redis 加载了 {len(private_models)} 个私有模型")
            return private_models

        except Exception as e:
            logger.error(f"从 Redis 加载私有模型失败: {e}")
            return {}

    async def delete_global_model(self) -> bool:
        """删除全局模型"""
        try:
            redis = await self.get_redis()
            await redis.delete(self.GLOBAL_MODEL_KEY, f"{self.GLOBAL_MODEL_KEY}:meta")
            logger.info("已删除 Redis 中的全局模型")
            return True
        except Exception as e:
            logger.error(f"删除全局模型失败: {e}")
            return False

    async def delete_private_model(self, intersection_id: str) -> bool:
        """删除私有模型"""
        try:
            redis = await self.get_redis()
            key = f"{self.PRIVATE_MODEL_PREFIX}{intersection_id}"
            await redis.delete(key, f"{key}:meta")
            logger.info(f"已删除 Redis 中的路口 {intersection_id} 私有模型")
            return True
        except Exception as e:
            logger.error(f"删除私有模型 {intersection_id} 失败: {e}")
            return False

    async def health_check(self) -> bool:
        """检查 Redis 连接"""
        try:
            redis = await self.get_redis()
            await redis.ping()
            return True
        except Exception as e:
            logger.error(f"Redis 连接检查失败: {e}")
            return False

    async def save_scheduler_training_status(self, status: Dict[str, Any]) -> bool:
        try:
            redis = await self.get_redis()
            await redis.set(self.SCHEDULER_TRAINING_KEY, json.dumps(status, default=str))
            return True
        except Exception as e:
            logger.error(f"保存训练调度状态失败: {e}")
            return False

    async def load_scheduler_training_status(self) -> Optional[Dict[str, Any]]:
        try:
            redis = await self.get_redis()
            value = await redis.get(self.SCHEDULER_TRAINING_KEY)
            return json.loads(value) if value else None
        except Exception as e:
            logger.error(f"读取训练调度状态失败: {e}")
            return None

    async def cache_predictions(self, intersection_id: str, predictions: list) -> bool:
        """
        缓存预测结果到 Redis

        Args:
            intersection_id: 路口ID
            predictions: 预测结果列表

        Returns:
            是否缓存成功
        """
        try:
            redis = await self.get_redis()
            key = f"{self.PREDICTION_CACHE_PREFIX}{intersection_id}"
            
            predictions_json = json.dumps(predictions, default=str)
            
            await redis.setex(key, self.PREDICTION_CACHE_EXPIRE, predictions_json)
            logger.debug(f"路口 {intersection_id} 预测结果已缓存，过期时间 {self.PREDICTION_CACHE_EXPIRE} 秒")
            return True

        except Exception as e:
            logger.error(f"缓存预测结果失败: {e}")
            return False

    async def get_cached_predictions(self, intersection_id: str) -> Optional[list]:
        """
        从 Redis 获取缓存的预测结果

        Args:
            intersection_id: 路口ID

        Returns:
            预测结果列表，或 None
        """
        try:
            redis = await self.get_redis()
            key = f"{self.PREDICTION_CACHE_PREFIX}{intersection_id}"
            
            predictions_json = await redis.get(key)
            
            if not predictions_json:
                return None

            predictions = json.loads(predictions_json)
            logger.debug(f"路口 {intersection_id} 预测结果已从缓存获取")
            return predictions

        except Exception as e:
            logger.error(f"获取缓存预测结果失败: {e}")
            return None


# 全局实例
redis_model_store = RedisModelStore()
