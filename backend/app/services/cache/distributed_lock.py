"""
分布式锁 (阶段 3 子任务 C.2 - 2026-07-20)

> 从 rtsp_proxy.py 内嵌的 DistributedLock 抽离到 cache 子包，
  避免在多个服务里重复实现同一份 Redis 锁逻辑。

设计：
- 同步接口 (兼容 threading.Lock: acquire/release/__enter__/__exit__)
- 命名锁 API: lock(name) 返回上下文管理器 (向后兼容 rtsp_proxy)
- Redis 不可用时自动降级为本地锁
- REDIS_URL 仍走环境变量 (settings 仅含分项配置)
"""
import logging
import os
import threading
from contextlib import contextmanager
from typing import Optional


logger = logging.getLogger(__name__)


class DistributedLock:
    """
    基于 Redis 的分布式锁，支持多容器部署

    使用方式：
        # 方式1: 作为全局锁（兼容原有 threading.Lock 接口）
        with self._lock:
            # 临界区

        # 方式2: 作为命名分布式锁（精确控制）
        with self._lock.lock("stream_001"):
            # 临界区
    """

    def __init__(
        self,
        redis_url: Optional[str] = None,
        lock_prefix: str = "app:lock:",
        default_timeout: float = 30.0,
    ):
        self.lock_prefix = lock_prefix
        self.default_timeout = default_timeout
        # REDIS_URL 完整 URL 仍走环境变量（settings 仅含分项配置）
        self._redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379")
        self._redis = None
        self._local_lock = threading.Lock()
        self._use_distributed = False
        self._owned_keys: set = set()

    def _get_redis(self):
        if self._redis is None:
            try:
                import redis
                self._redis = redis.from_url(self._redis_url, decode_responses=True)
                self._redis.ping()
                self._use_distributed = True
                logger.info("DistributedLock 已连接 Redis")
            except Exception as e:
                logger.warning(f"无法连接 Redis，将使用本地锁: {e}")
                self._redis = None
                self._use_distributed = False
        return self._redis

    def _get_default_key(self) -> str:
        return f"thread_{threading.current_thread().ident or 0}"

    def acquire(self, blocking: bool = True, timeout: Optional[float] = None) -> bool:
        if timeout is None:
            timeout = self.default_timeout

        key = self._get_default_key()

        if self._use_distributed:
            redis_conn = self._get_redis()
            if redis_conn:
                try:
                    acquired = redis_conn.set(
                        f"{self.lock_prefix}{key}",
                        "1",
                        nx=True,
                        ex=int(timeout)
                    )
                    if acquired:
                        self._owned_keys.add(key)
                    return bool(acquired)
                except Exception as e:
                    logger.error(f"Redis 分布式锁获取失败: {e}")

        # 回退到本地锁 — blocking=False 时不能传 timeout (Python 限制)
        if blocking:
            acquired = self._local_lock.acquire(blocking=blocking, timeout=timeout)
        else:
            acquired = self._local_lock.acquire(blocking=False)
        if acquired:
            self._owned_keys.add(key)
        return acquired

    def release(self):
        key = self._get_default_key()

        if self._use_distributed:
            redis_conn = self._get_redis()
            if redis_conn:
                try:
                    redis_conn.delete(f"{self.lock_prefix}{key}")
                    self._owned_keys.discard(key)
                    return
                except Exception as e:
                    logger.error(f"Redis 锁释放失败: {e}")

        try:
            self._local_lock.release()
            self._owned_keys.discard(key)
        except RuntimeError:
            pass

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()

    def lock(self, name: str):
        """命名分布式锁上下文管理器 (向后兼容)"""
        @contextmanager
        def _ctx():
            key = f"{self.lock_prefix}{name}"
            redis_conn = self._get_redis() if self._use_distributed else None
            acquired_via_redis = False
            if redis_conn:
                try:
                    if redis_conn.set(key, "1", nx=True, ex=int(self.default_timeout)):
                        acquired_via_redis = True
                except Exception as e:
                    logger.error(f"Redis 锁 {name} 获取失败: {e}")

            if not acquired_via_redis:
                self._local_lock.acquire()
            try:
                yield
            finally:
                if acquired_via_redis and redis_conn:
                    try:
                        redis_conn.delete(key)
                    except Exception:
                        pass
                else:
                    try:
                        self._local_lock.release()
                    except RuntimeError:
                        pass
        return _ctx()
