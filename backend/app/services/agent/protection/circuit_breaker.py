"""
熔断器和限流器
保护Agent系统不被异常请求淹没

功能：
1. CircuitBreaker - 熔断器，防止级联故障
2. RateLimiter - 滑动窗口限流
3. TokenBucket - 令牌桶限流
"""

import time
import asyncio
import logging
from typing import Optional, Callable, Any, Dict
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from collections import defaultdict
import threading
import hashlib

logger = logging.getLogger(__name__)


class CircuitState(str, Enum):
    """熔断器状态"""
    CLOSED = "closed"           # 正常，熔断器关闭
    OPEN = "open"              # 打开，拒绝请求
    HALF_OPEN = "half_open"    # 半开，允许部分请求


@dataclass
class CircuitBreakerConfig:
    """熔断器配置"""
    failure_threshold: int = 5           # 连续失败次数阈值
    success_threshold: int = 2           # 半开后连续成功次数阈值
    timeout: float = 60.0              # 熔断超时（秒）
    half_open_max_calls: int = 3       # 半开状态最大允许调用数
    slow_call_threshold: float = 30.0   # 慢调用阈值（秒）
    slow_call_volume_threshold: int = 3  # 慢调用数量阈值


@dataclass
class CircuitBreakerStats:
    """熔断器统计"""
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    rejected_calls: int = 0
    slow_calls: int = 0
    circuit_opened: int = 0
    last_failure_time: Optional[str] = None
    last_failure_message: Optional[str] = None


class CircuitBreakerOpenError(Exception):
    """熔断器打开异常"""

    def __init__(self, circuit_name: str, message: str = ""):
        self.circuit_name = circuit_name
        self.message = message or f"Circuit breaker '{circuit_name}' is OPEN"
        super().__init__(self.message)


class RateLimitExceededError(Exception):
    """限流超限异常"""

    def __init__(self, identifier: str, retry_after: float = 0):
        self.identifier = identifier
        self.retry_after = retry_after
        self.message = f"Rate limit exceeded for '{identifier}', retry after {retry_after:.1f}s"
        super().__init__(self.message)


