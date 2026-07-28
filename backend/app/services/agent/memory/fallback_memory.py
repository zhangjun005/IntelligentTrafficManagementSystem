"""
记忆系统降级方案
Redis → 内存 → 简单存储 → null

实现多级降级策略，确保系统在Redis不可用时仍能工作
"""

import logging
from typing import Optional, Any, List, Set
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from collections import OrderedDict
import threading
import json
import asyncio

logger = logging.getLogger(__name__)


class MemoryBackend(ABC):
    """记忆后端抽象基类"""

    @abstractmethod
    async def get(self, key: str) -> Optional[str]:
        """获取值"""
        pass

    @abstractmethod
    async def set(self, key: str, value: str, ttl: int = None) -> bool:
        """设置值"""
        pass

    @abstractmethod
    async def delete(self, key: str) -> bool:
        """删除值"""
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """检查键是否存在"""
        pass

    @abstractmethod
    async def lpush(self, key: str, value: str) -> int:
        """列表左边插入"""
        pass

    @abstractmethod
    async def lrange(self, key: str, start: int, end: int) -> List[str]:
        """获取列表范围"""
        pass

    @abstractmethod
    async def ltrim(self, key: str, start: int, end: int) -> bool:
        """裁剪列表"""
        pass

    @abstractmethod
    async def expire(self, key: str, ttl: int) -> bool:
        """设置过期时间"""
        pass

    @abstractmethod
    async def sadd(self, key: str, value: str) -> int:
        """集合添加"""
        pass

    @abstractmethod
    async def smembers(self, key: str) -> Set[str]:
        """获取集合所有成员"""
        pass

    @abstractmethod
    async def srem(self, key: str, value: str) -> int:
        """集合移除"""
        pass

    @abstractmethod
    async def ping(self) -> bool:
        """健康检查"""
        pass


class InMemoryBackend(MemoryBackend):
    """
    内存后端 - Redis降级方案

    使用有序字典实现，支持过期淘汰和LRU
    """

    def __init__(self, max_size: int = 10000):
        self._data: OrderedDict[str, tuple[str, Optional[datetime]]] = OrderedDict()
        self._lock = threading.RLock()
        self._max_size = max_size
        self._hits = 0
        self._misses = 0

    async def get(self, key: str) -> Optional[str]:
        with self._lock:
            if key in self._data:
                value, expiry = self._data[key]
                if expiry and datetime.now() > expiry:
                    del self._data[key]
                    self._misses += 1
                    return None
                self._hits += 1
                self._data.move_to_end(key)
                return value
            self._misses += 1
            return None

    async def set(self, key: str, value: str, ttl: int = None) -> bool:
        with self._lock:
            expiry = datetime.now() + timedelta(seconds=ttl) if ttl else None
            self._data[key] = (value, expiry)
            self._data.move_to_end(key)
            self._cleanup()
            return True

    async def delete(self, key: str) -> bool:
        with self._lock:
            if key in self._data:
                del self._data[key]
                return True
            return False

    async def exists(self, key: str) -> bool:
        with self._lock:
            if key in self._data:
                value, expiry = self._data[key]
                if expiry and datetime.now() > expiry:
                    del self._data[key]
                    return False
                return True
            return False

    async def lpush(self, key: str, value: str) -> int:
        with self._lock:
            list_key = f"_list:{key}"
            if list_key not in self._data:
                self._data[list_key] = ([], None)
            items, _ = self._data[list_key]
            items.insert(0, value)
            self._data[list_key] = (items, None)
            self._cleanup()
            return len(items)

    async def lrange(self, key: str, start: int, end: int) -> List[str]:
        with self._lock:
            list_key = f"_list:{key}"
            if list_key in self._data:
                items, _ = self._data[list_key]
                if end < 0:
                    return items[start:]
                return items[start:end+1]
            return []

    async def ltrim(self, key: str, start: int, end: int) -> bool:
        with self._lock:
            list_key = f"_list:{key}"
            if list_key in self._data:
                items, _ = self._data[list_key]
                self._data[list_key] = (items[start:end+1], None)
                return True
            return False

    async def expire(self, key: str, ttl: int) -> bool:
        with self._lock:
            if key in self._data:
                value, _ = self._data[key]
                expiry = datetime.now() + timedelta(seconds=ttl)
                self._data[key] = (value, expiry)
                return True
            return False

    async def sadd(self, key: str, value: str) -> int:
        with self._lock:
            set_key = f"_set:{key}"
            if set_key not in self._data:
                self._data[set_key] = (set(), None)
            items, _ = self._data[set_key]
            before = len(items)
            items.add(value)
            self._data[set_key] = (items, None)
            self._cleanup()
            return len(items) - before

    async def smembers(self, key: str) -> Set[str]:
        with self._lock:
            set_key = f"_set:{key}"
            if set_key in self._data:
                items, _ = self._data[set_key]
                return items.copy()
            return set()

    async def srem(self, key: str, value: str) -> int:
        with self._lock:
            set_key = f"_set:{key}"
            if set_key in self._data:
                items, _ = self._data[set_key]
                if value in items:
                    items.remove(value)
                    self._data[set_key] = (items, None)
                    return 1
            return 0

    async def ping(self) -> bool:
        """健康检查"""
        try:
            await self.set("_health_check", "ok", ttl=10)
            return await self.get("_health_check") == "ok"
        except Exception:
            return False

    def _cleanup(self):
        """清理过期和超量数据"""
        now = datetime.now()

        expired = [k for k, (_, exp) in list(self._data.items())
                   if exp and now > exp]
        for k in expired:
            del self._data[k]

        while len(self._data) > self._max_size:
            self._data.popitem(last=False)

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._lock:
            total = self._hits + self._misses
            return {
                "backend": "in_memory",
                "size": len(self._data),
                "max_size": self._max_size,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": self._hits / total if total > 0 else 0
            }

    def clear(self):
        """清空所有数据"""
        with self._lock:
            self._data.clear()


