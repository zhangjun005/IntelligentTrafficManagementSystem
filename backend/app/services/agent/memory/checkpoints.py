"""
Agent Checkpoint 系统
状态持久化，支持断点恢复和时间旅行调试
"""

import json
import logging
from typing import Optional, Any, List, Dict
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from enum import Enum
import hashlib
import asyncio

logger = logging.getLogger(__name__)


class CheckpointStatus(str, Enum):
    """检查点状态"""
    ACTIVE = "active"
    EXPIRED = "expired"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class CheckpointData:
    """检查点数据"""
    session_id: str
    checkpoint_id: str
    step: int
    status: CheckpointStatus
    state_snapshot: Dict[str, Any]
    created_at: str
    expires_at: str
    completed_at: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'CheckpointData':
        return cls(**data)

    def is_expired(self) -> bool:
        """检查是否过期"""
        return datetime.now() > datetime.fromisoformat(self.expires_at)


class CheckpointManager:
    """
    检查点管理器

    功能：
    1. 保存Agent执行状态
    2. 支持断点恢复
    3. 状态历史追踪
    4. 自动过期清理
    """

    def __init__(
        self,
        memory_backend,  # FallbackMemoryWrapper
        default_ttl: int = 3600,  # 1小时默认过期
        max_checkpoints_per_session: int = 10
    ):
        self._memory = memory_backend
        self._default_ttl = default_ttl
        self._max_checkpoints = max_checkpoints_per_session

    def _get_key(self, session_id: str, checkpoint_id: str = None) -> str:
        """获取存储键"""
        if checkpoint_id:
            return f"checkpoint:{session_id}:{checkpoint_id}"
        return f"checkpoint:{session_id}"

    def _get_index_key(self, session_id: str) -> str:
        """获取索引键"""
        return f"checkpoint_index:{session_id}"

    def _generate_checkpoint_id(self, session_id: str, step: int) -> str:
        """生成检查点ID"""
        timestamp = datetime.now().isoformat()
        content = f"{session_id}:{step}:{timestamp}"
        return hashlib.md5(content.encode()).hexdigest()[:16]

    async def save_checkpoint(
        self,
        session_id: str,
        step: int,
        state: Dict[str, Any],
        status: CheckpointStatus = CheckpointStatus.ACTIVE,
        ttl: int = None,
        metadata: Dict[str, Any] = None
    ) -> str:
        """
        保存检查点

        Args:
            session_id: 会话ID
            step: 当前步骤
            state: 状态快照
            status: 检查点状态
            ttl: 过期时间（秒）
            metadata: 元数据

        Returns:
            checkpoint_id
        """
        checkpoint_id = self._generate_checkpoint_id(session_id, step)
        expires_at = datetime.now() + timedelta(seconds=ttl or self._default_ttl)

        checkpoint = CheckpointData(
            session_id=session_id,
            checkpoint_id=checkpoint_id,
            step=step,
            status=status,
            state_snapshot=state,
            created_at=datetime.now().isoformat(),
            expires_at=expires_at.isoformat(),
            metadata=metadata or {}
        )

        # 保存检查点
        key = self._get_key(session_id, checkpoint_id)
        await self._memory.set(
            key,
            json.dumps(checkpoint.to_dict(), ensure_ascii=False),
            ttl=ttl or self._default_ttl
        )

        # 更新索引
        index_key = self._get_index_key(session_id)
        await self._memory.lpush(index_key, checkpoint_id)
        await self._memory.ltrim(index_key, 0, self._max_checkpoints - 1)
        await self._memory.expire(index_key, self._default_ttl * 2)

        logger.info(f"Saved checkpoint {checkpoint_id} for session {session_id} at step {step}")
        return checkpoint_id

    async def load_checkpoint(
        self,
        session_id: str,
        checkpoint_id: str
    ) -> Optional[CheckpointData]:
        """
        加载检查点

        Args:
            session_id: 会话ID
            checkpoint_id: 检查点ID

        Returns:
            检查点数据，如果不存在或过期返回None
        """
        key = self._get_key(session_id, checkpoint_id)
        data = await self._memory.get(key)

        if not data:
            logger.warning(f"Checkpoint {checkpoint_id} not found for session {session_id}")
            return None

        try:
            checkpoint = CheckpointData.from_dict(json.loads(data))

            # 检查过期
            if checkpoint.is_expired():
                logger.warning(f"Checkpoint {checkpoint_id} is expired")
                await self.delete_checkpoint(session_id, checkpoint_id)
                return None

            return checkpoint
        except Exception as e:
            logger.error(f"Failed to load checkpoint: {e}")
            return None

    async def get_latest_checkpoint(
        self,
        session_id: str
    ) -> Optional[CheckpointData]:
        """
        获取会话的最新检查点

        Args:
            session_id: 会话ID

        Returns:
            最新检查点数据
        """
        index_key = self._get_index_key(session_id)
        checkpoint_ids = await self._memory.lrange(index_key, 0, 0)

        if not checkpoint_ids:
            return None

        return await self.load_checkpoint(session_id, checkpoint_ids[0])

    async def get_checkpoint_history(
        self,
        session_id: str
    ) -> List[CheckpointData]:
        """
        获取会话的检查点历史

        Args:
            session_id: 会话ID

        Returns:
            检查点列表
        """
        index_key = self._get_index_key(session_id)
        checkpoint_ids = await self._memory.lrange(index_key, 0, self._max_checkpoints - 1)

        checkpoints = []
        for cp_id in checkpoint_ids:
            checkpoint = await self.load_checkpoint(session_id, cp_id)
            if checkpoint:
                checkpoints.append(checkpoint)

        return checkpoints

    async def delete_checkpoint(
        self,
        session_id: str,
        checkpoint_id: str
    ) -> bool:
        """
        删除检查点

        Args:
            session_id: 会话ID
            checkpoint_id: 检查点ID

        Returns:
            是否成功删除
        """
        key = self._get_key(session_id, checkpoint_id)
        return await self._memory.delete(key)

    async def delete_session_checkpoints(
        self,
        session_id: str
    ) -> int:
        """
        删除会话的所有检查点

        Args:
            session_id: 会话ID

        Returns:
            删除的检查点数量
        """
        index_key = self._get_index_key(session_id)
        checkpoint_ids = await self._memory.lrange(index_key, 0, -1)

        deleted = 0
        for cp_id in checkpoint_ids:
            if await self.delete_checkpoint(session_id, cp_id):
                deleted += 1

        # 删除索引
        await self._memory.delete(index_key)

        logger.info(f"Deleted {deleted} checkpoints for session {session_id}")
        return deleted

    async def mark_completed(
        self,
        session_id: str,
        checkpoint_id: str
    ) -> bool:
        """
        标记检查点为完成

        Args:
            session_id: 会话ID
            checkpoint_id: 检查点ID

        Returns:
            是否成功
        """
        checkpoint = await self.load_checkpoint(session_id, checkpoint_id)
        if not checkpoint:
            return False

        checkpoint.status = CheckpointStatus.COMPLETED
        checkpoint.completed_at = datetime.now().isoformat()

        key = self._get_key(session_id, checkpoint_id)
        await self._memory.set(
            key,
            json.dumps(checkpoint.to_dict(), ensure_ascii=False),
            ttl=86400  # 完成后的检查点保留24小时
        )

        return True

    async def cleanup_expired(self) -> int:
        """
        清理过期的检查点

        Returns:
            清理的检查点数量
        """
        cleaned = 0

        # 遍历所有checkpoint相关的索引
        # 注意：这需要Redis支持SCAN，这里简化处理
        # 实际生产环境应使用Redis SCAN命令
        logger.info("Starting expired checkpoint cleanup")

        return cleaned