class CircuitBreaker:
    """
    熔断器实现

    状态转换:
    CLOSED ──(连续失败达到阈值)──▶ OPEN
        ▲                              │
        │                              │
        │                         (超时后)
        │                              ▼
        └──(连续成功达到阈值)──▶ HALF_OPEN
                                    │
                                    │(失败)
                                    ▼
                                  OPEN
    """

    def __init__(self, name: str, config: CircuitBreakerConfig = None):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[float] = None
        self._half_open_calls = 0
        self._slow_call_count = 0
        self._stats = CircuitBreakerStats()
        self._lock = threading.RLock()
        self._state_change_callbacks: list[Callable] = []

    def on_state_change(self, callback: Callable[[str, CircuitState, CircuitState], None]):
        """注册状态变化回调"""
        self._state_change_callbacks.append(callback)

    async def call(self, func: Callable, *args, **kwargs) -> Any:
        """带熔断保护的调用"""
        # 检查是否可以调用
        if not self._can_execute():
            self._stats.rejected_calls += 1
            raise CircuitBreakerOpenError(self.name)

        # 如果是半开状态，检查调用数限制
        with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                if self._half_open_calls >= self.config.half_open_max_calls:
                    self._stats.rejected_calls += 1
                    raise CircuitBreakerOpenError(
                        self.name,
                        f"{self.name} half_open call limit reached"
                    )
                self._half_open_calls += 1

        self._stats.total_calls += 1
        start_time = time.time()

        try:
            # 执行调用
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                result = func(*args, **kwargs)

            duration = time.time() - start_time

            # 处理慢调用
            if duration > self.config.slow_call_threshold:
                self._slow_call_count += 1
                self._stats.slow_calls += 1
                logger.warning(
                    f"Slow call in '{self.name}': {duration:.2f}s "
                    f"(threshold: {self.config.slow_call_threshold}s)"
                )

            self._on_success()
            return result

        except Exception as e:
            self._on_failure(str(e))
            raise

    def _can_execute(self) -> bool:
        """检查是否可以执行调用"""
        with self._lock:
            if self._state == CircuitState.CLOSED:
                return True

            if self._state == CircuitState.OPEN:
                # 检查超时
                if self._last_failure_time:
                    elapsed = time.time() - self._last_failure_time
                    if elapsed >= self.config.timeout:
                        self._transition_to(CircuitState.HALF_OPEN)
                        return True
                return False

            # HALF_OPEN 状态
            return True

    def _transition_to(self, new_state: CircuitState):
        """状态转换"""
        old_state = self._state
        if old_state == new_state:
            return

        self._state = new_state

        # 重置计数器
        if new_state == CircuitState.HALF_OPEN:
            self._half_open_calls = 0
            self._success_count = 0
        elif new_state == CircuitState.CLOSED:
            self._failure_count = 0
            self._slow_call_count = 0

        logger.info(f"Circuit breaker '{self.name}': {old_state.value} -> {new_state.value}")

        # 触发回调
        for callback in self._state_change_callbacks:
            try:
                callback(self.name, old_state, new_state)
            except Exception as e:
                logger.error(f"Circuit breaker callback error: {e}")

    def _on_success(self):
        """处理成功调用"""
        with self._lock:
            self._failure_count = 0

            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.config.success_threshold:
                    self._transition_to(CircuitState.CLOSED)

            self._stats.successful_calls += 1

    def _on_failure(self, error: str):
        """处理失败调用"""
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            self._stats.failed_calls += 1
            self._stats.last_failure_time = datetime.now().isoformat()
            self._stats.last_failure_message = error[:200]

            if self._state == CircuitState.HALF_OPEN:
                # 半开状态失败，直接打开
                self._transition_to(CircuitState.OPEN)
                self._stats.circuit_opened += 1
                logger.warning(
                    f"Circuit breaker '{self.name}' OPENED after half_open failure"
                )

            elif self._state == CircuitState.CLOSED:
                if self._failure_count >= self.config.failure_threshold:
                    self._transition_to(CircuitState.OPEN)
                    self._stats.circuit_opened += 1
                    logger.warning(
                        f"Circuit breaker '{self.name}' OPENED after "
                        f"{self._failure_count} consecutive failures"
                    )

    def get_state(self) -> CircuitState:
        """获取当前状态"""
        return self._state

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._lock:
            return {
                "name": self.name,
                "state": self._state.value,
                "failure_count": self._failure_count,
                "success_count": self._success_count,
                "half_open_calls": self._half_open_calls,
                "stats": {
                    "total_calls": self._stats.total_calls,
                    "successful_calls": self._stats.successful_calls,
                    "failed_calls": self._stats.failed_calls,
                    "rejected_calls": self._stats.rejected_calls,
                    "slow_calls": self._stats.slow_calls,
                    "circuit_opened": self._stats.circuit_opened,
                    "success_rate": (
                        self._stats.successful_calls / self._stats.total_calls
                        if self._stats.total_calls > 0 else 0
                    )
                }
            }

    def reset(self):
        """重置熔断器"""
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._success_count = 0
            self._half_open_calls = 0
            self._last_failure_time = None