class NullBackend(MemoryBackend):
    """
    空后端 - 最终降级方案

    所有操作记录日志但不实际存储
    """

    async def get(self, key: str) -> Optional[str]:
        logger.warning(f"[NullBackend] GET {key} - not stored")
        return None

    async def set(self, key: str, value: str, ttl: int = None) -> bool:
        logger.warning(f"[NullBackend] SET {key} = {value[:50]}... (not stored)")
        return True

    async def delete(self, key: str) -> bool:
        logger.warning(f"[NullBackend] DELETE {key}")
        return True

    async def exists(self, key: str) -> bool:
        return False

    async def lpush(self, key: str, value: str) -> int:
        logger.warning(f"[NullBackend] LPUSH {key}")
        return 0

    async def lrange(self, key: str, start: int, end: int) -> List[str]:
        logger.warning(f"[NullBackend] LRANGE {key}")
        return []

    async def ltrim(self, key: str, start: int, end: int) -> bool:
        return True

    async def expire(self, key: str, ttl: int) -> bool:
        return False

    async def sadd(self, key: str, value: str) -> int:
        logger.warning(f"[NullBackend] SADD {key}")
        return 0

    async def smembers(self, key: str) -> Set[str]:
        return set()

    async def srem(self, key: str, value: str) -> int:
        return 0

    async def ping(self) -> bool:
        return True

    def get_stats(self) -> dict:
        return {"backend": "null", "size": 0}


