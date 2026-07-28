"""
Agent 推理链管理
会话管理、记忆存储、推理历史
"""
import json
import logging
import uuid
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from app.schemas.agent import ReasoningStep

logger = logging.getLogger(__name__)


class ReasoningChainManager:
    """
    推理链管理器
    负责管理会话、存储推理历史、支持上下文延续
    """

    def __init__(self, redis_client=None):
        self.redis = redis_client
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._reasoning_chains: Dict[str, List[ReasoningStep]] = {}
        self._session_ttl = 3600 * 24  # 24小时

    def create_session(
        self,
        intersection_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """创建新的会话"""
        session_id = f"sess_{uuid.uuid4().hex[:12]}"

        session_data = {
            "session_id": session_id,
            "created_at": datetime.now().isoformat(),
            "intersection_id": intersection_id,
            "context": context or {},
            "message_count": 0,
            "last_activity": datetime.now().isoformat()
        }

        self._sessions[session_id] = session_data
        self._reasoning_chains[session_id] = []

        welcome_message = self._generate_welcome_message(intersection_id)

        return {
            "session_id": session_id,
            "created_at": datetime.now(),
            "tools_count": 9,  # 当前可用工具数量
            "welcome_message": welcome_message
        }

    def _generate_welcome_message(self, intersection_id: Optional[str] = None) -> str:
        """生成欢迎消息"""
        base = "您好！我是智能交通管理 Agent，支持多步推理分析。"

        if intersection_id:
            return f"{base}\n\n当前分析对象：路口 {intersection_id}"

        return f"""{base}

我可以帮您：
• 查询实时交通状态
• 分析拥堵情况
• 预测交通流量
• 评估事故影响
• 优化信号配时
• 生成分析报告

请告诉我您的需求，我会逐步分析并给出最佳建议。"""

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话信息"""
        return self._sessions.get(session_id)

    def end_session(
        self,
        session_id: str,
        save_memory: bool = True
    ) -> Dict[str, Any]:
        """结束会话"""
        session = self._sessions.get(session_id)

        if not session:
            return {"session_id": session_id, "saved": False, "memory_summary": None}

        # 生成记忆摘要
        memory_summary = None
        if save_memory and self._reasoning_chains.get(session_id):
            memory_summary = self._generate_memory_summary(session_id)

        # 清理会话
        if session_id in self._reasoning_chains:
            del self._reasoning_chains[session_id]
        if session_id in self._sessions:
            del self._sessions[session_id]

        return {
            "session_id": session_id,
            "saved": save_memory,
            "memory_summary": memory_summary
        }

    def _generate_memory_summary(self, session_id: str) -> str:
        """生成会话记忆摘要"""
        steps = self._reasoning_chains.get(session_id, [])

        if not steps:
            return "本次会话无有效交互"

        tools_used = [s.action for s in steps if s.action]
        summary = f"本次会话共执行 {len(steps)} 步推理，调用了 {len(set(tools_used))} 个工具"

        return summary

    def add_reasoning_step(self, session_id: str, step: ReasoningStep):
        """添加推理步骤"""
        if session_id not in self._reasoning_chains:
            self._reasoning_chains[session_id] = []

        self._reasoning_chains[session_id].append(step)

        # 更新会话活跃时间
        if session_id in self._sessions:
            self._sessions[session_id]["last_activity"] = datetime.now().isoformat()
            self._sessions[session_id]["message_count"] += 1

    def get_reasoning_chain(self, session_id: str) -> List[ReasoningStep]:
        """获取推理链"""
        return self._reasoning_chains.get(session_id, [])

    def update_step_observation(
        self,
        session_id: str,
        step_num: int,
        observation: str
    ):
        """更新推理步骤的观察结果"""
        chain = self._reasoning_chains.get(session_id, [])

        for step in chain:
            if step.step == step_num:
                step.observation = observation
                step.status = "completed"
                break

    def clear_reasoning_chain(self, session_id: str):
        """清空推理链（开始新任务）"""
        self._reasoning_chains[session_id] = []

    def get_all_sessions(self) -> List[Dict[str, Any]]:
        """获取所有活跃会话"""
        return list(self._sessions.values())

    def cleanup_expired_sessions(self):
        """清理过期会话"""
        now = datetime.now()
        expired = []

        for session_id, session in self._sessions.items():
            last_activity = datetime.fromisoformat(session["last_activity"])
            if (now - last_activity).total_seconds() > self._session_ttl:
                expired.append(session_id)

        for session_id in expired:
            self.end_session(session_id, save_memory=False)

        return len(expired)


# 全局推理链管理器实例
_reasoning_chain_manager: Optional[ReasoningChainManager] = None


def get_reasoning_chain_manager() -> ReasoningChainManager:
    """获取全局推理链管理器"""
    global _reasoning_chain_manager
    if _reasoning_chain_manager is None:
        _reasoning_chain_manager = ReasoningChainManager()
    return _reasoning_chain_manager
