"""
状态持久化优化模块
提供高效的Agent状态管理和持久化

功能：
1. 增量状态保存
2. 状态压缩
3. 批量写入
4. 状态快照
"""

import json
import logging
import time
import hashlib
from typing import Optional, Any, Dict, List, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import OrderedDict
import threading
import asyncio

from app.services.agent.memory.fallback_memory import FallbackMemoryWrapper

logger = logging.getLogger(__name__)


@dataclass
class StateDiff:
    """状态差异"""
    field: str
    old_value: Any
    new_value: Any
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


class StateManager:
    """
    状态管理器

    提供高效的Agent状态管理和持久化
    """

    def __init__(
        self,
        memory: FallbackMemoryWrapper,
        session_ttl: int = 3600,
        enable_compression: bool = True,
        enable_diff: bool = True
    ):
        self.memory = memory
        self.session_ttl = session_ttl
        self.enable_compression = enable_compression
        self.enable_diff = enable_diff

        # 内存缓存
        self._cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._cache_lock = threading.RLock()
        self._max_cache_size = 1000

        # 状态历史
        self._history: Dict[str, List[StateDiff]] = {}
        self._history_lock = threading.RLock()
        self._max_history_per_session = 100

        # 批量写入队列
        self._pending_writes: Dict[str, Dict[str, Any]] = {}
        self._write_lock = threading.Lock()

    def _get_cache_key(self, session_id: str) -> str:
        """获取缓存键"""
        return f"state:{session_id}"

    def _get_history_key(self, session_id: str) -> str:
        """获取历史键"""
        return f"state_history:{session_id}"

    async def save_state(
        self,
        session_id: str,
        state: Dict[str, Any],
        save_history: bool = True
    ) -> bool:
        """
        保存状态

        Args:
            session_id: 会话ID
            state: 状态数据
            save_history: 是否保存历史

        Returns:
            是否成功
        """
        try:
            # 如果启用diff，记录差异
            if self.enable_diff and session_id in self._cache:
                old_state = self._cache[session_id]
                diffs = self._compute_diff(old_state, state)

                if diffs and save_history:
                    await self._save_diffs(session_id, diffs)

            # 更新缓存
            with self._cache_lock:
                self._cache[session_id] = state.copy()
                self._cache.move_to_end(session_id)

                # 清理缓存
                while len(self._cache) > self._max_cache_size:
                    self._cache.popitem(last=False)

            # 序列化状态
            serialized = self._serialize_state(state)

            # 保存到内存
            cache_key = self._get_cache_key(session_id)
            await self.memory.set(cache_key, serialized, ttl=self.session_ttl)

            return True

        except Exception as e:
            logger.error(f"Failed to save state for session {session_id}: {e}")
            return False

    async def load_state(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        加载状态

        Args:
            session_id: 会话ID

        Returns:
            状态数据
        """
        # 先检查缓存
        with self._cache_lock:
            if session_id in self._cache:
                self._cache.move_to_end(session_id)
                return self._cache[session_id].copy()

        # 从内存加载
        cache_key = self._get_cache_key(session_id)
        try:
            serialized = await self.memory.get(cache_key)
            if not serialized:
                return None

            state = self._deserialize_state(serialized)

            # 更新缓存
            with self._cache_lock:
                self._cache[session_id] = state
                self._cache.move_to_end(session_id)

            return state

        except Exception as e:
            logger.error(f"Failed to load state for session {session_id}: {e}")
            return None

    async def delete_state(self, session_id: str) -> bool:
        """删除状态"""
        try:
            # 从缓存删除
            with self._cache_lock:
                self._cache.pop(session_id, None)

            # 从内存删除
            cache_key = self._get_cache_key(session_id)
            await self.memory.delete(cache_key)

            # 删除历史
            history_key = self._get_history_key(session_id)
            await self.memory.delete(history_key)

            return True

        except Exception as e:
            logger.error(f"Failed to delete state for session {session_id}: {e}")
            return False

    def _compute_diff(
        self,
        old_state: Dict[str, Any],
        new_state: Dict[str, Any]
    ) -> List[StateDiff]:
        """计算状态差异"""
        diffs = []

        # 检查新增和修改的字段
        for key, new_value in new_state.items():
            old_value = old_state.get(key)

            if old_value != new_value:
                diffs.append(StateDiff(
                    field=key,
                    old_value=old_value,
                    new_value=new_value
                ))

        # 检查删除的字段
        for key in old_state:
            if key not in new_state:
                diffs.append(StateDiff(
                    field=key,
                    old_value=old_state[key],
                    new_value=None
                ))

        return diffs

    async def _save_diffs(self, session_id: str, diffs: List[StateDiff]):
        """保存差异历史"""
        with self._history_lock:
            if session_id not in self._history:
                self._history[session_id] = []

            # 添加差异
            self._history[session_id].extend(diffs)

            # 限制历史长度
            if len(self._history[session_id]) > self._max_history_per_session:
                self._history[session_id] = self._history[session_id][-self._max_history_per_session:]

            # 保存到内存
            history_key = self._get_history_key(session_id)
            history_data = [
                {"field": d.field, "old_value": d.old_value, "new_value": d.new_value, "timestamp": d.timestamp}
                for d in self._history[session_id]
            ]
            await self.memory.set(
                history_key,
                json.dumps(history_data, ensure_ascii=False),
                ttl=self.session_ttl * 2
            )

    async def get_state_history(
        self,
        session_id: str,
        limit: int = 50
    ) -> List[StateDiff]:
        """获取状态历史"""
        with self._history_lock:
            if session_id in self._history:
                return self._history[session_id][-limit:]

        # 从内存加载
        history_key = self._get_history_key(session_id)
        try:
            serialized = await self.memory.get(history_key)
            if not serialized:
                return []

            history_data = json.loads(serialized)
            diffs = [StateDiff(**d) for d in history_data[-limit:]]

            # 更新内存缓存
            with self._history_lock:
                self._history[session_id] = diffs

            return diffs

        except Exception as e:
            logger.error(f"Failed to get state history for session {session_id}: {e}")
            return []

    def _serialize_state(self, state: Dict[str, Any]) -> str:
        """序列化状态"""
        if not self.enable_compression:
            return json.dumps(state, ensure_ascii=False, default=str)

        # 创建可序列化副本
        serializable = self._make_serializable(state)

        # 检查是否需要压缩（状态太大时）
        json_str = json.dumps(serializable, ensure_ascii=False, default=str)

        # 简单压缩：移除空格和换行
        if len(json_str) > 10000:
            compressed = self._compress_json(json_str)
            return f"__compressed__:{compressed}"

        return json_str

    def _deserialize_state(self, serialized: str) -> Dict[str, Any]:
        """反序列化状态"""
        if serialized.startswith("__compressed__:"):
            compressed = serialized[14:]
            json_str = self._decompress_json(compressed)
            return json.loads(json_str, object_hook=self._json_object_hook)

        return json.loads(serialized, object_hook=self._json_object_hook)

    def _compress_json(self, json_str: str) -> str:
        """压缩JSON字符串"""
        import zlib
        compressed = zlib.compress(json_str.encode('utf-8'))
        import base64
        return base64.b64encode(compressed).decode('ascii')

    def _decompress_json(self, compressed: str) -> str:
        """解压JSON字符串"""
        import zlib
        import base64
        compressed_bytes = base64.b64decode(compressed.encode('ascii'))
        return zlib.decompress(compressed_bytes).decode('utf-8')

    def _make_serializable(self, obj: Any) -> Any:
        """转换为可序列化对象"""
        if obj is None:
            return None
        elif isinstance(obj, (str, int, float, bool)):
            return obj
        elif isinstance(obj, list):
            return [self._make_serializable(item) for item in obj]
        elif isinstance(obj, dict):
            return {k: self._make_serializable(v) for k, v in obj.items()}
        elif hasattr(obj, 'to_dict'):
            return self._make_serializable(obj.to_dict())
        elif hasattr(obj, '__dict__'):
            return self._make_serializable(obj.__dict__)
        elif isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, (set, frozenset)):
            return list(obj)
        else:
            return str(obj)

    def _json_object_hook(self, d: dict) -> dict:
        """JSON对象钩子"""
        # 尝试解析ISO格式日期
        for key, value in d.items():
            if isinstance(value, str) and len(value) == 28 and value[10] == 'T':
                try:
                    d[key] = datetime.fromisoformat(value)
                except:
                    pass
        return d

    def get_cache_stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        with self._cache_lock:
            total_sessions = len(self._cache)
            return {
                "cached_sessions": total_sessions,
                "max_cache_size": self._max_cache_size,
                "cache_usage_ratio": total_sessions / max(1, self._max_cache_size)
            }


class BatchStateWriter:
    """
    批量状态写入器

    合并多个状态写入，减少I/O操作
    """

    def __init__(
        self,
        state_manager: StateManager,
        batch_size: int = 10,
        flush_interval: float = 1.0
    ):
        self.state_manager = state_manager
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        self._pending: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._last_flush = time.time()
        self._running = False
        self._task: Optional[asyncio.Task] = None

    async def save_state(
        self,
        session_id: str,
        state: Dict[str, Any]
    ):
        """
        异步保存状态（批量）

        Args:
            session_id: 会话ID
            state: 状态数据
        """
        with self._lock:
            self._pending[session_id] = state.copy()

            # 检查是否需要立即刷新
            if len(self._pending) >= self.batch_size:
                await self._flush()

    async def _flush(self):
        """刷新所有待写入的状态"""
        if not self._pending:
            return

        pending = self._pending.copy()
        self._pending.clear()
        self._last_flush = time.time()

        # 批量写入，记录失败的任务
        tasks = [
            self.state_manager.save_state(session_id, state, save_history=False)
            for session_id, state in pending.items()
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 处理失败的任务，将它们重新放回待写入队列
        failed_count = 0
        for (session_id, state), result in zip(pending.items(), results):
            if isinstance(result, Exception):
                logger.error(f"Failed to save state for {session_id}: {result}")
                self._pending[session_id] = state  # 重新放回
                failed_count += 1

        if failed_count > 0:
            logger.warning(f"Batch write failed for {failed_count}/{len(pending)} states")

    async def start(self):
        """启动定期刷新"""
        self._running = True
        self._task = asyncio.create_task(self._periodic_flush())

    async def stop(self):
        """停止刷新"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self._flush()

    async def _periodic_flush(self):
        """定期刷新任务"""
        while self._running:
            await asyncio.sleep(self.flush_interval)

            with self._lock:
                elapsed = time.time() - self._last_flush

            if elapsed >= self.flush_interval:
                await self._flush()


# 全局状态管理器
_state_manager: Optional[StateManager] = None


async def get_state_manager() -> StateManager:
    """获取全局状态管理器"""
    global _state_manager
    if _state_manager is None:
        from app.services.agent.memory import get_memory_wrapper
        memory = await get_memory_wrapper()
        _state_manager = StateManager(memory)
    return _state_manager
