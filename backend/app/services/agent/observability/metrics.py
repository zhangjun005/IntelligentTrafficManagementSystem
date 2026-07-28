"""
Agent 指标收集器
Prometheus风格指标：Counter, Histogram, Gauge
"""

import time
import logging
import threading
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from collections import defaultdict
import math

logger = logging.getLogger(__name__)


@dataclass
class HistogramBucket:
    """直方图桶"""
    le: float  # <= le
    count: int = 0


class Counter:
    """计数器"""

    def __init__(self, name: str, description: str = "", labels: List[str] = None):
        self.name = name
        self.description = description
        self.labels = labels or []
        self._values: Dict[tuple, float] = defaultdict(float)
        self._lock = threading.RLock()

    def inc(self, value: float = 1, **label_values):
        """递增计数器"""
        key = self._get_key(label_values)
        with self._lock:
            self._values[key] += value

    def get(self, **label_values) -> float:
        """获取当前值"""
        key = self._get_key(label_values)
        with self._lock:
            return self._values.get(key, 0)

    def _get_key(self, label_values: dict) -> tuple:
        """获取标签键"""
        if not self.labels:
            # 如果没有定义labels，则使用传入的label_values作为键
            if label_values:
                return tuple(sorted(label_values.items()))
            return ()
        return tuple(label_values.get(label, None) for label in self.labels)

    def get_all(self) -> Dict:
        """获取所有值"""
        with self._lock:
            result = {}
            for key, value in self._values.items():
                if self.labels:
                    labels_dict = dict(zip(self.labels, key))
                    result[f"{self.name}{self._format_labels(labels_dict)}"] = value
                else:
                    result[self.name] = value
            return result


class Gauge:
    """仪表"""

    def __init__(self, name: str, description: str = "", labels: List[str] = None):
        self.name = name
        self.description = description
        self.labels = labels or []
        self._values: Dict[tuple, float] = defaultdict(float)
        self._lock = threading.RLock()

    def set(self, value: float, **label_values):
        """设置值"""
        key = self._get_key(label_values)
        with self._lock:
            self._values[key] = value

    def inc(self, value: float = 1, **label_values):
        """递增"""
        key = self._get_key(label_values)
        with self._lock:
            self._values[key] += value

    def dec(self, value: float = 1, **label_values):
        """递减"""
        key = self._get_key(label_values)
        with self._lock:
            self._values[key] -= value

    def get(self, **label_values) -> float:
        """获取当前值"""
        key = self._get_key(label_values)
        with self._lock:
            return self._values.get(key, 0)

    def _get_key(self, label_values: dict) -> tuple:
        if not self.labels:
            if label_values:
                return tuple(sorted(label_values.items()))
            return ()
        return tuple(label_values.get(label, None) for label in self.labels)

    def get_all(self) -> Dict:
        with self._lock:
            result = {}
            for key, value in self._values.items():
                if self.labels:
                    labels_dict = dict(zip(self.labels, key))
                    result[f"{self.name}{self._format_labels(labels_dict)}"] = value
                else:
                    result[self.name] = value
            return result

    def _format_labels(self, labels: dict) -> str:
        if not labels:
            return ""
        return "{" + ",".join(f'{k}="{v}"' for k, v in labels.items()) + "}"


class Histogram:
    """直方图"""

    DEFAULT_BUCKETS = (
        0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300
    )

    def __init__(
        self,
        name: str,
        description: str = "",
        labels: List[str] = None,
        buckets: tuple = None
    ):
        self.name = name
        self.description = description
        self.labels = labels or []
        self.buckets = buckets or self.DEFAULT_BUCKETS
        self._counts: Dict[tuple, Dict[float, int]] = defaultdict(
            lambda: {b: 0 for b in self.buckets}
        )
        self._sums: Dict[tuple, float] = defaultdict(float)
        self._totals: Dict[tuple, int] = defaultdict(int)
        self._lock = threading.RLock()

    def observe(self, value: float, **label_values):
        """观察值"""
        key = self._get_key(label_values)
        with self._lock:
            # 更新桶
            for bucket_le in self.buckets:
                if value <= bucket_le:
                    self._counts[key][bucket_le] += 1

            # 更新总和和总数
            self._sums[key] += value
            self._totals[key] += 1

    def get_stats(self, **label_values) -> dict:
        """获取统计"""
        key = self._get_key(label_values)
        with self._lock:
            if key not in self._totals or self._totals[key] == 0:
                return {}

            total = self._totals[key]
            sum_val = self._sums[key]

            # 计算分位数
            sorted_buckets = sorted(self.buckets)
            values = []
            cumulative = 0
            for le in sorted_buckets:
                cumulative += self._counts[key][le]
                values.append((le, cumulative / total))

            percentiles = {}
            for p in [0.5, 0.9, 0.95, 0.99]:
                target = p * total
                cumulative = 0
                for le, count in values:
                    cumulative += count
                    if cumulative >= target:
                        percentiles[f"p{int(p*100)}"] = le
                        break

            return {
                "count": total,
                "sum": sum_val,
                "mean": sum_val / total if total > 0 else 0,
                **percentiles,
                "buckets": {
                    f"le_{le}": self._counts[key][le]
                    for le in self.buckets
                }
            }

    def _get_key(self, label_values: dict) -> tuple:
        if not self.labels:
            return ()
        return tuple(label_values.get(label, None) for label in self.labels)

    def _format_labels(self, labels: dict) -> str:
        if not labels:
            return ""
        return "{" + ",".join(f'{k}="{v}"' for k, v in labels.items()) + "}"


