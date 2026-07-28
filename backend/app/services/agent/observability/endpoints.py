"""
Agent 健康检查和监控端点
提供Agent系统的健康状态和指标数据

端点：
- GET /api/v1/agent/health - 健康检查
- GET /api/v1/agent/metrics - Prometheus格式指标
- GET /api/v1/agent/status - Agent状态详情
- GET /api/v1/agent/debug/sessions - 活跃会话列表
"""

import time
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/agent", tags=["agent-monitoring"])


# ============ 健康检查模型 ============

class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class ComponentHealth(BaseModel):
    """组件健康状态"""
    name: str
    status: HealthStatus
    message: str = ""
    latency_ms: Optional[int] = None
    details: Dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: HealthStatus
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
    version: str = "1.0.0"
    uptime_seconds: float
    components: List[ComponentHealth] = Field(default_factory=list)
    memory_usage_mb: Optional[float] = None
    details: Dict[str, Any] = Field(default_factory=dict)


class MetricsResponse(BaseModel):
    """指标响应"""
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
    metrics: Dict[str, Any] = Field(default_factory=dict)


class StatusResponse(BaseModel):
    """状态响应"""
    status: str
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
    protection: Dict[str, Any] = Field(default_factory=dict)
    memory: Dict[str, Any] = Field(default_factory=dict)
    sessions: Dict[str, Any] = Field(default_factory=dict)
    recent_requests: List[Dict[str, Any]] = Field(default_factory=list)


class SessionInfo(BaseModel):
    """会话信息"""
    session_id: str
    started_at: str
    status: str
    steps: int
    tools_used: List[str] = Field(default_factory=list)


# ============ 健康检查服务 ============

