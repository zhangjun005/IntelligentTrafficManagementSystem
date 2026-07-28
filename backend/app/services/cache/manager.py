"""
缓存管理器 (阶段 3 子任务 C - 2026-07-20)

> 从 app/services/cache_system.py 拆分而来。
  单例模式管理多个 DeviceCacheAdapter 实例。
"""
import asyncio
import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from app.services.cache.config import (
    CacheConfig,
    CacheStatus,
    DeviceCacheState,
    CacheStats,
)
from app.services.cache.backend import IStorageBackend
from app.services.cache.adapter import DeviceCacheAdapter


logger = logging.getLogger(__name__)


class CacheManager:
    """缓存管理器（单例）"""

    _instance: Optional["CacheManager"] = None
    _lock = asyncio.Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._adapters: Dict[str, DeviceCacheAdapter] = {}
        self._manager_lock = asyncio.Lock()
        self._storage_backend: Optional[IStorageBackend] = None
        self._global_observers: List[Callable] = []
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running = False
        self._initialized = True
        logger.info("CacheManager initialized")

    @classmethod
    def get_instance(cls) -> "CacheManager":
        return cls()

    def set_storage_backend(self, backend: IStorageBackend) -> None:
        self._storage_backend = backend

    async def start(self) -> None:
        if self._running:
            return

        if not self._storage_backend:
            raise RuntimeError("Storage backend not configured")

        await self._storage_backend.initialize()
        self._running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
        logger.info("CacheManager started")

    async def stop(self) -> None:
        if not self._running:
            return

        self._running = False
        if self._cleanup_task:
            self._cleanup_task.cancel()

        async with self._manager_lock:
            for device_id in list(self._adapters.keys()):
                await self._adapters[device_id].destroy()
            self._adapters.clear()

        logger.info("CacheManager stopped")

    async def get_or_create_adapter(
        self,
        device_id: str,
        flush_interval: int = CacheConfig.FLUSH_INTERVAL,
        idle_timeout: int = CacheConfig.IDLE_TIMEOUT
    ) -> DeviceCacheAdapter:
        async with self._manager_lock:
            if device_id in self._adapters:
                return self._adapters[device_id]

            if not self._storage_backend:
                raise RuntimeError("Storage backend not configured")

            adapter = DeviceCacheAdapter(
                device_id=device_id,
                storage_backend=self._storage_backend,
                flush_interval=flush_interval,
                idle_timeout=idle_timeout
            )
            adapter.add_observer(self._on_adapter_event)
            self._adapters[device_id] = adapter
            await adapter.start()
            logger.info(f"Created cache adapter for device: {device_id}")
            return adapter

    async def get_adapter(self, device_id: str) -> Optional[DeviceCacheAdapter]:
        async with self._manager_lock:
            return self._adapters.get(device_id)

    async def remove_adapter(self, device_id: str, force_flush: bool = True) -> bool:
        async with self._manager_lock:
            if device_id not in self._adapters:
                return False

            adapter = self._adapters[device_id]
            await adapter.stop(force_flush=force_flush)
            del self._adapters[device_id]
            logger.info(f"Removed cache adapter for device: {device_id}")
            return True

    async def add_data(
        self,
        device_id: str,
        data: Dict[str, Any],
        intersection_id: Optional[str] = None
    ) -> bool:
        adapter = await self.get_or_create_adapter(device_id)
        return await adapter.add(data=data, intersection_id=intersection_id)

    async def flush_device(self, device_id: str) -> bool:
        adapter = await self.get_adapter(device_id)
        if adapter:
            return await adapter.flush()
        return False

    async def flush_all(self) -> Dict[str, bool]:
        results = {}
        async with self._manager_lock:
            device_ids = list(self._adapters.keys())

        for device_id in device_ids:
            results[device_id] = await self.flush_device(device_id)

        return results

    async def get_device_state(self, device_id: str) -> Optional[DeviceCacheState]:
        adapter = await self.get_adapter(device_id)
        if adapter:
            return adapter.get_state()

        persisted = await self.get_persisted_device_state(device_id)
        if persisted:
            return persisted
        return None

    async def get_persisted_device_state(self, device_id: str) -> Optional[DeviceCacheState]:
        if not self._storage_backend:
            return None

        persisted = await self._storage_backend.get_device_status(device_id)
        if not persisted:
            return None
        return _device_state_from_record(persisted)

    async def get_all_states(self) -> List[DeviceCacheState]:
        states: Dict[str, DeviceCacheState] = {}
        async with self._manager_lock:
            for adapter in self._adapters.values():
                state = adapter.get_state()
                states[state.device_id] = state

        if self._storage_backend:
            for record in await self._storage_backend.list_device_statuses():
                if record["device_id"] not in states:
                    states[record["device_id"]] = _device_state_from_record(record)

        return list(states.values())

    async def get_stats(self) -> CacheStats:
        total_entries = 0
        active = 0
        idle = 0
        total_flushes = 0
        total_errors = 0

        all_states = await self.get_all_states()
        for state in all_states:
            total_entries += state.queue_size
            active += 1 if state.status == CacheStatus.ACTIVE else 0
            idle += 1 if state.status == CacheStatus.IDLE else 0
            total_flushes += state.flush_count
            total_errors += state.error_count

        memory_usage = total_entries * 500
        return CacheStats(
            total_devices=len(all_states),
            active_devices=active,
            idle_devices=idle,
            total_entries=total_entries,
            total_flushes=total_flushes,
            total_errors=total_errors,
            memory_usage_bytes=memory_usage,
        )

    async def batch_add(
        self,
        device_id: str,
        data_list: List[Dict[str, Any]],
        intersection_id: str = "default"
    ) -> int:
        adapter = await self.get_or_create_adapter(device_id)
        count = 0
        for data in data_list:
            if await adapter.add(data=data, intersection_id=intersection_id):
                count += 1
        return count

    async def _cleanup_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(CacheConfig.CLEANUP_INTERVAL * 5)
                if not self._running:
                    break

                async with self._manager_lock:
                    to_remove = []
                    for device_id, adapter in self._adapters.items():
                        if adapter._status == CacheStatus.CLOSED:
                            to_remove.append(device_id)

                    for device_id in to_remove:
                        del self._adapters[device_id]
                        logger.info(f"Cleaned up closed adapter for device: {device_id}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Cleanup error: {e}")

    def add_global_observer(self, callback: Callable) -> None:
        if callback not in self._global_observers:
            self._global_observers.append(callback)

    def remove_global_observer(self, callback: Callable) -> bool:
        if callback in self._global_observers:
            self._global_observers.remove(callback)
            return True
        return False

    def _on_adapter_event(self, device_id: str, event: str, data: Any) -> None:
        for callback in self._global_observers:
            try:
                callback(device_id, event, data)
            except Exception as e:
                logger.error(f"Global observer error: {e}")

        if event in ["status_changed", "flush_completed", "error"]:
            logger.debug(f"Adapter event: {device_id} - {event} - {data}")


# manager 模块私有 helpers (避免循环依赖)
def _device_state_from_record(record: Dict[str, Any]) -> DeviceCacheState:
    return DeviceCacheState(
        device_id=record["device_id"],
        status=CacheStatus(record["cache_status"]),
        queue_size=record["queue_size"],
        oldest_entry_time=_datetime_to_iso(record.get("oldest_entry_time")),
        newest_entry_time=_datetime_to_iso(record.get("newest_entry_time")),
        last_flush_time=_datetime_to_iso(record.get("last_flush_time")),
        last_activity_time=_datetime_to_iso(record.get("last_activity_time")),
        flush_count=record.get("flush_count", 0),
        error_count=record.get("error_count", 0),
        is_auto_flush_enabled=record.get("is_auto_flush_enabled", False),
    )


def _datetime_to_iso(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)