class AgentMetrics:
    """
    Agent 指标收集器

    收集：
    1. 请求计数
    2. 延迟分布
    3. 错误率
    4. 工具使用统计
    """

    def __init__(self):
        # 请求指标
        self.requests_total = Counter(
            "agent_requests_total",
            "Total agent requests",
            ["status", "reason"]
        )
        self.requests_in_progress = Gauge(
            "agent_requests_in_progress",
            "Agent requests in progress",
            []
        )

        # 延迟指标
        self.request_duration = Histogram(
            "agent_request_duration_seconds",
            "Agent request duration",
            ["status"],
            buckets=(0.1, 0.5, 1, 2, 5, 10, 30, 60, 120, 300)
        )

        # LLM指标
        self.llm_calls_total = Counter(
            "agent_llm_calls_total",
            "Total LLM calls",
            ["status"]
        )
        self.llm_duration = Histogram(
            "agent_llm_duration_seconds",
            "LLM call duration",
            ["status"]
        )
        self.llm_tokens = Counter(
            "agent_llm_tokens_total",
            "Total LLM tokens used",
            ["type"]  # prompt/completion
        )

        # 工具指标
        self.tool_calls_total = Counter(
            "agent_tool_calls_total",
            "Total tool calls",
            ["tool", "status"]
        )
        self.tool_duration = Histogram(
            "agent_tool_duration_seconds",
            "Tool call duration",
            ["tool", "status"]
        )

        # 推理步骤指标
        self.reasoning_steps = Histogram(
            "agent_reasoning_steps",
            "Number of reasoning steps per request",
            []
        )

        # 错误指标
        self.errors_total = Counter(
            "agent_errors_total",
            "Total errors",
            ["type", "source"]
        )

        # 熔断器指标
        self.circuit_breaker_trips = Counter(
            "agent_circuit_breaker_trips_total",
            "Total circuit breaker trips",
            ["circuit"]
        )

        # 限流指标
        self.rate_limited = Counter(
            "agent_rate_limited_total",
            "Total rate limited requests",
            ["reason"]
        )

        # 会话指标
        self.active_sessions = Gauge(
            "agent_active_sessions",
            "Active agent sessions",
            []
        )
        self.sessions_total = Counter(
            "agent_sessions_total",
            "Total sessions",
            ["reason"]  # completed, abandoned, error
        )

        # 工具注册表
        self._counters: Dict[str, Counter] = {}
        self._gauges: Dict[str, Gauge] = {}
        self._histograms: Dict[str, Histogram] = {}

        # 注册预定义指标
        self._register_standard_metrics()

    def _register_standard_metrics(self):
        """注册标准指标"""
        self._counters["requests_total"] = self.requests_total
        self._gauges["requests_in_progress"] = self.requests_in_progress
        self._histograms["request_duration"] = self.request_duration
        self._counters["llm_calls_total"] = self.llm_calls_total
        self._histograms["llm_duration"] = self.llm_duration
        self._counters["llm_tokens"] = self.llm_tokens
        self._counters["tool_calls_total"] = self.tool_calls_total
        self._histograms["tool_duration"] = self.tool_duration
        self._histograms["reasoning_steps"] = self.reasoning_steps
        self._counters["errors_total"] = self.errors_total
        self._counters["circuit_breaker_trips"] = self.circuit_breaker_trips
        self._counters["rate_limited"] = self.rate_limited
        self._gauges["active_sessions"] = self.active_sessions
        self._counters["sessions_total"] = self.sessions_total

    def get_all_metrics(self) -> Dict:
        """获取所有指标"""
        metrics = {}

        # 收集计数器
        for name, counter in self._counters.items():
            metrics.update(counter.get_all())

        # 收集仪表
        for name, gauge in self._gauges.items():
            metrics.update(gauge.get_all())

        # 收集直方图
        for name, histogram in self._histograms.items():
            stats = histogram.get_stats()
            if stats:
                metrics[f"{histogram.name}_stats"] = stats

        return metrics

    def get_prometheus_format(self) -> str:
        """获取Prometheus格式的指标"""
        lines = []
        metrics = self.get_all_metrics()

        for name, value in metrics.items():
            if isinstance(value, dict):
                # 跳过直方图统计
                continue
            if isinstance(value, float):
                lines.append(f"{name} {value:.6f}")
            else:
                lines.append(f"{name} {value}")

        return "\n".join(lines) + "\n"

    def get_stats_summary(self) -> Dict:
        """获取统计摘要"""
        return {
            "requests": {
                "total": self.requests_total.get(status="success") + self.requests_total.get(status="error"),
                "in_progress": self.requests_in_progress.get(),
                "success_rate": self._calc_success_rate()
            },
            "latency": self.request_duration.get_stats(),
            "llm": {
                "total_calls": self.llm_calls_total.get(status="success") + self.llm_calls_total.get(status="error"),
                "avg_duration": self._get_avg_llm_duration(),
                "tokens": {
                    "prompt": self.llm_tokens.get(type="prompt"),
                    "completion": self.llm_tokens.get(type="completion")
                }
            },
            "tools": {
                "total_calls": self.tool_calls_total.get(tool="all", status="success"),
                "most_used": self._get_top_tools(5)
            },
            "errors": {
                "total": self.errors_total.get(),
                "by_type": self._get_errors_by_type()
            },
            "circuit_breakers": {
                "trips": self.circuit_breaker_trips.get()
            },
            "rate_limiting": {
                "limited": self.rate_limited.get()
            },
            "sessions": {
                "active": self.active_sessions.get(),
                "total": self.sessions_total.get(reason="completed")
            }
        }

    def _calc_success_rate(self) -> float:
        """计算成功率"""
        success = self.requests_total.get(status="success")
        error = self.requests_total.get(status="error")
        total = success + error
        return success / total if total > 0 else 1.0

    def _get_avg_llm_duration(self) -> float:
        """获取平均LLM延迟"""
        stats = self.llm_duration.get_stats()
        return stats.get("mean", 0)

    def _get_top_tools(self, n: int) -> List[Dict]:
        """获取使用最多的工具"""
        # 这里简化实现，实际需要从tool_calls_total中聚合
        return []

    def _get_errors_by_type(self) -> Dict:
        """获取按类型分类的错误"""
        return {}

    def reset(self):
        """重置所有指标"""
        for counter in self._counters.values():
            counter._values.clear()
        for gauge in self._gauges.values():
            gauge._values.clear()
        for histogram in self._histograms.values():
            histogram._counts.clear()
            histogram._sums.clear()
            histogram._totals.clear()