class AgentHealthChecker:
    """
    Agent健康检查器

    检查各组件的健康状态
    """

    def __init__(self):
        self._start_time = time.time()
        self._request_count = 0
        self._error_count = 0

    def get_uptime(self) -> float:
        """获取运行时间"""
        return time.time() - self._start_time

    async def check_llm_service(self) -> ComponentHealth:
        """检查LLM服务"""
        import time
        start = time.time()

        try:
            # 检查配置
            from app.core.config import settings
            if not settings.LLM_ENABLED:
                return ComponentHealth(
                    name="llm",
                    status=HealthStatus.DEGRADED,
                    message="LLM disabled in config",
                    latency_ms=int((time.time() - start) * 1000)
                )

            if not settings.LLM_API_KEY:
                return ComponentHealth(
                    name="llm",
                    status=HealthStatus.DEGRADED,
                    message="No API key configured",
                    latency_ms=int((time.time() - start) * 1000)
                )

            # 尝试连接
            from openai import OpenAI
            client = OpenAI(
                api_key=settings.LLM_API_KEY,
                base_url=settings.LLM_BASE_URL
            )

            # 简单ping
            response = client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=5
            )

            return ComponentHealth(
                name="llm",
                status=HealthStatus.HEALTHY,
                message="LLM service responding",
                latency_ms=int((time.time() - start) * 1000),
                details={
                    "model": settings.LLM_MODEL,
                    "response_id": response.id
                }
            )

        except Exception as e:
            logger.error(f"LLM health check failed: {e}")
            return ComponentHealth(
                name="llm",
                status=HealthStatus.UNHEALTHY,
                message=str(e)[:100],
                latency_ms=int((time.time() - start) * 1000)
            )

    async def check_redis(self) -> ComponentHealth:
        """检查Redis连接"""
        import time
        start = time.time()

        try:
            import redis.asyncio as aioredis
            from app.core.config import settings

            client = await aioredis.from_url(
                settings.REDIS_URI,
                encoding="utf-8",
                decode_responses=True
            )

            await client.ping()
            await client.aclose()

            return ComponentHealth(
                name="redis",
                status=HealthStatus.HEALTHY,
                message="Redis responding",
                latency_ms=int((time.time() - start) * 1000)
            )

        except Exception as e:
            logger.warning(f"Redis health check failed: {e}")
            # Redis失败不一定是unhealthy，因为有降级方案
            return ComponentHealth(
                name="redis",
                status=HealthStatus.DEGRADED,
                message=f"Using fallback memory: {str(e)[:50]}",
                latency_ms=int((time.time() - start) * 1000)
            )

    async def check_database(self) -> ComponentHealth:
        """检查数据库"""
        import time
        start = time.time()

        try:
            from sqlalchemy import text
            from app.db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))
                await session.commit()

            return ComponentHealth(
                name="database",
                status=HealthStatus.HEALTHY,
                message="Database responding",
                latency_ms=int((time.time() - start) * 1000)
            )

        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return ComponentHealth(
                name="database",
                status=HealthStatus.UNHEALTHY,
                message=str(e)[:100],
                latency_ms=int((time.time() - start) * 1000)
            )

    async def check_memory_system(self) -> ComponentHealth:
        """检查记忆系统"""
        import time
        start = time.time()

        try:
            from app.services.agent.memory import get_memory_wrapper

            memory = await get_memory_wrapper()
            await memory.set("_health_check", "ok", ttl=10)
            value = await memory.get("_health_check")

            if value == "ok":
                status = HealthStatus.HEALTHY
                message = f"Memory system healthy (backend: {memory.get_current_backend_name()})"
            else:
                status = HealthStatus.DEGRADED
                message = "Memory backend degraded"

            return ComponentHealth(
                name="memory",
                status=status,
                message=message,
                latency_ms=int((time.time() - start) * 1000),
                details=memory.get_degraded_status()
            )

        except Exception as e:
            logger.error(f"Memory health check failed: {e}")
            return ComponentHealth(
                name="memory",
                status=HealthStatus.UNHEALTHY,
                message=str(e)[:100],
                latency_ms=int((time.time() - start) * 1000)
            )

    async def check_protection(self) -> ComponentHealth:
        """检查保护服务"""
        import time
        start = time.time()

        try:
            from app.services.agent.protection import get_protection_service

            service = get_protection_service()
            stats = service.get_all_stats()

            return ComponentHealth(
                name="protection",
                status=HealthStatus.HEALTHY,
                message="Protection service healthy",
                latency_ms=int((time.time() - start) * 1000),
                details={
                    "llm_circuit_state": stats["circuits"]["llm"]["state"],
                    "sessions_limited": stats["rate_limiters"]["session"]["remaining"]
                }
            )

        except Exception as e:
            logger.error(f"Protection health check failed: {e}")
            return ComponentHealth(
                name="protection",
                status=HealthStatus.UNHEALTHY,
                message=str(e)[:100],
                latency_ms=int((time.time() - start) * 1000)
            )

    async def perform_health_check(self) -> HealthResponse:
        """执行完整健康检查"""
        components = []

        # 检查各组件
        components.append(await self.check_memory_system())
        components.append(await self.check_protection())
        components.append(await self.check_llm_service())

        # 判断整体状态
        unhealthy = [c for c in components if c.status == HealthStatus.UNHEALTHY]
        degraded = [c for c in components if c.status == HealthStatus.DEGRADED]

        if unhealthy:
            overall_status = HealthStatus.UNHEALTHY
        elif degraded:
            overall_status = HealthStatus.DEGRADED
        else:
            overall_status = HealthStatus.HEALTHY

        # 获取内存使用
        memory_usage = None
        try:
            import psutil
            process = psutil.Process()
            memory_usage = process.memory_info().rss / 1024 / 1024
        except ImportError:
            pass

        return HealthResponse(
            status=overall_status,
            uptime_seconds=self.get_uptime(),
            components=components,
            memory_usage_mb=memory_usage,
            details={
                "unhealthy_components": [c.name for c in unhealthy],
                "degraded_components": [c.name for c in degraded]
            }
        )


# 全局健康检查器
_health_checker: Optional[AgentHealthChecker] = None


def get_health_checker() -> AgentHealthChecker:
    global _health_checker
    if _health_checker is None:
        _health_checker = AgentHealthChecker()
    return _health_checker


# ============ 指标收集器 ============