class StateSerializer:
    """
    状态序列化器

    将Agent状态序列化为可存储的格式
    """

    @staticmethod
    def serialize(state: Dict[str, Any]) -> str:
        """序列化状态"""
        # 创建可序列化的副本
        serializable = StateSerializer._make_serializable(state)
        return json.dumps(serializable, ensure_ascii=False)

    @staticmethod
    def deserialize(data: str) -> Dict[str, Any]:
        """反序列化状态"""
        return json.loads(data)

    @staticmethod
    def _make_serializable(obj: Any) -> Any:
        """递归转换为可序列化类型"""
        if obj is None:
            return None
        elif isinstance(obj, (str, int, float, bool)):
            return obj
        elif isinstance(obj, list):
            return [StateSerializer._make_serializable(item) for item in obj]
        elif isinstance(obj, dict):
            return {k: StateSerializer._make_serializable(v) for k, v in obj.items()}
        elif hasattr(obj, 'to_dict'):
            return StateSerializer._make_serializable(obj.to_dict())
        elif hasattr(obj, '__dict__'):
            return StateSerializer._make_serializable(obj.__dict__)
        elif isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, (set, tuple)):
            return list(obj)
        else:
            return str(obj)


# 创建全局检查点管理器
_checkpoint_manager: Optional[CheckpointManager] = None


async def get_checkpoint_manager() -> CheckpointManager:
    """获取全局检查点管理器"""
    global _checkpoint_manager
    if _checkpoint_manager is None:
        from app.services.agent.memory.fallback_memory import get_memory_wrapper
        memory = await get_memory_wrapper()
        _checkpoint_manager = CheckpointManager(memory)
    return _checkpoint_manager
