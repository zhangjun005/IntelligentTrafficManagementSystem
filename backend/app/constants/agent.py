"""
Agent 相关常量 (阶段 2.B - 2026-07-20)

> 按决策 2：所有可调阈值从 settings 读取
  本模块兜底重新导出；旧 import 路径
  `from app.services.agent.state import DEFAULT_MAX_STEPS` 仍可用（见 agent_state.py）
"""
from app.core.config import settings


# Agent 默认参数 (业务代码应通过 settings 读取以支持 env 覆盖)
DEFAULT_MAX_STEPS: int = settings.AGENT_MAX_STEPS
DEFAULT_TIMEOUT_SECONDS: int = settings.AGENT_TIMEOUT_SECONDS
DEFAULT_RETRY_COUNT: int = settings.AGENT_RETRY_COUNT
DEFAULT_TEMPERATURE: float = settings.AGENT_TEMPERATURE
DEFAULT_MAX_TOKENS: int = settings.AGENT_MAX_TOKENS
