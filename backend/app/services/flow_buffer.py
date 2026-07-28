"""
车流缓冲服务

实现 5 分钟时间窗口的车流数据缓存与聚合机制：

1. 实时数据流：每次检测立即推送，用于信号决策系统实时响应
2. 聚合数据流：每 5 分钟窗口到期后写入数据库

核心设计：
- 时间窗口对齐：使用 5 分钟整点边界（如 08:00, 08:05, 08:10...）
- 双缓冲机制：读写分离，确保数据一致性
- 信号系统优先：实时数据优先于数据库查询
"""

import asyncio
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from threading import Lock

from app.utils.time import beijing_now, align_to_window

logger = logging.getLogger(__name__)


@dataclass
class IntersectionBuffer:
    """单个路口的 5 分钟缓冲数据"""
    intersection_id: str
    camera_id: Optional[str] = None
    
    # 5分钟窗口信息
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None
    
    # 聚合数据
    total_count: int = 0
    speed_sum: float = 0.0
    speed_count: int = 0
    congestion_sum: float = 0.0
    congestion_count: int = 0
    
    # 细分类数据
    vehicle_types: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    per_road: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    
    # 实时数据缓存（用于信号决策）
    recent_detections: List[Dict] = field(default_factory=list)
    
    # 标记当前窗口是否已结算（防止重复结算）
    _flushed_this_window: bool = field(default=False, repr=False)
    
    def is_window_complete(self, now: datetime, window_minutes: int = 5) -> bool:
        """检查当前窗口是否已满"""
        if self.window_start is None:
            return False
        window_end = self.window_start + timedelta(minutes=window_minutes)
        return now >= window_end
    
    def get_avg_speed(self) -> float:
        """获取平均速度"""
        return self.speed_sum / self.speed_count if self.speed_count > 0 else 45.0
    
    def get_avg_congestion(self) -> float:
        """获取平均拥堵等级"""
        return self.congestion_sum / self.congestion_count if self.congestion_count > 0 else 0.0
    
    def reset(self, window_start: datetime, window_minutes: int = 5):
        """重置缓冲区"""
        self.window_start = window_start
        self.window_end = window_start + timedelta(minutes=window_minutes)
        self.total_count = 0
        self.speed_sum = 0.0
        self.speed_count = 0
        self.congestion_sum = 0.0
        self.congestion_count = 0
        self.vehicle_types = defaultdict(int)
        self.per_road = defaultdict(int)
        self.recent_detections = []
        self._flushed_this_window = False
    
    def to_aggregated_data(self, device_id: str, device_name: Optional[str] = None) -> Dict[str, Any]:
        """转换为聚合数据格式（用于写入数据库）"""
        return {
            "timestamp": self.window_start,
            "intersection_id": self.intersection_id,
            "camera_id": self.camera_id,
            "detection_data": {
                "total_count": self.total_count,
                "avg_speed": self.get_avg_speed(),
                "congestion_level": self.get_avg_congestion(),
                "vehicle_types": dict(self.vehicle_types),
                "per_road": dict(self.per_road),
                "data_source": "mqtt",
                "confidence": min(100, self.total_count * 2)  # 数据点越多置信度越高
            },
            "metadata": {
                "device_id": device_id,
                "device_name": device_name,
                "window_start": self.window_start.isoformat(),
                "window_end": self.window_end.isoformat(),
                "duration_minutes": 5,
                "aggregation_method": "sum"  # count/sum/avg
            }
        }
    
    def to_realtime_data(self, device_id: str, vehicle_data: Dict) -> Dict[str, Any]:
        """转换为实时数据格式（用于信号决策）"""
        return {
            "timestamp": datetime.now(),
            "intersection_id": self.intersection_id,
            "camera_id": self.camera_id,
            "device_id": device_id,
            "event_type": "vehicle_detected",
            "vehicle_data": vehicle_data,
            # 当前窗口累计（用于实时决策参考）
            "window_total": self.total_count,
            "window_avg_speed": self.get_avg_speed(),
            "window_congestion": self.get_avg_congestion(),
            "window_duration_seconds": (datetime.now() - self.window_start).total_seconds() if self.window_start else 0
        }