class RateLimiter:
    """
    滑动窗口限流器

    使用滑动窗口算法实现精确限流
    """

    def __init__(
        self,
        max_calls: int,
        window_seconds: float,
        key_prefix: str = "rate_limit"
    ):
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self.key_prefix = key_prefix
        self._calls: Dict[str, list[float]] = defaultdict(list)
        self._lock = threading.RLock()

    def _get_key(self, identifier: str = "global") -> str:
        """获取限流键"""
        return f"{self.key_prefix}:{identifier}"

    def is_allowed(self, identifier: str = "global") -> bool:
        """检查是否允许调用"""
        key = self._get_key(identifier)
        now = time.time()
        window_start = now - self.window_seconds

        with self._lock:
            # 清理过期记录
            self._calls[key] = [t for t in self._calls[key] if t > window_start]

            # 检查限制
            if len(self._calls[key]) >= self.max_calls:
                return False

            # 记录调用
            self._calls[key].append(now)
            return True

    def check(self, identifier: str = "global") -> tuple[bool, Dict]:
        """检查并返回详细信息"""
        key = self._get_key(identifier)
        now = time.time()
        window_start = now - self.window_seconds

        with self._lock:
            # 清理过期记录
            self._calls[key] = [t for t in self._calls[key] if t > window_start]

            current_count = len(self._calls[key])
            allowed = current_count < self.max_calls

            # 计算重置时间
            reset_time = 0
            if self._calls[key]:
                oldest = min(self._calls[key])
                reset_time = oldest + self.window_seconds - now

            remaining = max(0, self.max_calls - current_count)

            return allowed, {
                "allowed": allowed,
                "current_count": current_count,
                "max_calls": self.max_calls,
                "remaining": remaining,
                "reset_in_seconds": max(0, reset_time)
            }

    def get_remaining(self, identifier: str = "global") -> int:
        """获取剩余调用次数"""
        key = self._get_key(identifier)
        now = time.time()
        window_start = now - self.window_seconds

        with self._lock:
            active_calls = [t for t in self._calls[key] if t > window_start]
            return max(0, self.max_calls - len(active_calls))

    def get_reset_time(self, identifier: str = "global") -> float:
        """获取限流重置时间戳"""
        key = self._get_key(identifier)

        with self._lock:
            if not self._calls[key]:
                return 0

            oldest = min(self._calls[key])
            return oldest + self.window_seconds

    def reset(self, identifier: str = "global"):
        """重置限流器"""
        key = self._get_key(identifier)
        with self._lock:
            if key in self._calls:
                del self._calls[key]

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._lock:
            total_calls = sum(len(calls) for calls in self._calls.values())
            return {
                "max_calls": self.max_calls,
                "window_seconds": self.window_seconds,
                "tracked_identifiers": len(self._calls),
                "total_calls_in_window": total_calls
            }


class TokenBucket:
    """
    令牌桶限流器

    支持突发流量的平滑限流
    """

    def __init__(
        self,
        capacity: int,
        refill_rate: float,  # 每秒补充的令牌数
        key_prefix: str = "token_bucket"
    ):
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.key_prefix = key_prefix
        self._buckets: Dict[str, tuple[float, float]] = {}  # (tokens, last_refill)
        self._lock = threading.RLock()

    def _get_key(self, identifier: str = "global") -> str:
        return f"{self.key_prefix}:{identifier}"

    def _refill(self, tokens: float, last_refill: float) -> tuple[float, float]:
        """补充令牌"""
        now = time.time()
        elapsed = now - last_refill
        new_tokens = min(self.capacity, tokens + elapsed * self.refill_rate)
        return new_tokens, now

    def consume(self, tokens: int = 1, identifier: str = "global") -> bool:
        """尝试消耗令牌"""
        key = self._get_key(identifier)

        with self._lock:
            if key not in self._buckets:
                self._buckets[key] = (float(self.capacity), time.time())

            tokens_available, last_refill = self._buckets[key]
            tokens_available, last_refill = self._refill(tokens_available, last_refill)

            if tokens_available >= tokens:
                self._buckets[key] = (tokens_available - tokens, last_refill)
                return True

            self._buckets[key] = (tokens_available, last_refill)
            return False

    def get_available(self, identifier: str = "global") -> float:
        """获取可用令牌数"""
        key = self._get_key(identifier)

        with self._lock:
            if key not in self._buckets:
                return float(self.capacity)

            tokens_available, last_refill = self._buckets[key]
            tokens_available, _ = self._refill(tokens_available, last_refill)
            return tokens_available

    def get_wait_time(self, tokens: int = 1, identifier: str = "global") -> float:
        """获取需要等待的时间（秒）"""
        available = self.get_available(identifier)
        if available >= tokens:
            return 0
        return (tokens - available) / self.refill_rate


