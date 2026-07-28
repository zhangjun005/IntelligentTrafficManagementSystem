"""
Agent 监控服务
整合追踪、指标、日志，提供完整的可观测性

功能：
1. 实时会话追踪
2. 性能监控
3. 告警管理
4. 调试工具
"""

import asyncio
import time
import logging
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import threading
import json

from .tracer import AgentTracer, EventType
from .metrics import AgentMetrics

logger = logging.getLogger(__name__)


class AlertLevel(str, Enum):
    """告警级别"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertType(str, Enum):
    """告警类型"""
    CIRCUIT_BROKEN = "circuit_broken"
    HIGH_ERROR_RATE = "high_error_rate"
    SLOW_RESPONSE = "slow_response"
    RATE_LIMITED = "rate_limited"
    MEMORY_DEGRADED = "memory_degraded"


@dataclass
class Alert:
    """告警"""
    level: AlertLevel
    alert_type: AlertType
    message: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    session_id: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)
    acknowledged: bool = False


class AlertManager:
    """
    告警管理器

    功能：
    1. 告警生成和存储
    2. 告警聚合
    3. 告警回调
    """

    def __init__(self, max_alerts: int = 100):
        self._alerts: List[Alert] = []
        self._max_alerts = max_alerts
        self._lock = threading.RLock()
        self._callbacks: List[Callable[[Alert], None]] = []

    def add_alert_callback(self, callback: Callable[[Alert], None]):
        """添加告警回调"""
        self._callbacks.append(callback)

    def trigger_alert(self, alert: Alert):
        """触发告警"""
        with self._lock:
            self._alerts.append(alert)

            # 保持告警数量限制
            if len(self._alerts) > self._max_alerts:
                self._alerts = self._alerts[-self._max_alerts:]

        # 触发回调
        for callback in self._callbacks:
            try:
                callback(alert)
            except Exception as e:
                logger.error(f"Alert callback error: {e}")

    def get_recent_alerts(
        self,
        level: Optional[AlertLevel] = None,
        limit: int = 50
    ) -> List[Alert]:
        """获取最近的告警"""
        with self._lock:
            alerts = self._alerts

            if level:
                alerts = [a for a in alerts if a.level == level]

            return alerts[-limit:]

    def acknowledge_alert(self, index: int) -> bool:
        """确认告警"""
        with self._lock:
            if 0 <= index < len(self._alerts):
                self._alerts[index].acknowledged = True
                return True
            return False

    def clear_alerts(self):
        """清空告警"""
        with self._lock:
            self._alerts.clear()


class SessionMonitor:
    """
    会话监控器

    追踪活跃会话的性能和状态
    """

    def __init__(self, max_sessions: int = 1000):
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._max_sessions = max_sessions
        self._lock = threading.RLock()

    def start_session(
        self,
        session_id: str,
        query: str,
        intersection_id: Optional[str] = None
    ):
        """开始会话"""
        with self._lock:
            self._sessions[session_id] = {
                "session_id": session_id,
                "query": query,
                "intersection_id": intersection_id,
                "started_at": datetime.now().isoformat(),
                "status": "running",
                "steps": 0,
                "tools_used": [],
                "errors": [],
                "start_time": time.time(),
                "last_update": time.time()
            }

            # 清理旧会话
            self._cleanup_old_sessions()

    def update_session(
        self,
        session_id: str,
        step: int = None,
        tool_used: str = None,
        error: str = None,
        status: str = None
    ):
        """更新会话状态"""
        with self._lock:
            if session_id not in self._sessions:
                return

            session = self._sessions[session_id]
            session["last_update"] = time.time()

            if step is not None:
                session["steps"] = step

            if tool_used:
                if tool_used not in session["tools_used"]:
                    session["tools_used"].append(tool_used)

            if error:
                session["errors"].append({
                    "error": error,
                    "timestamp": datetime.now().isoformat()
                })

            if status:
                session["status"] = status
                if status in ("completed", "failed"):
                    session["ended_at"] = datetime.now().isoformat()
                    session["duration_ms"] = int(
                        (time.time() - session["start_time"]) * 1000
                    )

    def end_session(self, session_id: str, status: str = "completed"):
        """结束会话"""
        self.update_session(session_id, status=status)

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话信息"""
        with self._lock:
            return self._sessions.get(session_id)

    def get_active_sessions(self) -> List[Dict[str, Any]]:
        """获取活跃会话"""
        with self._lock:
            return [
                {**s, "duration_ms": int((time.time() - s["start_time"]) * 1000)}
                for s in self._sessions.values()
                if s["status"] == "running"
            ]

    def get_session_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """获取会话历史"""
        with self._lock:
            sessions = sorted(
                self._sessions.values(),
                key=lambda s: s.get("last_update", 0),
                reverse=True
            )
            return sessions[:limit]

    def _cleanup_old_sessions(self):
        """清理旧会话"""
        if len(self._sessions) <= self._max_sessions:
            return

        # 按最后更新时间排序
        sorted_sessions = sorted(
            self._sessions.items(),
            key=lambda x: x[1].get("last_update", 0)
        )

        # 删除最老的会话（保留running状态的）
        to_remove = len(self._sessions) - self._max_sessions
        for session_id, session in sorted_sessions:
            if session["status"] != "running" and to_remove > 0:
                del self._sessions[session_id]
                to_remove -= 1