class AgentMetricsCollector:
    """
    Agent指标收集器

    收集和暴露Prometheus格式的指标
    """

    def __init__(self):
        self._tracer = None
        self._metrics = None

    @property
    def tracer(self):
        if self._tracer is None:
            from app.services.agent.observability import get_tracer
            self._tracer = get_tracer()
        return self._tracer

    @property
    def metrics(self):
        if self._metrics is None:
            from app.services.agent.observability import get_metrics
            self._metrics = get_metrics()
        return self._metrics

    def get_prometheus_metrics(self) -> str:
        """获取Prometheus格式的指标"""
        lines = []

        # 基础指标
        lines.append("# Agent Metrics")
        lines.append(f"# Generated at: {datetime.now().isoformat()}")
        lines.append("")

        # 从metrics收集
        stats = self.metrics.get_stats_summary()

        # 请求指标
        req_total = stats.get("requests", {}).get("total", 0)
        req_success_rate = stats.get("requests", {}).get("success_rate", 1.0)
        lines.append(f"# Requests")
        lines.append(f"agent_requests_total {req_total}")
        lines.append(f"agent_requests_success_rate {req_success_rate}")
        lines.append("")

        # LLM指标
        llm_stats = stats.get("llm", {})
        lines.append("# LLM")
        lines.append(f"agent_llm_calls_total {llm_stats.get('total_calls', 0)}")
        lines.append(f"agent_llm_avg_duration_seconds {llm_stats.get('avg_duration', 0)}")
        lines.append(f"agent_llm_tokens_total {llm_stats.get('tokens', {}).get('prompt', 0) + llm_stats.get('tokens', {}).get('completion', 0)}")
        lines.append("")

        # 工具指标
        lines.append("# Tools")
        lines.append(f"agent_tool_calls_total {stats.get('tools', {}).get('total_calls', 0)}")
        lines.append("")

        # 错误指标
        error_stats = stats.get("errors", {})
        lines.append("# Errors")
        lines.append(f"agent_errors_total {error_stats.get('total', 0)}")
        lines.append("")

        # 熔断器指标
        circuit_stats = stats.get("circuit_breakers", {})
        lines.append("# Circuit Breakers")
        lines.append(f"agent_circuit_breaker_trips_total {circuit_stats.get('trips', 0)}")
        lines.append("")

        # 限流指标
        rate_stats = stats.get("rate_limiting", {})
        lines.append("# Rate Limiting")
        lines.append(f"agent_rate_limited_total {rate_stats.get('limited', 0)}")
        lines.append("")

        # 会话指标
        session_stats = stats.get("sessions", {})
        lines.append("# Sessions")
        lines.append(f"agent_active_sessions {session_stats.get('active', 0)}")
        lines.append(f"agent_sessions_total {session_stats.get('total', 0)}")
        lines.append("")

        return "\n".join(lines)

    def get_detailed_metrics(self) -> Dict[str, Any]:
        """获取详细指标"""
        return self.metrics.get_stats_summary()


# 全局指标收集器
_metrics_collector: Optional[AgentMetricsCollector] = None


def get_metrics_collector() -> AgentMetricsCollector:
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = AgentMetricsCollector()
    return _metrics_collector


# ============ API端点 ============

@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Agent健康检查端点

    返回Agent系统各组件的健康状态
    """
    checker = get_health_checker()
    return await checker.perform_health_check()


@router.get("/metrics")
async def get_metrics():
    """
    Prometheus指标端点

    返回Prometheus格式的指标数据
    """
    collector = get_metrics_collector()
    return Response(
        content=collector.get_prometheus_metrics(),
        media_type="text/plain"
    )


@router.get("/metrics/json")
async def get_metrics_json():
    """JSON格式的指标"""
    collector = get_metrics_collector()
    return collector.get_detailed_metrics()


@router.get("/status", response_model=StatusResponse)
async def get_status():
    """Agent系统状态详情"""
    from app.services.agent.protection import get_protection_service
    from app.services.agent.memory import get_memory_wrapper

    protection = get_protection_service()
    memory = await get_memory_wrapper()

    return StatusResponse(
        status="running",
        protection=protection.get_all_stats(),
        memory={
            "degraded": memory.is_degraded(),
            "backend": memory.get_current_backend_name(),
            "details": memory.get_degraded_status()
        },
        sessions={},
        recent_requests=[]
    )


@router.get("/debug/sessions")
async def list_sessions(limit: int = 10) -> List[SessionInfo]:
    """列出活跃会话"""
    # TODO: 实现会话列表
    return []


@router.post("/debug/reset-circuit/{circuit_name}")
async def reset_circuit_breaker(circuit_name: str):
    """重置熔断器"""
    from app.services.agent.protection import get_protection_service

    service = get_protection_service()

    if circuit_name == "llm":
        service.llm_circuit_breaker.reset()
    elif circuit_name == "database":
        service.db_circuit_breaker.reset()
    elif circuit_name.startswith("tool_"):
        tool_name = circuit_name[5:]
        if tool_name in service.tool_circuit_breakers:
            service.tool_circuit_breakers[tool_name].reset()

    return {"status": "ok", "circuit": circuit_name, "reset": True}


# 添加Response导入
from starlette.responses import Response
