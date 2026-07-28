"""
信号控制CRUD操作
"""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func
from sqlalchemy.future import select

from app.crud.base import CRUDBase
from app.models.signal_control import SignalCommand, SignalControlConfig
from app.schemas.signal_control import SignalCommandCreate, SignalControlConfigCreate, SignalControlConfigUpdate


class CRUDSignalCommand(CRUDBase[SignalCommand, SignalCommandCreate, dict]):
    """
    信号指令CRUD类
    """

    async def get_pending(
        self,
        db: AsyncSession,
        intersection_id: str,
        skip: int = 0,
        limit: int = 50
    ) -> List[SignalCommand]:
        """
        获取待发送的指令
        """
        result = await db.execute(
            select(SignalCommand)
            .where(
                SignalCommand.intersection_id == intersection_id,
                SignalCommand.status == "pending"
            )
            .order_by(SignalCommand.priority.desc(), SignalCommand.created_at.asc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_history(
        self,
        db: AsyncSession,
        intersection_id: str,
        skip: int = 0,
        limit: int = 50
    ) -> List[SignalCommand]:
        """获取路口最近的信号指令。"""
        result = await db.execute(
            select(SignalCommand)
            .where(SignalCommand.intersection_id == intersection_id)
            .order_by(
                func.coalesce(
                    SignalCommand.sent_at,
                    SignalCommand.created_at,
                ).desc()
            )
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_active_signals(
        self,
        db: AsyncSession,
        intersection_id: str
    ) -> List[SignalCommand]:
        """
        获取当前有效的信号指令
        """
        now = datetime.now()
        result = await db.execute(
            select(SignalCommand)
            .where(
                SignalCommand.intersection_id == intersection_id,
                SignalCommand.valid_from <= now,
                (SignalCommand.valid_until == None) | (SignalCommand.valid_until > now)
            )
            .order_by(SignalCommand.priority.desc())
        )
        return result.scalars().all()

    async def update_status(
        self,
        db: AsyncSession,
        command_id: UUID,
        status: str,
        sent_at: Optional[datetime] = None
    ) -> Optional[SignalCommand]:
        """
        更新指令状态
        """
        result = await db.execute(
            select(SignalCommand).where(SignalCommand.id == command_id)
        )
        command = result.scalars().first()
        
        if command:
            command.status = status
            if sent_at:
                command.sent_at = sent_at
            if status == "executed":
                command.executed_at = datetime.now()
            await db.commit()
            await db.refresh(command)
        
        return command

    async def cancel_expired(self, db: AsyncSession) -> int:
        """
        取消过期的指令
        """
        now = datetime.now()
        result = await db.execute(
            select(SignalCommand)
            .where(
                SignalCommand.status == "pending",
                SignalCommand.valid_until != None,
                SignalCommand.valid_until < now
            )
        )
        commands = result.scalars().all()
        
        for cmd in commands:
            cmd.status = "cancelled"
        
        await db.commit()
        return len(commands)


class CRUDSignalControlConfig(CRUDBase[SignalControlConfig, SignalControlConfigCreate, SignalControlConfigUpdate]):
    """
    信号控制配置CRUD类
    """

    async def get_by_intersection(
        self,
        db: AsyncSession,
        intersection_id: str
    ) -> Optional[SignalControlConfig]:
        """
        根据路口ID获取配置
        """
        result = await db.execute(
            select(SignalControlConfig)
            .where(SignalControlConfig.intersection_id == intersection_id)
        )
        return result.scalars().first()

    async def create_or_update(
        self,
        db: AsyncSession,
        intersection_id: str,
        config_data: dict
    ) -> SignalControlConfig:
        """
        创建或更新配置
        """
        config = await self.get_by_intersection(db, intersection_id)
        
        if config:
            # 更新
            for key, value in config_data.items():
                if hasattr(config, key):
                    setattr(config, key, value)
        else:
            # 创建
            config = SignalControlConfig(
                intersection_id=intersection_id,
                **config_data
            )
            db.add(config)
        
        await db.commit()
        await db.refresh(config)
        return config


signal_command = CRUDSignalCommand(SignalCommand)
signal_control_config = CRUDSignalControlConfig(SignalControlConfig)
