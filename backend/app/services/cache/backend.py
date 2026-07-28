"""
存储后端 (阶段 3 子任务 C - 2026-07-20)

> 从 app/services/cache_system.py 拆分而来。
  实现: IStorageBackend 接口 + DatabaseStorageBackend (PostgreSQL 落盘)
"""
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

import logging

from app.services.cache.config import CacheEntry, CacheStatus


logger = logging.getLogger(__name__)


class IStorageBackend(ABC):
    """存储后端接口 (PostgreSQL / MongoDB / Redis / 文件等)"""

    @abstractmethod
    async def flush(self, entries: List[CacheEntry]) -> bool:
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        pass

    @abstractmethod
    async def get_device_status(self, device_id: str) -> Optional[Dict[str, Any]]:
        pass

    @abstractmethod
    async def list_device_statuses(self) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def initialize(self) -> None:
        pass


class DatabaseStorageBackend(IStorageBackend):
    """数据库存储后端 (PostgreSQL 落盘 + 聚合写 traffic_flow_data)"""

    def __init__(self, db_session_factory: Optional[sessionmaker] = None):
        self.db_session_factory = db_session_factory

    async def initialize(self) -> None:
        if not self.db_session_factory:
            return

        async with self.db_session_factory() as session:
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS cache_device_status (
                    device_id VARCHAR(50) PRIMARY KEY,
                    cache_status VARCHAR(20) NOT NULL,
                    queue_size INTEGER NOT NULL DEFAULT 0,
                    oldest_entry_time TIMESTAMP WITH TIME ZONE,
                    newest_entry_time TIMESTAMP WITH TIME ZONE,
                    last_flush_time TIMESTAMP WITH TIME ZONE,
                    last_activity_time TIMESTAMP WITH TIME ZONE,
                    flush_count INTEGER NOT NULL DEFAULT 0,
                    error_count INTEGER NOT NULL DEFAULT 0,
                    is_auto_flush_enabled BOOLEAN NOT NULL DEFAULT TRUE,
                    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS cache_flush_batches (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    device_id VARCHAR(50) NOT NULL,
                    intersection_id VARCHAR(50),
                    entry_count INTEGER NOT NULL,
                    aggregated_data JSONB NOT NULL,
                    raw_entries JSONB NOT NULL,
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_cache_flush_batches_device_id
                ON cache_flush_batches(device_id)
            """))
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_cache_flush_batches_created_at
                ON cache_flush_batches(created_at)
            """))
            await session.commit()

    async def flush(self, entries: List[CacheEntry]) -> bool:
        if not entries:
            return True

        try:
            by_intersection: Dict[str, List[CacheEntry]] = {}
            for entry in entries:
                int_id = entry.intersection_id or "_no_intersection"
                by_intersection.setdefault(int_id, []).append(entry)

            logger.info(f"Flushing {len(entries)} entries to {len(by_intersection)} intersections")

            for int_id, int_entries in by_intersection.items():
                int_entries.sort(key=lambda e: e.timestamp)
                aggregated_data = self._aggregate_data(int_entries)
                await self._write_to_db(
                    device_id=int_entries[0].device_id,
                    intersection_id=int_id if int_id != "_no_intersection" else None,
                    entries=int_entries,
                    aggregated=aggregated_data
                )
                logger.info(f"  [{int_id}] {len(int_entries)} entries aggregated and written")

            if self.db_session_factory:
                latest_entry = max(entries, key=lambda e: e.timestamp)
                await self.upsert_device_status(
                    device_id=latest_entry.device_id,
                    cache_status=CacheStatus.IDLE.value,
                    queue_size=0,
                    oldest_entry_time=None,
                    newest_entry_time=None,
                    last_flush_time=datetime.now(),
                    last_activity_time=latest_entry.timestamp,
                    flush_count_increment=1,
                    error_count_increment=0,
                    is_auto_flush_enabled=True,
                )

            return True
        except Exception as e:
            logger.error(f"Database flush error: {e}")
            raise

    def _aggregate_data(self, entries: List[CacheEntry]) -> Dict[str, Any]:
        if not entries:
            return {}

        total_counts = []
        avg_speeds = []

        for entry in entries:
            data = entry.data
            if "detection_data" in data:
                dd = data["detection_data"]
                if "total_count" in dd:
                    total_counts.append(dd["total_count"])
                if "avg_speed" in dd:
                    avg_speeds.append(dd["avg_speed"])

        return {
            "entry_count": len(entries),
            "time_range": {
                "start": entries[0].timestamp.isoformat(),
                "end": entries[-1].timestamp.isoformat()
            },
            "total_count_sum": sum(total_counts) if total_counts else 0,
            "total_count_avg": sum(total_counts) / len(total_counts) if total_counts else 0,
            "avg_speed_avg": sum(avg_speeds) / len(avg_speeds) if avg_speeds else 0,
            "raw_data_count": len(entries)
        }

    async def _write_to_db(
        self,
        device_id: str,
        intersection_id: Optional[str],
        entries: List[CacheEntry],
        aggregated: Dict[str, Any]
    ) -> None:
        if not self.db_session_factory:
            logger.debug(f"  [DB Write skipped] device={device_id}, intersection={intersection_id}")
            return

        raw_entries = [
            {
                "device_id": entry.device_id,
                "intersection_id": entry.intersection_id,
                "timestamp": entry.timestamp.isoformat(),
                "data": entry.data,
                "sequence": entry.sequence,
                "retry_count": entry.retry_count,
            }
            for entry in entries
        ]

        async with self.db_session_factory() as session:
            await session.execute(text("""
                INSERT INTO cache_flush_batches (
                    device_id,
                    intersection_id,
                    entry_count,
                    aggregated_data,
                    raw_entries
                ) VALUES (
                    :device_id,
                    :intersection_id,
                    :entry_count,
                    CAST(:aggregated_data AS JSONB),
                    CAST(:raw_entries AS JSONB)
                )
            """), {
                "device_id": device_id,
                "intersection_id": intersection_id,
                "entry_count": len(entries),
                "aggregated_data": json_dumps(aggregated),
                "raw_entries": json_dumps(raw_entries),
            })

            for entry in entries:
                payload = entry.data
                detection_data = payload.get("detection_data", {})
                detection_metadata = {
                    "source": "flow_cache",
                    "device_id": device_id,
                    "cached_at": datetime.now().isoformat(),
                    "sequence": entry.sequence,
                    "batch_entry_count": len(entries),
                }
                if payload.get("device_name"):
                    detection_metadata["device_name"] = payload["device_name"]

                await session.execute(text("""
                    INSERT INTO traffic_flow_data (
                        id,
                        timestamp,
                        intersection_id,
                        camera_id,
                        detection_data,
                        detection_metadata
                    ) VALUES (
                        gen_random_uuid(),
                        :timestamp,
                        :intersection_id,
                        :camera_id,
                        CAST(:detection_data AS JSONB),
                        CAST(:detection_metadata AS JSONB)
                    )
                """), {
                    "timestamp": _parse_timestamp(payload.get("timestamp")) or entry.timestamp,
                    "intersection_id": payload.get("intersection_id") or intersection_id or "UNKNOWN",
                    "camera_id": payload.get("camera_id") or device_id,
                    "detection_data": json_dumps(detection_data),
                    "detection_metadata": json_dumps(detection_metadata),
                })

            await session.commit()

    async def upsert_device_status(
        self,
        device_id: str,
        cache_status: str,
        queue_size: int,
        oldest_entry_time: Optional[datetime],
        newest_entry_time: Optional[datetime],
        last_flush_time: Optional[datetime],
        last_activity_time: Optional[datetime],
        flush_count_increment: int = 0,
        error_count_increment: int = 0,
        is_auto_flush_enabled: bool = True,
    ) -> None:
        if not self.db_session_factory:
            return

        async with self.db_session_factory() as session:
            await session.execute(text("""
                INSERT INTO cache_device_status (
                    device_id, cache_status, queue_size,
                    oldest_entry_time, newest_entry_time,
                    last_flush_time, last_activity_time,
                    flush_count, error_count,
                    is_auto_flush_enabled, updated_at
                ) VALUES (
                    :device_id, :cache_status, :queue_size,
                    :oldest_entry_time, :newest_entry_time,
                    :last_flush_time, :last_activity_time,
                    :flush_count, :error_count,
                    :is_auto_flush_enabled, CURRENT_TIMESTAMP
                )
                ON CONFLICT (device_id) DO UPDATE SET
                    cache_status = EXCLUDED.cache_status,
                    queue_size = EXCLUDED.queue_size,
                    oldest_entry_time = EXCLUDED.oldest_entry_time,
                    newest_entry_time = EXCLUDED.newest_entry_time,
                    last_flush_time = COALESCE(EXCLUDED.last_flush_time, cache_device_status.last_flush_time),
                    last_activity_time = EXCLUDED.last_activity_time,
                    flush_count = cache_device_status.flush_count + :flush_count_increment,
                    error_count = cache_device_status.error_count + :error_count_increment,
                    is_auto_flush_enabled = EXCLUDED.is_auto_flush_enabled,
                    updated_at = CURRENT_TIMESTAMP
            """), {
                "device_id": device_id,
                "cache_status": cache_status,
                "queue_size": queue_size,
                "oldest_entry_time": oldest_entry_time,
                "newest_entry_time": newest_entry_time,
                "last_flush_time": last_flush_time,
                "last_activity_time": last_activity_time,
                "flush_count": flush_count_increment,
                "error_count": error_count_increment,
                "is_auto_flush_enabled": is_auto_flush_enabled,
                "flush_count_increment": flush_count_increment,
                "error_count_increment": error_count_increment,
            })
            await session.commit()

    async def get_device_status(self, device_id: str) -> Optional[Dict[str, Any]]:
        if not self.db_session_factory:
            return None

        async with self.db_session_factory() as session:
            result = await session.execute(text("""
                SELECT device_id, cache_status, queue_size, oldest_entry_time, newest_entry_time,
                       last_flush_time, last_activity_time, flush_count, error_count,
                       is_auto_flush_enabled, updated_at
                FROM cache_device_status
                WHERE device_id = :device_id
            """), {"device_id": device_id})
            row = result.mappings().first()
            return dict(row) if row else None

    async def list_device_statuses(self) -> List[Dict[str, Any]]:
        if not self.db_session_factory:
            return []

        async with self.db_session_factory() as session:
            result = await session.execute(text("""
                SELECT device_id, cache_status, queue_size, oldest_entry_time, newest_entry_time,
                       last_flush_time, last_activity_time, flush_count, error_count,
                       is_auto_flush_enabled, updated_at
                FROM cache_device_status
                ORDER BY updated_at DESC, device_id ASC
            """))
            return [dict(row) for row in result.mappings().all()]

    async def health_check(self) -> bool:
        if not self.db_session_factory:
            return False
        try:
            async with self.db_session_factory() as session:
                await session.execute(text("SELECT 1"))
            return True
        except Exception:
            return False


# 后端模块的私有 helpers (避免循环依赖 manager)
def json_dumps(data: Any) -> str:
    import json
    return json.dumps(data, ensure_ascii=False, default=str)


def _parse_timestamp(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