class AgentProtectionService:
    """
    Agent 保护服务

    整合熔断器和限流器，保护Agent系统
    """

    def __init__(self):
        # LLM调用熔断器
        self.llm_circuit_breaker = CircuitBreaker(
            name="llm",
            config=CircuitBreakerConfig(
                failure_threshold=3,
                success_threshold=2,
                timeout=30.0,
                slow_call_threshold=20.0
            )
        )

        # 工具调用熔断器（按工具名区分）
        self.tool_circuit_breakers: Dict[str, CircuitBreaker] = {}

        # 数据库熔断器
        self.db_circuit_breaker = CircuitBreaker(
            name="database",
            config=CircuitBreakerConfig(
                failure_threshold=5,
                timeout=60.0
            )
        )

        # 全局限流
        self.global_rate_limiter = RateLimiter(
            max_calls=100,
            window_seconds=60,
            key_prefix="agent_global"
        )

        # 单会话限流
        self.session_rate_limiter = RateLimiter(
            max_calls=30,
            window_seconds=60,
            key_prefix="agent_session"
        )

        # Token限流（令牌桶）
        self.token_bucket = TokenBucket(
            capacity=100000,
            refill_rate=50000,  # 每秒补充50000个令牌
            key_prefix="agent_token"
        )

        self._current_token_usage = 0

        # 注册状态变化日志
        self.llm_circuit_breaker.on_state_change(
            lambda name, old, new: logger.warning(
                f"Circuit breaker state change: {name} {old.value} -> {new.value}"
            )
        )

    def get_tool_circuit_breaker(self, tool_name: str) -> CircuitBreaker:
        """获取工具对应的熔断器"""
        if tool_name not in self.tool_circuit_breakers:
            self.tool_circuit_breakers[tool_name] = CircuitBreaker(
                name=f"tool_{tool_name}",
                config=CircuitBreakerConfig(
                    failure_threshold=10,   # 提高阈值，避免 LLM 单次幻觉参数就打爆熔断
                    timeout=30.0            # 30s 后恢复（更宽容）
                )
            )
        return self.tool_circuit_breakers[tool_name]

    async def check_limits(
        self,
        session_id: str,
        estimated_tokens: int = 0
    ) -> tuple[bool, Optional[str]]:
        """
        检查所有限制

        Returns:
            (allowed, reason_if_not_allowed)
        """
        # 检查全局限流
        allowed, global_info = self.global_rate_limiter.check("global")
        if not allowed:
            return False, f"系统请求过于频繁，请 {global_info['reset_in_seconds']:.0f}秒 后再试"

        # 检查会话限流
        allowed, session_info = self.session_rate_limiter.check(session_id)
        if not allowed:
            return False, f"当前会话请求过于频繁，请 {session_info['reset_in_seconds']:.0f}秒 后再试"

        # 检查Token限流
        if estimated_tokens > 0:
            if not self.token_bucket.consume(estimated_tokens):
                wait_time = self.token_bucket.get_wait_time(estimated_tokens)
                return False, f"Token使用量超限，请等待 {wait_time:.1f}秒"

        return True, None

    def record_token_usage(self, tokens: int):
        """记录Token使用"""
        self._current_token_usage += tokens

    def get_all_stats(self) -> dict:
        """获取所有保护服务的统计"""
        return {
            "circuits": {
                "llm": self.llm_circuit_breaker.get_stats(),
                "database": self.db_circuit_breaker.get_stats(),
                "tools": {
                    name: cb.get_stats()
                    for name, cb in self.tool_circuit_breakers.items()
                }
            },
            "rate_limiters": {
                "global": {
                    **self.global_rate_limiter.get_stats(),
                    "remaining": self.global_rate_limiter.get_remaining()
                },
                "session": {
                    **self.session_rate_limiter.get_stats(),
                    "remaining": self.session_rate_limiter.get_remaining()
                },
                "token_bucket": {
                    "capacity": self.token_bucket.capacity,
                    "refill_rate": self.token_bucket.refill_rate,
                    "current_usage": self._current_token_usage
                }
            }
        }

    def reset_all(self):
        """重置所有熔断器和限流器"""
        self.llm_circuit_breaker.reset()
        self.db_circuit_breaker.reset()
        for cb in self.tool_circuit_breakers.values():
            cb.reset()


# 全局实例
_protection_service: Optional[AgentProtectionService] = None


def get_protection_service() -> AgentProtectionService:
    """获取保护服务实例"""
    global _protection_service
    if _protection_service is None:
        _protection_service = AgentProtectionService()
    return _protection_service


def reset_protection_service():
    """重置保护服务"""
    global _protection_service
    if _protection_service is not None:
        _protection_service.reset_all()
    _protection_service = None
