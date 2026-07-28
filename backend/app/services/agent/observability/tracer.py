"""
Agent 追踪器
分布式追踪：TraceId, SpanId, 事件记录
"""

import time
import json
import logging
import uuid
import traceback
from typing import Optional, Any, Dict, List
from datetime import datetime
from enum import Enum
from contextvars import ContextVar
from dataclasses import dataclass, asdict, field
import threading

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    """事件类型"""
    REQUEST_RECEIVED = "request_received"
    REASONING_STARTED = "reasoning_started"
    STEP_STARTED = "step_started"
    STEP_COMPLETED = "step_completed"
    TOOL_CALLED = "tool_called"
    TOOL_STARTED = "tool_started"
    TOOL_COMPLETED = "tool_completed"
    TOOL_FAILED = "tool_failed"
    LLM_CALL_STARTED = "llm_call_started"
    LLM_CALL_COMPLETED = "llm_call_completed"
    LLM_CALL_FAILED = "llm_call_failed"
    MEMORY_ACCESSED = "memory_accessed"
    CHECKPOINT_SAVED = "checkpoint_saved"
    CHECKPOINT_LOADED = "checkpoint_loaded"
    REASONING_COMPLETED = "reasoning_completed"
    ERROR = "error"
    CIRCUIT_BROKEN = "circuit_broken"
    RATE_LIMITED = "rate_limited"
    SESSION_STARTED = "session_started"
    SESSION_ENDED = "session_ended"


@dataclass
class AgentEvent:
    """Agent事件"""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    event_type: EventType = EventType.REQUEST_RECEIVED
    trace_id: str = ""
    span_id: str = ""
    parent_span_id: str = ""
    session_id: str = ""
    step: int = 0
    tool_name: str = ""
    duration_ms: int = 0
    success: bool = True
    error_type: str = ""
    error_message: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_log_format(self) -> str:
        """转换为结构化日志格式"""
        return json.dumps({
            "timestamp": self.timestamp,
            "event": self.event_type.value,
            "trace": self.trace_id,
            "span": self.span_id,
            "parent_span": self.parent_span_id,
            "session": self.session_id,
            "step": self.step,
            "tool": self.tool_name,
            "duration_ms": self.duration_ms,
            "success": self.success,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "metadata": self.metadata
        }, ensure_ascii=False)


