"""
Agent 历史实现存档 (2026-07-20 阶段 3 子任务 A)

保留 v2/v3/v4 历史实现以备回退，禁止在新代码中引用。
v4 的最终版已合并到 agent_executor.py（__init__.py 默认导出）。
"""
import warnings as _w

_w.warn(
    "app.services.agent._legacy 包为历史存档，请改用 agent_executor.py (当前 = v4)",
    DeprecationWarning,
    stacklevel=2,
)

from app.services.agent._legacy.agent_executor_v2 import AgentExecutorV2
from app.services.agent._legacy.agent_executor_v3 import AgentExecutorV3
from app.services.agent._legacy.agent_executor_v4 import AgentExecutorV4

__all__ = ["AgentExecutorV2", "AgentExecutorV3", "AgentExecutorV4"]