class FlowBufferService:
    """
    车流缓冲服务
    
    核心功能：
    1. 维护每个路口/摄像头的 5 分钟窗口缓冲
    2. 处理实时检测数据（立即推送 + 累计）
    3. 定时触发窗口结算（写入数据库）
    4. 提供实时数据查询（用于信号决策）
    """
    
    # 窗口时长（分钟）
    WINDOW_MINUTES = 5
    
    def __init__(self):
        # 路口缓冲池：{intersection_id: IntersectionBuffer}
        self._buffers: Dict[str, IntersectionBuffer] = {}
        self._buffer_lock = Lock()
        
        # 设备信息：{intersection_id: device_info}
        self._device_info: Dict[str, Dict] = {}
        
        # 实时数据订阅者回调
        self._realtime_callbacks: List[callable] = []
        
        # 聚合数据写入回调
        self._aggregation_callbacks: List[callable] = []
        
        # 定时任务
        self._timer_task: Optional[asyncio.Task] = None
        self._running = False
        
        logger.info("[FlowBuffer] 车流缓冲服务初始化完成")
    
    def _get_window_start(self, now: Optional[datetime] = None) -> datetime:
        """计算最近的 5 分钟整点窗口起始时间（北京时间 aware）"""
        if now is None:
            now = beijing_now()

        # 找到最近的 5 分钟边界
        minute = (now.minute // self.WINDOW_MINUTES) * self.WINDOW_MINUTES
        window_start = now.replace(minute=minute, second=0, microsecond=0)

        # 如果当前时间已经过了这个窗口的开始，需要回退到上一个窗口
        if now < window_start:
            window_start = window_start - timedelta(minutes=self.WINDOW_MINUTES)

        return window_start
    
    def _ensure_buffer(self, intersection_id: str, camera_id: Optional[str] = None) -> IntersectionBuffer:
        """确保路口缓冲存在，不存在则创建"""
        key = f"{intersection_id}:{camera_id or 'default'}"
        
        with self._buffer_lock:
            if key not in self._buffers:
                window_start = self._get_window_start()
                self._buffers[key] = IntersectionBuffer(
                    intersection_id=intersection_id,
                    camera_id=camera_id
                )
                self._buffers[key].reset(window_start, self.WINDOW_MINUTES)
                logger.info(f"[FlowBuffer] 创建新缓冲: {intersection_id}, 窗口起始: {window_start}")
            
            return self._buffers[key]
    
    def register_device(self, device_id: str, intersection_id: str, device_name: Optional[str] = None):
        """注册设备与路口的关联关系"""
        self._device_info[intersection_id] = {
            "device_id": device_id,
            "device_name": device_name
        }
    
    def add_realtime_callback(self, callback: callable):
        """添加实时数据订阅回调"""
        self._realtime_callbacks.append(callback)
    
    def add_aggregation_callback(self, callback: callable):
        """添加聚合数据回调"""
        self._aggregation_callbacks.append(callback)
    
    def process_detection(
        self,
        intersection_id: str,
        camera_id: Optional[str],
        vehicle_data: Dict[str, Any],
        device_id: str,
        device_name: Optional[str] = None,
        timestamp: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        处理单次车辆检测

        1. 累加到当前 5 分钟窗口
        2. 立即触发实时数据推送
        3. 检查是否需要触发窗口结算

        Returns:
            实时数据字典（用于 MQTT 发布）
        """
        now = timestamp or datetime.now()
        buffer = self._ensure_buffer(intersection_id, camera_id)

        # 检查是否需要开启新窗口
        current_window_start = self._get_window_start(now)
        if buffer.window_start is None or now >= buffer.window_end:
            # 窗口已满，触发结算（带防重保护）
            if buffer.window_start is not None and not buffer._flushed_this_window:
                self._flush_buffer(buffer, device_id, device_name)
                buffer._flushed_this_window = True  # 标记已结算

            # 重置为新窗口
            buffer.reset(current_window_start, self.WINDOW_MINUTES)

        # 批量数据处理（来自 MQTT 上报的聚合数据）
        batch_count = vehicle_data.get("total_count", 1)
        buffer.total_count += batch_count

        # 速度累加（批量数据中的平均速度，乘以批次数量用于后续计算）
        speed = vehicle_data.get("speed", 45.0)
        buffer.speed_sum += speed * batch_count
        buffer.speed_count += batch_count

        # 拥堵等级累加
        congestion = vehicle_data.get("congestion_level", 0.0)
        buffer.congestion_sum += congestion * batch_count
        buffer.congestion_count += batch_count

        # 车型统计（直接累加数量）
        v_types = vehicle_data.get("vehicle_types") or {}
        for v_type, count in v_types.items():
            buffer.vehicle_types[v_type] += count

        # 道路统计（直接累加数量）
        per_road = vehicle_data.get("per_road") or {}
        for road_id, count in per_road.items():
            buffer.per_road[road_id] += count

        # 记录最近检测（保留最近 10 条用于实时参考）
        buffer.recent_detections.append({
            "timestamp": now,
            "vehicle_data": vehicle_data
        })
        if len(buffer.recent_detections) > 10:
            buffer.recent_detections = buffer.recent_detections[-10:]

        # 生成实时数据（用于信号决策）
        realtime_data = buffer.to_realtime_data(device_id, vehicle_data)

        # 触发实时回调
        for callback in self._realtime_callbacks:
            try:
                callback(realtime_data)
            except Exception as e:
                logger.error(f"[FlowBuffer] 实时回调异常: {e}")

        return realtime_data
    
    def process_batch(
        self,
        intersection_id: str,
        camera_id: Optional[str],
        batch_data: List[Dict[str, Any]],
        device_id: str,
        device_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """处理批量检测数据"""
        results = []
        for item in batch_data:
            result = self.process_detection(
                intersection_id=intersection_id,
                camera_id=camera_id,
                vehicle_data=item,
                device_id=device_id,
                device_name=device_name
            )
            results.append(result)
        return results
    
    async def _call_callbacks_async(self, callbacks: List[callable], data: Any):
        """异步调用所有回调，支持 async 和 sync 函数"""
        for callback in callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(data)
                else:
                    callback(data)
            except Exception as e:
                logger.error(f"[FlowBuffer] 回调异常: {e}")

    def _flush_buffer(
        self,
        buffer: IntersectionBuffer,
        device_id: str,
        device_name: Optional[str]
    ):
        """触发缓冲区数据写入"""
        if buffer.total_count == 0:
            logger.debug(f"[FlowBuffer] 跳过空缓冲: {buffer.intersection_id}")
            return
        
        # 转换为聚合数据
        aggregated_data = buffer.to_aggregated_data(device_id, device_name)
        
        # 触发聚合回调（异步调用）
        loop = asyncio.get_event_loop()
        loop.create_task(self._call_callbacks_async(self._aggregation_callbacks, aggregated_data))
        
        logger.info(
            f"[FlowBuffer] 窗口结算: {buffer.intersection_id}, "
            f"total={buffer.total_count}, speed={buffer.get_avg_speed():.1f}, "
            f"window={buffer.window_start}"
        )
    
    def flush_all(self):
        """强制结算所有缓冲区"""
        with self._buffer_lock:
            for key, buffer in self._buffers.items():
                device_info = self._device_info.get(buffer.intersection_id, {})
                self._flush_buffer(
                    buffer,
                    device_info.get("device_id", "unknown"),
                    device_info.get("device_name")
                )
    
    def get_realtime_stats(self, intersection_id: str) -> Optional[Dict[str, Any]]:
        """获取路口实时统计（用于信号决策）"""
        key = f"{intersection_id}:default"
        
        with self._buffer_lock:
            if key not in self._buffers:
                return None
            
            buffer = self._buffers[key]
            now = datetime.now()
            
            # 计算当前窗口进度
            window_progress = 0
            if buffer.window_start:
                elapsed = (now - buffer.window_start).total_seconds()
                window_progress = min(1.0, elapsed / (self.WINDOW_MINUTES * 60))
            
            return {
                "intersection_id": intersection_id,
                "window_start": buffer.window_start.isoformat() if buffer.window_start else None,
                "window_end": buffer.window_end.isoformat() if buffer.window_end else None,
                "window_progress": window_progress,
                "current_total": buffer.total_count,
                "current_avg_speed": buffer.get_avg_speed(),
                "current_congestion": buffer.get_avg_congestion(),
                "vehicle_types": dict(buffer.vehicle_types),
                "per_road": dict(buffer.per_road),
                "recent_count": len(buffer.recent_detections),
                "projected_5min_total": int(buffer.total_count / window_progress) if window_progress > 0.1 else 0
            }
    
    async def start_timer(self):
        """启动定时器（检查窗口到期）"""
        self._running = True
        self._timer_task = asyncio.create_task(self._timer_loop())
        logger.info("[FlowBuffer] 定时器已启动")
    
    async def stop_timer(self):
        """停止定时器"""
        self._running = False
        if self._timer_task:
            self._timer_task.cancel()
            try:
                await self._timer_task
            except asyncio.CancelledError:
                pass
        logger.info("[FlowBuffer] 定时器已停止")
    
    async def _timer_loop(self):
        """定时检查窗口是否到期"""
        check_interval = 10  # 每 10 秒检查一次
        
        while self._running:
            try:
                await asyncio.sleep(check_interval)
                self._check_windows()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[FlowBuffer] 定时器异常: {e}")
    
    def _check_windows(self):
        """检查所有窗口是否到期"""
        now = datetime.now()
        timeout_threshold = timedelta(minutes=30)  # 30分钟无数据则清理
        
        with self._buffer_lock:
            expired_keys = []
            for key, buffer in self._buffers.items():
                # 检查窗口是否到期
                if buffer.is_window_complete(now, self.WINDOW_MINUTES):
                    # 窗口到期，触发结算（带防重保护）
                    if not buffer._flushed_this_window:
                        device_info = self._device_info.get(buffer.intersection_id, {})
                        self._flush_buffer(
                            buffer,
                            device_info.get("device_id", "unknown"),
                            device_info.get("device_name")
                        )
                        buffer._flushed_this_window = True
                    
                    # 开启新窗口
                    new_window_start = self._get_window_start(now)
                    buffer.reset(new_window_start, self.WINDOW_MINUTES)
                elif buffer.window_end and (now - buffer.window_end) > timeout_threshold:
                    # 超过30分钟无新数据，标记为过期
                    expired_keys.append(key)
            
            # 清理过期缓冲区
            for key in expired_keys:
                del self._buffers[key]
                logger.info(f"[FlowBuffer] 清理过期缓冲: {key}")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取服务统计信息"""
        with self._buffer_lock:
            return {
                "active_buffers": len(self._buffers),
                "window_minutes": self.WINDOW_MINUTES,
                "running": self._running,
                "callbacks": {
                    "realtime": len(self._realtime_callbacks),
                    "aggregation": len(self._aggregation_callbacks)
                },
                "buffers": {
                    key: {
                        "intersection_id": buf.intersection_id,
                        "window_start": buf.window_start.isoformat() if buf.window_start else None,
                        "total_count": buf.total_count,
                        "avg_speed": buf.get_avg_speed()
                    }
                    for key, buf in self._buffers.items()
                }
            }


# 全局实例
flow_buffer_service = FlowBufferService()
