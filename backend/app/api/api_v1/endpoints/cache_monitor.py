"""
缓存状态监控 API

提供 REST API 接口供前端监控所有设备的缓存状态。

API 端点:
- GET  /cache/stats              - 获取全局缓存统计
- GET  /cache/devices            - 获取所有设备缓存状态列表
- GET  /cache/devices/{device_id} - 获取指定设备缓存状态
- POST /cache/devices/{device_id}/flush - 手动flush指定设备
- POST /cache/devices/{device_id}/clear - 清除指定设备缓存
- GET  /cache/commands           - 获取所有可用命令列表
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum

from app.services.cache import CacheManager, CacheStatus, CacheStats, DeviceCacheState
from app.services.command_system import CommandRegistry

router = APIRouter(prefix="/cache", tags=["缓存管理"])


# ==================== Schema 定义 ====================

class CacheStatusEnum(str, Enum):
    """缓存状态枚举"""
    IDLE = "idle"
    ACTIVE = "active"
    FLUSHING = "flushing"
    CLOSING = "closing"
    CLOSED = "closed"


class CacheStatsResponse(BaseModel):
    """全局缓存统计"""
    total_devices: int = Field(..., description="设备总数")
    active_devices: int = Field(..., description="活跃设备数")
    idle_devices: int = Field(..., description="空闲设备数")
    total_entries: int = Field(..., description="总缓存条目数")
    total_flushes: int = Field(..., description="总flush次数")
    total_errors: int = Field(..., description="总错误次数")
    memory_usage_mb: float = Field(..., description="估算内存使用(MB)")


class DeviceCacheStateResponse(BaseModel):
    """设备缓存状态"""
    device_id: str = Field(..., description="设备ID")
    status: CacheStatusEnum = Field(..., description="缓存状态")
    queue_size: int = Field(..., description="当前队列大小")
    oldest_entry_time: Optional[str] = Field(None, description="最旧条目时间")
    newest_entry_time: Optional[str] = Field(None, description="最新条目时间")
    last_flush_time: Optional[str] = Field(None, description="上次flush时间")
    last_activity_time: Optional[str] = Field(None, description="最后活动时间")
    flush_count: int = Field(..., description="已执行flush次数")
    error_count: int = Field(..., description="错误次数")
    is_auto_flush_enabled: bool = Field(..., description="是否启用自动flush")


class DeviceCacheListResponse(BaseModel):
    """设备缓存状态列表"""
    devices: List[DeviceCacheStateResponse] = Field(default_factory=list)
    total: int = Field(0, description="设备总数")
    active: int = Field(0, description="活跃数")


class CommandInfo(BaseModel):
    """命令信息"""
    command: str = Field(..., description="命令类型")
    description: str = Field(..., description="命令描述")
    priority: int = Field(..., description="优先级")
    priority_label: str = Field(..., description="优先级标签")
    timeout: int = Field(..., description="超时时间(秒)")
    scope: str = Field(..., description="作用域: global/device")


class CommandListResponse(BaseModel):
    """可用命令列表"""
    commands: List[CommandInfo] = Field(default_factory=list)
    total: int = Field(0, description="命令总数")


class FlushResponse(BaseModel):
    """Flush响应"""
    success: bool = Field(..., description="是否成功")
    device_id: str = Field(..., description="设备ID")
    entries_flushed: int = Field(..., description="flush的条目数")
    message: str = Field(..., description="详细信息")


class ClearCacheRequest(BaseModel):
    """清除缓存请求"""
    force_flush: bool = Field(True, description="清除前是否flush")


# ==================== API 端点 ====================

@router.get("/stats", response_model=CacheStatsResponse)
async def get_cache_stats():
    """
    获取全局缓存统计
    
    返回所有设备的缓存统计汇总信息。
    """
    manager = CacheManager.get_instance()
    stats = await manager.get_stats()
    
    return CacheStatsResponse(
        total_devices=stats.total_devices,
        active_devices=stats.active_devices,
        idle_devices=stats.idle_devices,
        total_entries=stats.total_entries,
        total_flushes=stats.total_flushes,
        total_errors=stats.total_errors,
        memory_usage_mb=stats.memory_usage_bytes / 1024 / 1024
    )


@router.get("/devices", response_model=DeviceCacheListResponse)
async def list_device_caches(
    status_filter: Optional[CacheStatusEnum] = Query(
        None, 
        description="按状态筛选"
    )
):
    """
    获取所有设备缓存状态列表
    
    可以按状态筛选: idle, active, flushing, closing, closed
    """
    manager = CacheManager.get_instance()
    all_states = await manager.get_all_states()
    
    # 状态映射
    status_map = {
        CacheStatus.IDLE: CacheStatusEnum.IDLE,
        CacheStatus.ACTIVE: CacheStatusEnum.ACTIVE,
        CacheStatus.FLUSHING: CacheStatusEnum.FLUSHING,
        CacheStatus.CLOSING: CacheStatusEnum.CLOSING,
        CacheStatus.CLOSED: CacheStatusEnum.CLOSED,
    }
    
    # 转换并筛选
    devices = []
    active_count = 0
    for state in all_states:
        mapped_status = status_map.get(state.status, CacheStatusEnum.CLOSED)
        
        if status_filter and mapped_status != status_filter:
            continue
        
        devices.append(DeviceCacheStateResponse(
            device_id=state.device_id,
            status=mapped_status,
            queue_size=state.queue_size,
            oldest_entry_time=state.oldest_entry_time,
            newest_entry_time=state.newest_entry_time,
            last_flush_time=state.last_flush_time,
            last_activity_time=state.last_activity_time,
            flush_count=state.flush_count,
            error_count=state.error_count,
            is_auto_flush_enabled=state.is_auto_flush_enabled
        ))
        
        if mapped_status == CacheStatusEnum.ACTIVE:
            active_count += 1
    
    return DeviceCacheListResponse(
        devices=devices,
        total=len(devices),
        active=active_count
    )


@router.get("/devices/{device_id}", response_model=DeviceCacheStateResponse)
async def get_device_cache_state(device_id: str):
    """
    获取指定设备缓存状态
    
    返回该设备的详细缓存状态信息。
    """
    manager = CacheManager.get_instance()
    state = await manager.get_device_state(device_id)
    
    if not state:
        raise HTTPException(
            status_code=404,
            detail=f"Device cache not found: {device_id}"
        )
    
    # 状态映射
    status_map = {
        CacheStatus.IDLE: CacheStatusEnum.IDLE,
        CacheStatus.ACTIVE: CacheStatusEnum.ACTIVE,
        CacheStatus.FLUSHING: CacheStatusEnum.FLUSHING,
        CacheStatus.CLOSING: CacheStatusEnum.CLOSING,
        CacheStatus.CLOSED: CacheStatusEnum.CLOSED,
    }
    
    return DeviceCacheStateResponse(
        device_id=state.device_id,
        status=status_map.get(state.status, CacheStatusEnum.CLOSED),
        queue_size=state.queue_size,
        oldest_entry_time=state.oldest_entry_time,
        newest_entry_time=state.newest_entry_time,
        last_flush_time=state.last_flush_time,
        last_activity_time=state.last_activity_time,
        flush_count=state.flush_count,
        error_count=state.error_count,
        is_auto_flush_enabled=state.is_auto_flush_enabled
    )


@router.post("/devices/{device_id}/flush", response_model=FlushResponse)
async def flush_device_cache(device_id: str):
    """
    手动flush指定设备缓存
    
    立即将该设备缓存队列中的数据写入存储。
    """
    manager = CacheManager.get_instance()
    
    # 获取flush前的队列大小
    state_before = await manager.get_device_state(device_id)
    entries_count = state_before.queue_size if state_before else 0
    
    # 执行flush
    success = await manager.flush_device(device_id)
    
    return FlushResponse(
        success=success,
        device_id=device_id,
        entries_flushed=entries_count,
        message="Flush successful" if success else "Flush failed"
    )


@router.delete("/devices/{device_id}")
async def clear_device_cache(
    device_id: str,
    request: ClearCacheRequest = ClearCacheRequest()
):
    """
    清除指定设备缓存
    
    - force_flush=True: 先flush再清除
    - force_flush=False: 直接清除，不写入
    """
    manager = CacheManager.get_instance()
    
    if request.force_flush:
        await manager.flush_device(device_id)
    
    success = await manager.remove_adapter(device_id, force_flush=False)
    
    if not success:
        raise HTTPException(
            status_code=404,
            detail=f"Device cache not found or already cleared: {device_id}"
        )
    
    return {
        "success": True,
        "device_id": device_id,
        "message": f"Cache cleared (flush={request.force_flush})"
    }


@router.get("/commands", response_model=CommandListResponse)
async def list_commands(
    device_id: Optional[str] = Query(None, description="设备ID，可选")
):
    """
    获取所有可用命令列表
    
    返回系统中注册的所有命令处理器信息。
    可以指定设备ID获取该设备的专属命令。
    """
    registry = CommandRegistry.get_instance()
    commands_data = registry.list_commands(device_id)
    
    # 优先级映射
    priority_labels = {
        10: "CRITICAL",
        8: "HIGH",
        5: "NORMAL",
        3: "LOW",
        1: "BACKGROUND"
    }
    
    commands = []
    for cmd in commands_data:
        commands.append(CommandInfo(
            command=cmd["command"],
            description=cmd["description"],
            priority=cmd["priority"],
            priority_label=priority_labels.get(cmd["priority"], "UNKNOWN"),
            timeout=cmd["timeout"],
            scope=cmd["scope"]
        ))
    
    return CommandListResponse(
        commands=commands,
        total=len(commands)
    )


# ==================== WebSocket 实时监控 ====================

from fastapi import WebSocket, WebSocketDisconnect
from typing import List
import asyncio
import json


class CacheMonitor:
    """
    缓存状态实时监控器
    
    通过 WebSocket 向前端推送实时状态更新。
    """
    
    def __init__(self):
        self._connections: List[WebSocket] = []
        self._manager = CacheManager.get_instance()
        self._monitoring = False
        self._task: Optional[asyncio.Task] = None
    
    async def connect(self, websocket: WebSocket) -> None:
        """接受 WebSocket 连接"""
        await websocket.accept()
        self._connections.append(websocket)
        logger.info(f"WebSocket connected. Total connections: {len(self._connections)}")
    
    def disconnect(self, websocket: WebSocket) -> None:
        """断开 WebSocket 连接"""
        if websocket in self._connections:
            self._connections.remove(websocket)
            logger.info(f"WebSocket disconnected. Total connections: {len(self._connections)}")
    
    async def broadcast(self, event: str, data: Any) -> None:
        """广播消息到所有连接"""
        if not self._connections:
            return
        
        message = json.dumps({
            "event": event,
            "data": data,
            "timestamp": asyncio.get_event_loop().time()
        })
        
        disconnected = []
        for ws in self._connections:
            try:
                await ws.send_text(message)
            except Exception:
                disconnected.append(ws)
        
        # 清理断开的连接
        for ws in disconnected:
            self.disconnect(ws)
    
    async def start_monitoring(self) -> None:
        """开始监控（定时推送状态）"""
        if self._monitoring:
            return
        
        self._monitoring = True
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info("Cache monitoring started")
    
    async def stop_monitoring(self) -> None:
        """停止监控"""
        self._monitoring = False
        if self._task:
            self._task.cancel()
            self._task = None
        logger.info("Cache monitoring stopped")
    
    async def _monitor_loop(self) -> None:
        """监控循环，定时推送状态"""
        while self._monitoring:
            try:
                # 获取统计
                stats = await self._manager.get_stats()
                
                # 推送统计
                await self.broadcast("stats_update", {
                    "total_devices": stats.total_devices,
                    "active_devices": stats.active_devices,
                    "total_entries": stats.total_entries,
                    "total_flushes": stats.total_flushes
                })
                
                await asyncio.sleep(5)  # 每5秒推送一次
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Monitor loop error: {e}")
                await asyncio.sleep(5)


# 全局监控器实例
cache_monitor = CacheMonitor()


@router.websocket("/ws/monitor")
async def cache_monitor_websocket(websocket: WebSocket):
    """
    WebSocket 实时监控接口
    
    前端可通过此接口建立 WebSocket 连接，实时接收缓存状态更新。
    
    推送消息格式:
    {
        "event": "stats_update" | "device_update" | "flush_completed",
        "data": {...},
        "timestamp": 1234567890.123
    }
    """
    await cache_monitor.connect(websocket)
    
    # 开始监控（如果尚未开始）
    if not cache_monitor._monitoring:
        await cache_monitor.start_monitoring()
    
    try:
        while True:
            # 接收前端消息
            data = await websocket.receive_text()
            
            # 解析命令
            try:
                cmd = json.loads(data)
                action = cmd.get("action")
                
                if action == "subscribe_device":
                    device_id = cmd.get("device_id")
                    logger.info(f"Client subscribed to device: {device_id}")
                    # 推送设备状态
                    state = await cache_monitor._manager.get_device_state(device_id)
                    if state:
                        await websocket.send_json({
                            "event": "device_update",
                            "data": {
                                "device_id": state.device_id,
                                "queue_size": state.queue_size,
                                "status": state.status.value
                            }
                        })
                        
            except json.JSONDecodeError:
                pass
                
    except WebSocketDisconnect:
        cache_monitor.disconnect(websocket)
        
        # 如果没有连接了，停止监控
        if not cache_monitor._connections:
            await cache_monitor.stop_monitoring()


# 添加 logger
import logging
logger = logging.getLogger(__name__)