class AgentTracer:
    """
    Agent 追踪器

    功能：
    1. 分布式追踪（TraceId, SpanId）
    2. 事件记录
    3. 性能追踪
    """

    def __init__(self, service_name: str = "agent"):
        self.service_name = service_name
        self._events: List[AgentEvent] = []
        self._current_trace_id: Optional[str] = None
        self._span_counter = 0
        self._trace_id_var: ContextVar[str] = ContextVar('trace_id', default='')
        self._parent_span_var: ContextVar[str] = ContextVar('parent_span', default='')
        self._lock = threading.RLock()
        self._max_events = 1000

    def start_trace(self, session_id: str, metadata: Dict = None) -> str:
        """开始追踪"""
        trace_id = f"{self.service_name}-{uuid.uuid4().hex[:16]}"
        self._current_trace_id = trace_id
        self._trace_id_var.set(trace_id)
        self._span_counter = 0
        self._events = []

        with self._lock:
            self._emit(
                EventType.SESSION_STARTED,
                session_id=session_id,
                metadata={
                    "service": self.service_name,
                    **(metadata or {})
                }
            )

        return trace_id

    def end_trace(self, session_id: str, success: bool = True, metadata: Dict = None):
        """结束追踪"""
        with self._lock:
            self._emit(
                EventType.SESSION_ENDED if success else EventType.ERROR,
                session_id=session_id,
                success=success,
                metadata=metadata or {}
            )

    def create_span(self, parent_span_id: str = "") -> str:
        """创建新的Span"""
        self._span_counter += 1
        span_id = f"{self._span_counter:04d}"
        self._parent_span_var.set(parent_span_id or span_id)
        return span_id

    def start_llm_call(self, session_id: str, model: str = "") -> str:
        """开始LLM调用"""
        span_id = self.create_span()
        with self._lock:
            self._emit(
                EventType.LLM_CALL_STARTED,
                session_id=session_id,
                span_id=span_id,
                metadata={"model": model}
            )
        return span_id

    def end_llm_call(
        self,
        session_id: str,
        span_id: str,
        success: bool = True,
        duration_ms: int = 0,
        tokens_used: int = 0,
        error: str = ""
    ):
        """结束LLM调用"""
        with self._lock:
            self._emit(
                EventType.LLM_CALL_COMPLETED if success else EventType.LLM_CALL_FAILED,
                session_id=session_id,
                span_id=span_id,
                duration_ms=duration_ms,
                success=success,
                error_message=error,
                metadata={
                    "tokens_used": tokens_used,
                    "parent_span": self._parent_span_var.get()
                }
            )

    def start_step(self, step: int, session_id: str) -> str:
        """开始推理步骤"""
        span_id = self.create_span()
        with self._lock:
            self._emit(
                EventType.STEP_STARTED,
                session_id=session_id,
                step=step,
                span_id=span_id
            )
        return span_id

    def end_step(
        self,
        step: int,
        session_id: str,
        span_id: str,
        success: bool = True,
        duration_ms: int = 0
    ):
        """结束推理步骤"""
        with self._lock:
            self._emit(
                EventType.STEP_COMPLETED,
                session_id=session_id,
                step=step,
                span_id=span_id,
                duration_ms=duration_ms,
                success=success,
                metadata={"parent_span": self._parent_span_var.get()}
            )

    def record_tool_call(
        self,
        tool_name: str,
        arguments: Dict,
        step: int,
        session_id: str
    ) -> str:
        """记录工具调用"""
        span_id = self.create_span()
        with self._lock:
            self._emit(
                EventType.TOOL_CALLED,
                session_id=session_id,
                step=step,
                tool_name=tool_name,
                span_id=span_id,
                metadata={
                    "arguments": self._truncate_dict(arguments, 200),
                    "parent_span": self._parent_span_var.get()
                }
            )
        return span_id

    def record_tool_start(
        self,
        tool_name: str,
        step: int,
        session_id: str,
        span_id: str
    ):
        """记录工具开始执行"""
        with self._lock:
            self._emit(
                EventType.TOOL_STARTED,
                session_id=session_id,
                step=step,
                tool_name=tool_name,
                span_id=span_id
            )

    def record_tool_result(
        self,
        tool_name: str,
        success: bool,
        duration_ms: int,
        step: int,
        session_id: str,
        span_id: str,
        error: str = "",
        result_size: int = 0
    ):
        """记录工具结果"""
        with self._lock:
            self._emit(
                EventType.TOOL_COMPLETED if success else EventType.TOOL_FAILED,
                session_id=session_id,
                step=step,
                tool_name=tool_name,
                span_id=span_id,
                duration_ms=duration_ms,
                success=success,
                error_message=error,
                metadata={
                    "result_size": result_size,
                    "parent_span": self._parent_span_var.get()
                }
            )

    def record_error(
        self,
        error: Exception,
        step: int,
        session_id: str,
        context: str = ""
    ):
        """记录错误"""
        with self._lock:
            self._emit(
                EventType.ERROR,
                session_id=session_id,
                step=step,
                success=False,
                error_type=type(error).__name__,
                error_message=str(error),
                metadata={
                    "context": context,
                    "traceback": self._truncate_string(traceback.format_exc(), 500)
                }
            )

    def record_circuit_broken(self, circuit_name: str, session_id: str):
        """记录熔断器触发"""
        with self._lock:
            self._emit(
                EventType.CIRCUIT_BROKEN,
                session_id=session_id,
                tool_name=circuit_name,
                success=False,
                metadata={"circuit": circuit_name}
            )

    def record_rate_limited(self, reason: str, session_id: str, identifier: str = ""):
        """记录限流"""
        with self._lock:
            self._emit(
                EventType.RATE_LIMITED,
                session_id=session_id,
                success=False,
                error_message=reason,
                metadata={"reason": reason, "identifier": identifier}
            )

    def _emit(
        self,
        event_type: EventType,
        session_id: str,
        step: int = 0,
        tool_name: str = "",
        span_id: str = "",
        duration_ms: int = 0,
        success: bool = True,
        error_type: str = "",
        error_message: str = "",
        metadata: Dict = None
    ):
        """发出事件"""
        event = AgentEvent(
            event_type=event_type,
            trace_id=self._current_trace_id or "",
            span_id=span_id,
            parent_span_id=self._parent_span_var.get(),
            session_id=session_id,
            step=step,
            tool_name=tool_name,
            duration_ms=duration_ms,
            success=success,
            error_type=error_type,
            error_message=error_message,
            metadata=metadata or {}
        )

        self._events.append(event)

        # 保持事件数量限制
        if len(self._events) > self._max_events:
            self._events = self._events[-self._max_events:]

        # 输出到日志
        log_level = logging.INFO if success else logging.WARNING
        logger.log(
            log_level,
            event.to_log_format(),
            extra={"agent_event": True}
        )

    def _truncate_dict(self, d: Dict, max_len: int) -> Dict:
        """截断字典"""
        result = {}
        total = 0
        for k, v in d.items():
            v_str = str(v)
            if len(v_str) > 100:
                v_str = v_str[:100] + "..."
            total += len(k) + len(v_str)
            if total > max_len:
                result[k] = "...(truncated)"
                break
            result[k] = v_str
        return result

    def _truncate_string(self, s: str, max_len: int) -> str:
        """截断字符串"""
        if len(s) <= max_len:
            return s
        return s[:max_len] + "...(truncated)"

    def get_trace(self) -> List[Dict]:
        """获取完整追踪"""
        with self._lock:
            return [e.to_dict() for e in self._events]

    def get_summary(self) -> Dict:
        """获取追踪摘要"""
        with self._lock:
            if not self._events:
                return {}

            total_duration = 0
            tool_calls = 0
            tool_duration = 0
            llm_calls = 0
            llm_duration = 0
            llm_tokens = 0
            errors = 0
            steps = 0

            for event in self._events:
                if event.duration_ms > 0:
                    total_duration += event.duration_ms

                if event.event_type == EventType.TOOL_CALLED:
                    tool_calls += 1
                elif event.event_type == EventType.TOOL_COMPLETED:
                    tool_duration += event.duration_ms
                elif event.event_type == EventType.LLM_CALL_COMPLETED:
                    llm_calls += 1
                    llm_duration += event.duration_ms
                    llm_tokens += event.metadata.get("tokens_used", 0)
                elif event.event_type == EventType.STEP_COMPLETED:
                    steps += 1

                if not event.success:
                    errors += 1

            return {
                "trace_id": self._current_trace_id,
                "total_events": len(self._events),
                "total_duration_ms": total_duration,
                "steps": steps,
                "tool_calls": tool_calls,
                "tool_duration_ms": tool_duration,
                "llm_calls": llm_calls,
                "llm_duration_ms": llm_duration,
                "llm_tokens_used": llm_tokens,
                "errors": errors,
                "error_rate": errors / len(self._events) if self._events else 0
            }

    def get_timeline(self) -> List[Dict]:
        """获取时间线视图"""
        with self._lock:
            timeline = []
            for event in self._events:
                timeline.append({
                    "timestamp": event.timestamp,
                    "type": event.event_type.value,
                    "name": event.tool_name or event.event_type.value,
                    "step": event.step,
                    "duration": event.duration_ms,
                    "success": event.success
                })
            return timeline

    def clear(self):
        """清空追踪"""
        with self._lock:
            self._events.clear()
            self._current_trace_id = None
            self._span_counter = 0


# 全局追踪器
_tracer: Optional[AgentTracer] = None


def get_tracer() -> AgentTracer:
    """获取全局追踪器"""
    global _tracer
    if _tracer is None:
        _tracer = AgentTracer()
    return _tracer