class FallbackMemoryWrapper:
    """
    记忆系统包装器 - 实现多级降级

    使用策略：
    1. 优先使用Redis
    2. Redis不可用时降级到内存
    3. 内存也失败时降级到空操作（记录日志）
    """

    def __init__(self):
        self._backends: List[tuple[MemoryBackend, str, int]] = []
        self._current_backend: Optional[MemoryBackend] = None
        self._primary_backend: Optional[MemoryBackend] = None
        self._degraded = False
        self._degraded_reason: Optional[str] = None
        self._degraded_at: Optional[str] = None

    def add_backend(self, backend: MemoryBackend, name: str, priority: int = 0):
        """添加后端

        Args:
            backend: 内存后端实例
            name: 后端名称
            priority: 优先级，数字越大优先级越高
        """
        self._backends.append((backend, name, priority))
        self._backends.sort(key=lambda x: -x[2])

    async def initialize(self) -> bool:
        """初始化 - 尝试连接后端"""
        for backend, name, priority in self._backends:
            try:
                if await backend.ping():
                    self._primary_backend = backend
                    self._current_backend = backend
                    logger.info(f"Memory backend '{name}' (priority={priority}) initialized successfully")
                    return True
            except Exception as e:
                logger.warning(f"Memory backend '{name}' failed: {e}")

        # 所有后端都失败，使用空后端
        logger.warning("All memory backends failed, using null backend")
        self._current_backend = NullBackend()
        self._degraded = True
        self._degraded_reason = "all_backends_failed"
        self._degraded_at = datetime.now().isoformat()
        return False

    def get_current_backend_name(self) -> str:
        """获取当前后端名称"""
        if self._current_backend:
            return type(self._current_backend).__name__
        return "none"

    def is_degraded(self) -> bool:
        """是否处于降级状态"""
        return self._degraded

    def get_degraded_status(self) -> dict:
        """获取降级状态"""
        return {
            "degraded": self._degraded,
            "reason": self._degraded_reason,
            "degraded_at": self._degraded_at,
            "current_backend": self.get_current_backend_name(),
            "primary_backend": type(self._primary_backend).__name__ if self._primary_backend else None,
            "available_backends": len(self._backends)
        }

    async def _handle_backend_failure(self, error: str):
        """处理后端失败，尝试降级"""
        if self._degraded and isinstance(self._current_backend, NullBackend):
            return

        logger.warning(f"Memory backend failed: {error}, attempting fallback...")

        current_idx = -1
        for i, (backend, _, _) in enumerate(self._backends):
            if backend == self._current_backend:
                current_idx = i
                break

        for i in range(current_idx + 1, len(self._backends)):
            backend, name, _ = self._backends[i]
            try:
                if await backend.ping():
                    old_backend_name = self.get_current_backend_name()
                    self._current_backend = backend
                    self._degraded = True
                    self._degraded_reason = f"fallback_to_{name}"
                    self._degraded_at = datetime.now().isoformat()
                    logger.info(f"Fallbacked from '{old_backend_name}' to memory backend: {name}")
                    return
            except Exception as e2:
                logger.warning(f"Backend '{name}' also failed: {e2}")

        self._degraded = True
        self._degraded_reason = "no_fallback_available"
        self._degraded_at = datetime.now().isoformat()
        self._current_backend = NullBackend()
        logger.error("Cannot fallback, using null backend")

    async def get(self, key: str) -> Optional[str]:
        """获取值"""
        try:
            return await self._current_backend.get(key)
        except Exception as e:
            await self._handle_backend_failure(str(e))
            return None

    async def set(self, key: str, value: str, ttl: int = None) -> bool:
        """设置值"""
        try:
            return await self._current_backend.set(key, value, ttl)
        except Exception as e:
            await self._handle_backend_failure(str(e))
            return False

    async def delete(self, key: str) -> bool:
        """删除值"""
        try:
            return await self._current_backend.delete(key)
        except Exception as e:
            await self._handle_backend_failure(str(e))
            return False

    async def exists(self, key: str) -> bool:
        """检查键是否存在"""
        try:
            return await self._current_backend.exists(key)
        except Exception:
            return False

    async def lpush(self, key: str, value: str) -> int:
        """列表左边插入"""
        try:
            return await self._current_backend.lpush(key, value)
        except Exception as e:
            await self._handle_backend_failure(str(e))
            return 0

    async def lrange(self, key: str, start: int, end: int) -> List[str]:
        """获取列表范围"""
        try:
            return await self._current_backend.lrange(key, start, end)
        except Exception:
            return []

    async def ltrim(self, key: str, start: int, end: int) -> bool:
        """裁剪列表"""
        try:
            return await self._current_backend.ltrim(key, start, end)
        except Exception:
            return False

    async def expire(self, key: str, ttl: int) -> bool:
        """设置过期时间"""
        try:
            return await self._current_backend.expire(key, ttl)
        except Exception:
            return False

    async def sadd(self, key: str, value: str) -> int:
        """集合添加"""
        try:
            return await self._current_backend.sadd(key, value)
        except Exception:
            return 0

    async def smembers(self, key: str) -> Set[str]:
        """获取集合所有成员"""
        try:
            return await self._current_backend.smembers(key)
        except Exception:
            return set()

    async def srem(self, key: str, value: str) -> int:
        """集合移除"""
        try:
            return await self._current_backend.srem(key, value)
        except Exception:
            return 0

    async def recover_primary(self) -> bool:
        """尝试恢复主后端"""
        if self._primary_backend and not self._degraded:
            return True

        if self._primary_backend:
            try:
                if await self._primary_backend.ping():
                    self._current_backend = self._primary_backend
                    self._degraded = False
                    self._degraded_reason = None
                    self._degraded_at = None
                    logger.info("Recovered primary memory backend")
                    return True
            except Exception as e:
                logger.warning(f"Failed to recover primary backend: {e}")

        return False

    def get_all_backend_stats(self) -> List[dict]:
        """获取所有后端的统计信息"""
        stats = []
        for backend, name, priority in self._backends:
            try:
                backend_stats = backend.get_stats()
                backend_stats["name"] = name
                backend_stats["priority"] = priority
                backend_stats["is_current"] = backend == self._current_backend
                stats.append(backend_stats)
            except Exception:
                pass
        return stats

    # ---- 高层 API（供 agent 直接调用，缺失时不要抛 AttributeError）----

    async def get_conversation_context(self, session_id: str, limit: int = 10) -> str:
        """获取会话历史上下文，**返回字符串**（供 prompt 拼接用）。

        原 agent_executor._load_context 直接 `context_data["history"] = await get_conversation_context(...)`
        然后传给 _build_system_prompt 当字符串拼接，所以必须返回 str。
        """
        try:
            backend = self._current_backend
            if backend is None:
                return ""
            raw = await backend.lrange(f"conv:{session_id}", 0, limit - 1)
            lines: List[str] = []
            for item in raw:
                try:
                    obj = json.loads(item)
                    role = obj.get("role", "?")
                    content = obj.get("content", "")
                    lines.append(f"[{role}] {content}")
                except Exception:
                    continue
            return "\n".join(lines)
        except Exception as e:
            logger.warning(f"get_conversation_context fallback: {e}")
            return ""

    async def find_similar_patterns(
        self,
        pattern_type: str = "default",
        current_context: Optional[dict] = None,
        top_k: int = 5,
        query: Optional[str] = None,
        limit: int = 5,
        **kwargs,
    ) -> List[dict]:
        """查找相似历史模式（兼容多种调用签名）。

        实际调用方（agent_executor._load_context）传 kwargs：
            pattern_type, current_context, top_k
        这里全部用 keyword + 兜底 **kwargs，
        降级时返回空列表，不抛异常。
        """
        try:
            backend = self._current_backend
            if backend is None:
                return []
            ctx = current_context or {}
            q = query or (ctx.get("query", "") if isinstance(ctx, dict) else "")
            k = top_k or limit
            key = f"patterns:{pattern_type}:{hash(q) & 0xFFFFFFFF}"
            raw = await backend.lrange(key, 0, k - 1)
            out: List[dict] = []
            for item in raw:
                try:
                    out.append(json.loads(item))
                except Exception:
                    continue
            return out
        except Exception as e:
            logger.warning(f"find_similar_patterns fallback: {e}")
            return []

    async def save_successful_pattern(
        self,
        pattern_type: str = "default",
        problem_context: Optional[dict] = None,
        solution: Optional[dict] = None,
        success_metrics: Optional[dict] = None,
        **kwargs,
    ) -> bool:
        """保存成功模式（降级时返回 False，不抛异常）。"""
        try:
            backend = self._current_backend
            if backend is None or isinstance(backend, NullBackend):
                return False
            payload = json.dumps(
                {
                    "pattern_type": pattern_type,
                    "problem_context": problem_context or {},
                    "solution": solution or {},
                    "success_metrics": success_metrics or {},
                    "ts": datetime.now().isoformat(),
                },
                ensure_ascii=False,
            )
            key = f"patterns:{pattern_type}"
            await backend.lpush(key, payload)
            await backend.ltrim(key, 0, 99)
            return True
        except Exception as e:
            logger.warning(f"save_successful_pattern fallback: {e}")
            return False

    async def add_conversation(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: Optional[dict] = None,
    ) -> bool:
        """记录一条对话。降级时返回 False（不抛异常）。"""
        try:
            backend = self._current_backend
            if backend is None or isinstance(backend, NullBackend):
                return False
            payload = json.dumps(
                {"role": role, "content": content, "ts": datetime.now().isoformat(), "metadata": metadata or {}},
                ensure_ascii=False,
            )
            await backend.lpush(f"conv:{session_id}", payload)
            await backend.ltrim(f"conv:{session_id}", 0, 99)
            return True
        except Exception as e:
            logger.warning(f"add_conversation fallback: {e}")
            return False


