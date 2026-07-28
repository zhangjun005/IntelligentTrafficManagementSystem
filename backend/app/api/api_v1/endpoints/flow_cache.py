"""
缓存流量上报 API

使用缓存系统接收设备流量数据，提供稳定的上报接口。

API 端点:
- POST /flow/report            - 设备流量上报（使用缓存）
- GET  /flow/{device_id}/status - 获取设备缓存状态
- GET  /flow/intersection-buffer-status - 按路口获取缓存状态
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Depends, Query
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.future import select

from app.services.cache import CacheManager, CacheStatus
from app.core import deps

router = APIRouter(prefix="/flow", tags=["流量上报"])

logger = logging.getLogger(__name__)


# ==================== Schema 定义 ====================

class DetectionData(BaseModel):
    """检测数据"""
    total_count: int = Field(..., description="车辆总数")
    avg_speed: Optional[float] = Field(None, description="平均速度")
    congestion_level: Optional[float] = Field(None, ge=0, le=1, description="拥堵等级 0-1")
    vehicle_types: Optional[Dict[str, int]] = Field(None, description="车型统计")
    speed_sample_count: Optional[int] = Field(None, description="有效车速样本数")
    direction_counts: Optional[Dict[str, int]] = Field(None, description="方向统计")
    lane_counts: Optional[Dict[str, int]] = Field(None, description="车道统计")
    confidence: Optional[float] = Field(None, description="平均检测置信度")
    data_source: Optional[str] = Field(None, description="数据来源")
    per_road: Optional[Dict[str, Dict[str, Any]]] = Field(None, description="分道路统计")


class FlowReportItem(BaseModel):
    """单条流量上报"""
    intersection_id: str = Field(..., description="路口ID")
    timestamp: Optional[str] = Field(None, description="时间戳")
    detection_data: DetectionData


class FlowReportRequest(BaseModel):
    """流量上报请求"""
    device_id: str = Field(..., description="设备ID")
    device_name: Optional[str] = Field(None, description="设备名称")
    managed_intersections: Optional[List[Dict[str, str]]] = Field(
        None, 
        description="设备管理的路口列表"
    )
    detections: List[FlowReportItem] = Field(..., description="检测数据列表")


class FlowReportResponse(BaseModel):
    """流量上报响应"""
    success: bool
    device_id: str
    entries_count: int
    queue_size: int
    message: str


class FlowStatusResponse(BaseModel):
    """流量状态响应"""
    device_id: str
    cache_status: str
    queue_size: int
    oldest_entry: Optional[str]
    newest_entry: Optional[str]
    last_flush: Optional[str]
    last_activity: Optional[str]
    flush_count: int
    error_count: int
    persisted: bool = Field(..., description="是否来自持久化状态")


class IntersectionBufferStatus(BaseModel):
    """路口缓存状态"""
    intersection_id: str
    has_buffer: bool
    active: bool
    cache_status: str
    queue_size: int
    total_count: int = 0
    avg_speed: float = 0.0
    congestion_level: float = 0.0
    latest_total_count: int = 0
    latest_avg_speed: float = 0.0
    latest_congestion_level: float = 0.0
    latest_speed_sample_count: int = 0
    latest_direction_counts: Dict[str, int] = Field(default_factory=dict)
    latest_lane_counts: Dict[str, int] = Field(default_factory=dict)
    latest_per_road: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    latest_timestamp: Optional[str] = None
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    oldest_entry: Optional[str] = None
    newest_entry: Optional[str] = None
    last_flush: Optional[str] = None
    last_activity: Optional[str] = None
    flush_count: int = 0
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    progress: float = 0.0
    remaining_seconds: int = 0
    data_sources: List[str] = []


# ==================== 辅助函数 ====================

def _calculate_local_window(now: datetime) -> Dict[str, Any]:
    """计算本地 5 分钟窗口信息"""
    window_minutes = 5
    window_seconds = window_minutes * 60
    
    minute = (now.minute // window_minutes) * window_minutes
    window_start = now.replace(minute=minute, second=0, microsecond=0)
    window_end = window_start + timedelta(minutes=window_minutes)
    
    elapsed = (now - window_start).total_seconds()
    progress = min(100, (elapsed / window_seconds) * 100)
    remaining = max(0, int(window_seconds - elapsed))
    
    return {
        "window_start": window_start.strftime("%H:%M"),
        "window_end": window_end.strftime("%H:%M"),
        "progress": progress,
        "remaining_seconds": remaining
    }


from datetime import timedelta


# ==================== API 端点 ====================

@router.post("/report", response_model=FlowReportResponse)
async def report_flow(
    request: FlowReportRequest,
    background_tasks: BackgroundTasks = None
):
    """
    流量上报接口
    
    设备通过此接口上报流量数据。
    数据会被缓存，每5分钟写入数据库，10分钟无活动自动关闭缓存。
    
    请求示例:
    ```json
    {
        "device_id": "DEV_001",
        "detections": [
            {
                "intersection_id": "INT_001",
                "timestamp": "2026-06-02T14:30:00+08:00",
                "detection_data": {
                    "total_count": 125,
                    "avg_speed": 38.5,
                    "congestion_level": 0.4
                }
            }
        ]
    }
    ```
    """
    manager = CacheManager.get_instance()
    
    entries_count = 0
    for detection in request.detections:
        # 准备数据
        data = {
            "device_id": request.device_id,
            "device_name": request.device_name,
            "intersection_id": detection.intersection_id,
            "timestamp": detection.timestamp or datetime.now().isoformat(),
            "detection_data": detection.detection_data.model_dump()
        }
        
        # 添加到缓存
        success = await manager.add_data(
            device_id=request.device_id,
            data=data,
            intersection_id=detection.intersection_id
        )
        
        if success:
            entries_count += 1
    
    # 获取当前队列状态
    state = await manager.get_device_state(request.device_id)
    queue_size = state.queue_size if state else 0
    
    return FlowReportResponse(
        success=entries_count > 0,
        device_id=request.device_id,
        entries_count=entries_count,
        queue_size=queue_size,
        message=f"Added {entries_count} entries to cache" if entries_count > 0 else "Failed to add entries"
    )


@router.get("/{device_id}/status", response_model=FlowStatusResponse)
async def get_flow_status(device_id: str):
    """
    获取设备流量缓存状态

    返回设备缓存队列的详细状态，供前端监控使用。
    优先返回当前进程内状态；若当前无活跃适配器，则回退到数据库中的持久化状态。
    """
    manager = CacheManager.get_instance()
    in_memory_state = await manager.get_device_state(device_id)
    state = in_memory_state or await manager.get_persisted_device_state(device_id)

    if not state:
        raise HTTPException(
            status_code=404,
            detail=f"Device cache not found: {device_id}"
        )

    status_map = {
        CacheStatus.IDLE: "idle",
        CacheStatus.ACTIVE: "active",
        CacheStatus.FLUSHING: "flushing",
        CacheStatus.CLOSING: "closing",
        CacheStatus.CLOSED: "closed",
    }

    return FlowStatusResponse(
        device_id=state.device_id,
        cache_status=status_map.get(state.status, "unknown"),
        queue_size=state.queue_size,
        oldest_entry=state.oldest_entry_time,
        newest_entry=state.newest_entry_time,
        last_flush=state.last_flush_time,
        last_activity=state.last_activity_time,
        flush_count=state.flush_count,
        error_count=state.error_count,
        persisted=in_memory_state is None,
    )


@router.post("/{device_id}/flush")
async def flush_device_flow(device_id: str):
    """
    手动flush设备流量数据
    
    立即将缓存数据写入数据库。
    """
    manager = CacheManager.get_instance()
    
    state_before = await manager.get_device_state(device_id)
    if not state_before:
        raise HTTPException(
            status_code=404,
            detail=f"Device cache not found: {device_id}"
        )
    
    entries_count = state_before.queue_size
    success = await manager.flush_device(device_id)
    
    return {
        "success": success,
        "device_id": device_id,
        "entries_flushed": entries_count,
        "message": "Flush successful" if success else "Flush failed"
    }


@router.get("/intersection-buffer-status", response_model=IntersectionBufferStatus)
async def get_intersection_buffer_status(
    intersection_id: str = Query(..., description="路口ID"),
    db: AsyncSession = Depends(deps.get_db)
):
    """
    获取指定路口的缓存状态
    
    通过路口ID查找关联的设备，然后查询该设备的 HTTP 缓存状态。
    
    1. 首先查找路口数据来源配置 (intersection_data_sources)
    2. 查找管理该路口的设备 (device_intersections)
    3. 查询 CacheManager 中该设备的缓存状态
    4. 如果有缓存数据，计算窗口进度
    
    返回:
    - has_buffer: true/false - 是否有活跃缓存
    - 如果有缓存：返回缓存中的实时数据统计
    - 如果没有缓存：返回本地计算的窗口状态（用于前端显示进度）
    """
    from app.models.intersection_data_source import IntersectionDataSource
    from app.models.device import DeviceIntersection
    from app import crud
    
    now = datetime.now()
    local_window = _calculate_local_window(now)
    
    # 1. 查找路口数据来源
    result = await db.execute(
        select(IntersectionDataSource)
        .where(IntersectionDataSource.intersection_id == intersection_id)
    )
    data_source = result.scalar_one_or_none()
    
    # 2. 查找管理该路口的设备（支持多设备：取所有 active 绑定）
    result = await db.execute(
        select(DeviceIntersection)
        .where(DeviceIntersection.intersection_id == intersection_id)
        .where(DeviceIntersection.status == "active")
        .order_by(DeviceIntersection.is_primary.desc(), DeviceIntersection.bind_time.asc())
    )
    device_intersections = result.scalars().all()

    if not device_intersections:
        # 没有设备管理该路口，返回本地窗口状态
        return IntersectionBufferStatus(
            intersection_id=intersection_id,
            has_buffer=False,
            active=True,
            cache_status="no_device",
            queue_size=0,
            progress=local_window["progress"],
            remaining_seconds=local_window["remaining_seconds"],
            window_start=local_window["window_start"],
            window_end=local_window["window_end"],
            message="该路口没有关联的设备"
        )

    # 优先使用主控设备，否则使用第一个绑定的设备
    primary_binding = next((b for b in device_intersections if b.is_primary), device_intersections[0])
    device_id = primary_binding.device_id
    candidate_device_ids = [b.device_id for b in device_intersections]
    
    # 3. 获取设备信息
    device = await crud.device.get(db, device_id=device_id)
    device_name = device.device_name if device else None
    
    # 4. 遍历候选设备中任意一个有缓存数据即可；优先返回主控设备的缓存
    manager = CacheManager.get_instance()
    state = None
    in_memory_state = None
    active_device_id = None
    active_device_name = None

    for cand_id in candidate_device_ids:
        mem = await manager.get_device_state(cand_id)
        if mem:
            in_memory_state = mem
            active_device_id = cand_id
            break
        persisted = await manager.get_persisted_device_state(cand_id)
        if persisted and persisted.queue_size and persisted.queue_size > 0:
            state = persisted
            active_device_id = cand_id
            break

    if in_memory_state and not state:
        state = in_memory_state

    device = await crud.device.get(db, device_id=active_device_id) if active_device_id else None
    if device:
        active_device_name = device.device_name

    if not state or state.queue_size == 0:
        # 缓存为空或不存在，返回本地窗口状态
        return IntersectionBufferStatus(
            intersection_id=intersection_id,
            has_buffer=False,
            active=True,
            cache_status="idle" if state else "no_cache",
            queue_size=0,
            device_id=active_device_id,
            device_name=active_device_name,
            progress=local_window["progress"],
            remaining_seconds=local_window["remaining_seconds"],
            window_start=local_window["window_start"],
            window_end=local_window["window_end"],
            last_activity=state.newest_entry_time if state else None
        )
    
    # 5. 有缓存数据，计算窗口进度和统计数据
    # 根据缓存中最新数据的时间计算窗口进度
    newest_time = None
    total_count = 0
    total_speed = 0
    total_congestion = 0
    data_count = 0
    latest_detection_data: Dict[str, Any] = {}
    latest_timestamp = None
    
    # 获取适配器中的队列数据（如果有内存状态）
    if in_memory_state:
        adapter = await manager.get_adapter(active_device_id or device_id)
        if adapter:
            from collections import deque
            # 获取队列中的所有条目来计算统计
            queue_data = list(adapter._queue) if hasattr(adapter, '_queue') else []
            if queue_data:
                newest_time = queue_data[-1].timestamp
                latest_detection_data = queue_data[-1].data.get("detection_data", {})
                latest_timestamp = str(queue_data[-1].data.get("timestamp") or newest_time)
                for entry in queue_data:
                    data = entry.data
                    detection_data = data.get("detection_data", {})
                    total_count += detection_data.get("total_count", 0)
                    speed = detection_data.get("avg_speed")
                    if speed is not None:
                        total_speed += speed
                        data_count += 1
                    congestion = detection_data.get("congestion_level")
                    if congestion is not None:
                        total_congestion += congestion
    
    # 如果没有内存数据但有持久化状态
    if not newest_time and state.newest_entry_time:
        try:
            newest_time = datetime.fromisoformat(state.newest_entry_time.replace('Z', '+00:00'))
        except:
            newest_time = now
    
    # 计算窗口进度
    if newest_time:
        minute = (now.minute // 5) * 5
        window_start = now.replace(minute=minute, second=0, microsecond=0)
        window_end = window_start + timedelta(minutes=5)
        elapsed = (now - window_start).total_seconds()
        progress = min(100, (elapsed / 300) * 100)
        remaining = max(0, int(300 - elapsed))
    else:
        progress = local_window["progress"]
        remaining = local_window["remaining_seconds"]
        window_start_str = local_window["window_start"]
        window_end_str = local_window["window_end"]
    
    avg_speed = total_speed / data_count if data_count > 0 else 0
    avg_congestion = total_congestion / data_count if data_count > 0 else 0
    
    return IntersectionBufferStatus(
        intersection_id=intersection_id,
        has_buffer=True,
        active=True,
        cache_status="active",
        queue_size=state.queue_size,
        total_count=total_count,
        avg_speed=round(avg_speed, 1),
        congestion_level=round(avg_congestion, 2),
        latest_total_count=int(latest_detection_data.get("total_count", 0) or 0),
        latest_avg_speed=round(float(latest_detection_data.get("avg_speed", 0) or 0), 1),
        latest_congestion_level=round(float(latest_detection_data.get("congestion_level", 0) or 0), 3),
        latest_speed_sample_count=int(latest_detection_data.get("speed_sample_count", 0) or 0),
        latest_direction_counts=latest_detection_data.get("direction_counts") or {},
        latest_lane_counts=latest_detection_data.get("lane_counts") or {},
        latest_per_road=latest_detection_data.get("per_road") or {},
        latest_timestamp=latest_timestamp,
        device_id=active_device_id or device_id,
        device_name=device_name,
        oldest_entry=state.oldest_entry_time,
        newest_entry=state.newest_entry_time,
        last_flush=state.last_flush_time,
        last_activity=state.last_activity_time,
        flush_count=state.flush_count,
        progress=progress,
        remaining_seconds=remaining,
        window_start=window_start.strftime("%H:%M") if isinstance(window_start, datetime) else local_window["window_start"],
        window_end=window_end.strftime("%H:%M") if isinstance(window_end, datetime) else local_window["window_end"],
        data_sources=candidate_device_ids
    )


@router.get("/{device_id}/queue")
async def get_device_queue(device_id: str):
    """
    查看设备缓存队列中的原始上报条目。

    返回当前仍在队列中、尚未 flush 到数据库的原始数据，方便前端展示 5 分钟窗口内每条上传数据的具体内容。
    """
    manager = CacheManager.get_instance()
    adapter = await manager.get_adapter(device_id)

    if not adapter:
        state = await manager.get_persisted_device_state(device_id)
        if not state:
            raise HTTPException(status_code=404, detail="Device cache not found")
        return {
            "device_id": device_id,
            "queue_size": 0,
            "entries": [],
            "source": "persisted_state"
        }

    entries = []
    for entry in adapter._queue:
        entries.append({
            "sequence": entry.sequence,
            "timestamp": entry.timestamp.isoformat() if entry.timestamp else None,
            "intersection_id": entry.intersection_id,
            "data": entry.data,
        })

    return {
        "device_id": device_id,
        "queue_size": len(entries),
        "entries": entries,
        "source": "memory"
    }