class PerformanceAnalyzer:
    """
    性能分析器

    分析系统性能，发现瓶颈
    """

    def __init__(self):
        self._window_size = 300  # 5分钟窗口
        self._request_times: List[float] = []
        self._error_times: List[str] = []
        self._lock = threading.RLock()

    def record_request(self, duration_ms: float, success: bool):
        """记录请求"""
        with self._lock:
            now = time.time()
            self._request_times.append((now, duration_ms, success))

            # 清理过期数据
            cutoff = now - self._window_size
            self._request_times = [
                t for t in self._request_times if t[0] > cutoff
            ]

    def get_stats(self) -> Dict[str, Any]:
        """获取性能统计"""
        with self._lock:
            if not self._request_times:
                return {}

            now = time.time()
            cutoff = now - self._window_size
            recent = [t for t in self._request_times if t[0] > cutoff]

            if not recent:
                return {}

            durations = [t[1] for t in recent]
            successes = sum(1 for t in recent if t[2])
            errors = len(recent) - successes

            sorted_durations = sorted(durations)
            n = len(sorted_durations)

            return {
                "window_seconds": self._window_size,
                "total_requests": len(recent),
                "success_count": successes,
                "error_count": errors,
                "success_rate": successes / len(recent),
                "avg_duration_ms": sum(durations) / len(durations),
                "min_duration_ms": min(durations),
                "max_duration_ms": max(durations),
                "p50_duration_ms": sorted_durations[int(n * 0.5)],
                "p95_duration_ms": sorted_durations[int(n * 0.95)] if n > 1 else sorted_durations[0],
                "p99_duration_ms": sorted_durations[int(n * 0.99)] if n > 1 else sorted_durations[0]
            }

    def detect_anomalies(self) -> List[Dict[str, Any]]:
        """检测异常"""
        stats = self.get_stats()
        anomalies = []

        if not stats:
            return anomalies

        # 高错误率
        if stats.get("error_count", 0) / max(stats.get("total_requests", 1), 1) > 0.1:
            anomalies.append({
                "type": "high_error_rate",
                "severity": "warning",
                "message": f"错误率超过10%: {stats['error_count']}/{stats['total_requests']}",
                "stats": stats
            })

        # 慢响应
        if stats.get("p95_duration_ms", 0) > 30000:  # 30秒
            anomalies.append({
                "type": "slow_response",
                "severity": "warning",
                "message": f"P95响应时间超过30秒: {stats['p95_duration_ms']}ms",
                "stats": stats
            })

        return anomalies


class AgentMonitor:
    """
    Agent监控服务

    整合所有监控功能
    """

    def __init__(self):
        self.alert_manager = AlertManager()
        self.session_monitor = SessionMonitor()
        self.performance_analyzer = PerformanceAnalyzer()
        self._running = False
        self._lock = threading.RLock()

    def start(self):
        """启动监控"""
        with self._lock:
            self._running = True
            logger.info("Agent monitor started")

    def stop(self):
        """停止监控"""
        with self._lock:
            self._running = False
            logger.info("Agent monitor stopped")

    def record_request(self, session_id: str, duration_ms: float, success: bool):
        """记录请求"""
        self.performance_analyzer.record_request(duration_ms, success)

    def get_full_status(self) -> Dict[str, Any]:
        """获取完整状态"""
        return {
            "monitor_running": self._running,
            "performance": self.performance_analyzer.get_stats(),
            "anomalies": self.performance_analyzer.detect_anomalies(),
            "active_sessions": len(self.session_monitor.get_active_sessions()),
            "recent_alerts": [
                {
                    "level": a.level.value,
                    "type": a.alert_type.value,
                    "message": a.message,
                    "timestamp": a.timestamp
                }
                for a in self.alert_manager.get_recent_alerts(limit=10)
            ]
        }

    def trigger_alert(
        self,
        level: AlertLevel,
        alert_type: AlertType,
        message: str,
        session_id: Optional[str] = None,
        details: Optional[Dict] = None
    ):
        """触发告警"""
        alert = Alert(
            level=level,
            alert_type=alert_type,
            message=message,
            session_id=session_id,
            details=details or {}
        )
        self.alert_manager.trigger_alert(alert)

        # 日志记录
        log_level = {
            AlertLevel.INFO: logging.INFO,
            AlertLevel.WARNING: logging.WARNING,
            AlertLevel.ERROR: logging.ERROR,
            AlertLevel.CRITICAL: logging.CRITICAL
        }.get(level, logging.INFO)

        logger.log(log_level, f"Alert: {alert_type.value} - {message}")


# 全局监控实例
_monitor: Optional[AgentMonitor] = None


def get_agent_monitor() -> AgentMonitor:
    """获取全局监控实例"""
    global _monitor
    if _monitor is None:
        _monitor = AgentMonitor()
        _monitor.start()
    return _monitor


def setup_monitoring_callbacks():
    """设置监控回调"""
    monitor = get_agent_monitor()

    # 设置告警回调
    def log_alert(alert: Alert):
        """日志告警"""
        logger.warning(
            f"Alert triggered: [{alert.level.value}] {alert.alert_type.value} - {alert.message}"
        )

    monitor.alert_manager.add_alert_callback(log_alert)