class RedisBackend(MemoryBackend):
    """
    Redis后端 - 异步Redis封装
    """

    def __init__(self, redis_url: str):
        self._redis_url = redis_url
        self._redis = None

    async def _get_redis(self):
        """获取或创建Redis连接"""
        if self._redis is None:
            import redis.asyncio as aioredis
            self._redis = await aioredis.from_url(
                self._redis_url,
                encoding="utf-8",
                decode_responses=False
            )
        return self._redis

    async def get(self, key: str) -> Optional[str]:
        redis = await self._get_redis()
        value = await redis.get(key)
        if value:
            return value.decode() if isinstance(value, bytes) else value
        return None

    async def set(self, key: str, value: str, ttl: int = None) -> bool:
        redis = await self._get_redis()
        if ttl:
            await redis.setex(key, ttl, value)
        else:
            await redis.set(key, value)
        return True

    async def delete(self, key: str) -> bool:
        redis = await self._get_redis()
        result = await redis.delete(key)
        return result > 0

    async def exists(self, key: str) -> bool:
        redis = await self._get_redis()
        return await redis.exists(key) > 0

    async def lpush(self, key: str, value: str) -> int:
        redis = await self._get_redis()
        return await redis.lpush(key, value)

    async def lrange(self, key: str, start: int, end: int) -> List[str]:
        redis = await self._get_redis()
        values = await redis.lrange(key, start, end)
        return [v.decode() if isinstance(v, bytes) else v for v in values]

    async def ltrim(self, key: str, start: int, end: int) -> bool:
        redis = await self._get_redis()
        await redis.ltrim(key, start, end)
        return True

    async def expire(self, key: str, ttl: int) -> bool:
        redis = await self._get_redis()
        return await redis.expire(key, ttl)

    async def sadd(self, key: str, value: str) -> int:
        redis = await self._get_redis()
        return await redis.sadd(key, value)

    async def smembers(self, key: str) -> Set[str]:
        redis = await self._get_redis()
        members = await redis.smembers(key)
        return {m.decode() if isinstance(m, bytes) else m for m in members}

    async def srem(self, key: str, value: str) -> int:
        redis = await self._get_redis()
        return await redis.srem(key, value)

    async def ping(self) -> bool:
        try:
            redis = await self._get_redis()
            return await redis.ping()
        except Exception:
            return False

    def get_stats(self) -> dict:
        return {"backend": "redis", "url": self._redis_url}


# 全局实例
_memory_wrapper: Optional[FallbackMemoryWrapper] = None


async def get_memory_wrapper() -> FallbackMemoryWrapper:
    """获取全局记忆包装器"""
    global _memory_wrapper
    if _memory_wrapper is None:
        from app.core.config import settings

        _memory_wrapper = FallbackMemoryWrapper()

        # 添加Redis后端（高优先级）
        redis_backend = RedisBackend(settings.REDIS_URI)
        _memory_wrapper.add_backend(redis_backend, "redis", priority=100)

        # 添加内存后端（降级用）
        memory_backend = InMemoryBackend(max_size=5000)
        _memory_wrapper.add_backend(memory_backend, "memory", priority=50)

        # 初始化
        await _memory_wrapper.initialize()

    return _memory_wrapper


async def close_memory_wrapper():
    """关闭记忆包装器"""
    global _memory_wrapper
    if _memory_wrapper:
        _memory_wrapper = None
