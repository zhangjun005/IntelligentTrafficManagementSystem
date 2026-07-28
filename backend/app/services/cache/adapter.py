"""
设备级缓存适配器 (阶段 3 子任务 C - 2026-07-20)

> 从 app/services/cache_system.py 拆分而来。
  每个设备独立维护队列 + flush/idle 定时器 + 状态持久化。
"""
import asyncio
import logging
import time
from collections import deque
from datetime import datetime
from typing import Any, Callable, Deque, Dict, List, Optional

from app.services.cache.config import (
    CacheConfig,
    CacheStatus,
    CacheEntry,
    DeviceCacheState,
)
from app.services.cache.backend import IStorageBackend


logger = logging.getLogger(__name__)


class DeviceCacheAdapter:
    """单设备的缓存适配器（队列 + 定时 flush + idle 关闭 + 状态持久化）"""

    def __init__(
        self,
        device_id: str,
        storage_backend: IStorageBackend,
        flush_interval: int = CacheConfig.FLUSH_INTERVAL,
        idle_timeout: int = CacheConfig.IDLE_TIMEOUT,
        max_queue_size: int = CacheConfig.MAX_QUEUE_SIZE
    ):
        self.device_id = device_id
        self.storage_backend = storage_backend
        self.flush_interval = flush_interval
        self.idle_timeout = idle_timeout
        self.max_queue_size = max_queue_size

        self._queue: Deque[CacheEntry] = deque(maxlen=max_queue_size)
        self._status = CacheStatus.IDLE
        self._lock = asyncio.Lock()

        self._created_at = datetime.now()
        self._last_activity_time = time.time()
        self._last_flush_time: Optional[float] = None
        self._flush_count = 0
        self._error_count = 0
        self._sequence = 0

        self._flush_timer: Optional[asyncio.Task] = None
        self._idle_timer: Optional[asyncio.Task] = None
        self._running = False

        self._observers: List[Callable] = []

        logger.info(f"DeviceCacheAdapter created for device: {device_id}")

    async def add(
        self,
        data: Dict[str, Any],
        intersection_id: Optional[str] = None
    ) -> bool:
        async with self._lock:
            if not self._running:
                await self.start()

            entry = CacheEntry(
                device_id=self.device_id,
                intersection_id=intersection_id,
                timestamp=datetime.now(),
                data=data,
                sequence=self._sequence
            )
            self._sequence += 1

            self._queue.append(entry)
            self._last_activity_time = time.time()
            self._update_status(CacheStatus.ACTIVE)
            self._notify_observers("entry_added", entry)
            await self._persist_state_locked()
            return True

    async def flush(self) -> bool:
        async with self._lock:
            if not self._queue or self._status == CacheStatus.FLUSHING:
                return True

            self._update_status(CacheStatus.FLUSHING)
            entries = list(self._queue)
            self._queue.clear()
            await self._persist_state_locked()
            logger.info(f"Flushing {len(entries)} entries for device {self.device_id}")

        try:
            success = await self.storage_backend.flush(entries)

            async with self._lock:
                if success:
                    self._flush_count += 1
                    self._last_flush_time = time.time()
                    self._update_status(CacheStatus.ACTIVE if self._queue else CacheStatus.IDLE)
                    await self._persist_state_locked()
                    logger.info(f"Flush completed for device {self.device_id}")
                else:
                    for entry in reversed(entries):
                        self._queue.appendleft(entry)
                    self._error_count += 1
                    self._update_status(CacheStatus.ACTIVE)
                    await self._persist_state_locked()
                    logger.error(f"Flush failed for device {self.device_id}, data restored to queue")

                return success
        except Exception as e:
            async with self._lock:
                for entry in reversed(entries):
                    self._queue.appendleft(entry)
                self._error_count += 1
                self._update_status(CacheStatus.ACTIVE)
                await self._persist_state_locked()

            logger.error(f"Flush exception for device {self.device_id}: {e}")
            return False

    async def start(self) -> None:
        if self._running:
            return

        self._running = True
        self._flush_timer = asyncio.create_task(self._flush_loop())
        self._idle_timer = asyncio.create_task(self._idle_check_loop())
        await self._persist_state()
        logger.info(f"DeviceCacheAdapter started for device: {self.device_id}")

    async def stop(self, force_flush: bool = True) -> None:
        if not self._running:
            return

        self._running = False
        self._update_status(CacheStatus.CLOSING)
        await self._persist_state()

        if self._flush_timer:
            self._flush_timer.cancel()
        if self._idle_timer:
            self._idle_timer.cancel()

        if force_flush and self._queue:
            await self.flush()

        self._update_status(CacheStatus.CLOSED)
        await self._persist_state()
        logger.info(f"DeviceCacheAdapter stopped for device: {self.device_id}")

    async def destroy(self) -> None:
        await self.stop()
        async with self._lock:
            self._queue.clear()
            await self._persist_state_locked()
        self._observers.clear()

    async def _flush_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(self.flush_interval)
                if self._running and self._queue:
                    await self.flush()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Flush loop error: {e}")

    async def _idle_check_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(CacheConfig.CLEANUP_INTERVAL)
                if self._running:
                    idle_time = time.time() - self._last_activity_time
                    if idle_time >= self.idle_timeout and self._status == CacheStatus.IDLE:
                        logger.info(f"Device {self.device_id} idle timeout, closing cache")
                        await self.stop()
                        break
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Idle check error: {e}")

    def _update_status(self, status: CacheStatus) -> None:
        if self._status != status:
            old_status = self._status
            self._status = status
            self._notify_observers("status_changed", {
                "old_status": old_status.value,
                "new_status": status.value
            })

    def get_state(self) -> DeviceCacheState:
        return DeviceCacheState(
            device_id=self.device_id,
            status=self._status,
            queue_size=len(self._queue),
            oldest_entry_time=self._queue[0].timestamp.isoformat() if self._queue else None,
            newest_entry_time=self._queue[-1].timestamp.isoformat() if self._queue else None,
            last_flush_time=datetime.fromtimestamp(self._last_flush_time).isoformat() if self._last_flush_time else None,
            last_activity_time=datetime.fromtimestamp(self._last_activity_time).isoformat() if self._last_activity_time else None,
            flush_count=self._flush_count,
            error_count=self._error_count,
            is_auto_flush_enabled=self._running
        )

    async def _persist_state(self) -> None:
        async with self._lock:
            await self._persist_state_locked()

    async def _persist_state_locked(self) -> None:
        if hasattr(self.storage_backend, "upsert_device_status"):
            oldest_entry = self._queue[0].timestamp if self._queue else None
            newest_entry = self._queue[-1].timestamp if self._queue else None
            last_flush_time = datetime.fromtimestamp(self._last_flush_time) if self._last_flush_time else None
            last_activity_time = datetime.fromtimestamp(self._last_activity_time) if self._last_activity_time else None
            await self.storage_backend.upsert_device_status(
                device_id=self.device_id,
                cache_status=self._status.value,
                queue_size=len(self._queue),
                oldest_entry_time=oldest_entry,
                newest_entry_time=newest_entry,
                last_flush_time=last_flush_time,
                last_activity_time=last_activity_time,
                flush_count_increment=0,
                error_count_increment=0,
                is_auto_flush_enabled=self._running,
            )

    def add_observer(self, callback: Callable) -> None:
        if callback not in self._observers:
            self._observers.append(callback)

    def remove_observer(self, callback: Callable) -> bool:
        if callback in self._observers:
            self._observers.remove(callback)
            return True
        return False

    def _notify_observers(self, event: str, data: Any) -> None:
        for callback in self._observers:
            try:
                callback(self.device_id, event, data)
            except Exception as e:
                logger.error(f"Observer callback error: {e}")