# 便捷的指标记录函数
def record_request_start():
    """记录请求开始"""
    get_metrics().requests_in_progress.inc()


def record_request_end(success: bool, duration: float):
    """记录请求结束"""
    get_metrics().requests_in_progress.dec()
    status = "success" if success else "error"
    get_metrics().requests_total.inc(status=status, reason="completed")
    get_metrics().request_duration.observe(duration, status=status)


def record_llm_call(success: bool, duration: float, tokens: int = 0):
    """记录LLM调用"""
    status = "success" if success else "error"
    get_metrics().llm_calls_total.inc(status=status)
    get_metrics().llm_duration.observe(duration, status=status)
    if tokens > 0:
        get_metrics().llm_tokens.inc(tokens, type="total")


def record_tool_call(tool_name: str, success: bool, duration: float):
    """记录工具调用"""
    status = "success" if success else "error"
    get_metrics().tool_calls_total.inc(tool=tool_name, status=status)
    get_metrics().tool_duration.observe(duration, tool=tool_name, status=status)


def record_error(error_type: str, source: str):
    """记录错误"""
    get_metrics().errors_total.inc(type=error_type, source=source)


def record_circuit_breaker_trip(circuit_name: str):
    """记录熔断器触发"""
    get_metrics().circuit_breaker_trips.inc(circuit=circuit_name)


# 全局指标实例
_metrics: Optional[AgentMetrics] = None


def get_metrics() -> AgentMetrics:
    """获取全局指标实例"""
    global _metrics
    if _metrics is None:
        _metrics = AgentMetrics()
    return _metrics
