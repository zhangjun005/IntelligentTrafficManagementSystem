"""
模拟器CRUD操作
"""
from datetime import datetime
import logging
from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_, or_

from app.crud.base import CRUDBase
from app.models.simulator_config import SimulatorConfig, SimulatorStatus
from app.models.intersection_data_source import IntersectionDataSource
from app.schemas.simulator import (
    SimulatorConfigCreate, SimulatorConfigUpdate,
    SimulatorStatusUpdate
)


class CRUDTrafficSimulatorConfig(CRUDBase[SimulatorConfig, SimulatorConfigCreate, SimulatorConfigUpdate]):
    """
    模拟器配置CRUD类
    """

    async def get_by_intersection(self, db: AsyncSession, *, intersection_id: str) -> Optional[SimulatorConfig]:
        """
        根据路口ID获取模拟器配置
        """
        result = await db.execute(
            select(SimulatorConfig).where(SimulatorConfig.intersection_id == intersection_id)
        )
        return result.scalars().first()

    async def get_by_camera(self, db: AsyncSession, *, camera_id: str) -> Optional[SimulatorConfig]:
        """
        根据摄像头ID获取模拟器配置
        """
        result = await db.execute(
            select(SimulatorConfig).where(SimulatorConfig.camera_id == camera_id)
        )
        return result.scalars().first()

    async def get_active_configs(
        self,
        db: AsyncSession,
        data_source_type: str = "simulation"
    ) -> List[SimulatorConfig]:
        """
        获取所有激活的配置

        严格筛选逻辑：
        1. SimulatorConfig.is_active = True
        2. IntersectionDataSource.data_source_type 匹配（如 'simulation'）
        3. IntersectionDataSource.is_active = True

        Args:
            db: 数据库会话
            data_source_type: 数据来源类型过滤 ('simulation' | 'real' | None=不过滤)
                              默认只返回模拟路口的配置

        Note:
            如果 IntersectionDataSource 表为空或查询失败，**严格返回空列表**，
            避免向未明确标记的路口注入数据。
        """
        logger = logging.getLogger(__name__)

        # 1. 查询所有 is_active=True 的模拟器配置
        result = await db.execute(
            select(SimulatorConfig).where(SimulatorConfig.is_active == True)
        )
        configs = result.scalars().all()

        if not configs:
            return []

        # 2. 严格过滤：必须 IntersectionDataSource 中存在且类型匹配且启用
        try:
            source_result = await db.execute(
                select(IntersectionDataSource.intersection_id)
                .where(
                    IntersectionDataSource.data_source_type == data_source_type,
                    IntersectionDataSource.is_active == True
                )
            )
            valid_ids = set(row[0] for row in source_result.fetchall())

            # 严格模式：如果 valid_ids 为空，返回空列表
            if not valid_ids:
                logger.warning(
                    f"[Simulator] IntersectionDataSource 中没有 "
                    f"data_source_type='{data_source_type}' 的激活路口，"
                    f"模拟器将不会向任何路口注入数据"
                )
                return []

            filtered = [c for c in configs if c.intersection_id in valid_ids]

            if len(filtered) != len(configs):
                logger.info(
                    f"[Simulator] 筛选结果：{len(configs)} 个激活配置中，"
                    f"{len(configs) - len(filtered)} 个未在 IntersectionDataSource 中标记为 "
                    f"'{data_source_type}'，将不会注入数据"
                )

            return filtered
        except Exception as e:
            logger.error(f"[Simulator] 查询 IntersectionDataSource 失败: {e}")
            # 异常情况下返回空，宁可不注入也不能错注入
            return []

    async def update_active_status(
        self, db: AsyncSession, *, config_id: UUID, is_active: bool
    ) -> Optional[SimulatorConfig]:
        """
        更新配置激活状态
        """
        result = await db.execute(select(SimulatorConfig).where(SimulatorConfig.id == config_id))
        config = result.scalars().first()
        if config:
            config.is_active = is_active
            await db.commit()
            await db.refresh(config)
        return config

    async def get_by_active_status(
        self,
        db: AsyncSession,
        *,
        is_active: bool,
        skip: int = 0,
        limit: int = 100
    ) -> List[SimulatorConfig]:
        """
        按激活状态在数据库层面过滤查询（避免内存过滤）
        """
        result = await db.execute(
            select(SimulatorConfig)
            .where(SimulatorConfig.is_active == is_active)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def update_last_run(self, db: AsyncSession, *, config_id: UUID) -> Optional[SimulatorConfig]:
        """
        更新上次运行时间
        """
        result = await db.execute(select(SimulatorConfig).where(SimulatorConfig.id == config_id))
        config = result.scalars().first()
        if config:
            config.last_run = datetime.now()
            await db.commit()
            await db.refresh(config)
        return config


class CRUDSimulatorStatus(CRUDBase[SimulatorStatus, dict, SimulatorStatusUpdate]):
    """
    模拟器状态CRUD类
    """

    async def get_global_status(self, db: AsyncSession) -> Optional[SimulatorStatus]:
        """
        获取全局模拟器状态
        """
        result = await db.execute(
            select(SimulatorStatus).where(SimulatorStatus.id == "global_status")
        )
        status = result.scalars().first()

        # 如果不存在，则创建默认状态
        if not status:
            status = SimulatorStatus(
                id="global_status",
                is_running=False,
                interval_seconds=300
            )
            db.add(status)
            await db.commit()
            await db.refresh(status)

        return status

    async def set_running(self, db: AsyncSession, *, is_running: bool) -> Optional[SimulatorStatus]:
        """
        设置运行状态
        """
        status = await self.get_global_status(db)
        if status:
            status.is_running = is_running
            if not is_running:
                status.last_execution = None
            await db.commit()
            await db.refresh(status)
        return status

    async def update_execution(
        self, db: AsyncSession, *, data_points: int = 0
    ) -> Optional[SimulatorStatus]:
        """
        更新执行统计
        """
        status = await self.get_global_status(db)
        if status:
            status.last_execution = datetime.now()
            status.total_executions += 1
            status.total_data_points += data_points
            await db.commit()
            await db.refresh(status)
        return status

    async def reset_statistics(self, db: AsyncSession) -> Optional[SimulatorStatus]:
        """
        重置统计数据
        """
        status = await self.get_global_status(db)
        if status:
            status.total_executions = 0
            status.total_data_points = 0
            status.last_execution = None
            await db.commit()
            await db.refresh(status)
        return status


# 创建CRUD实例
traffic_simulator_config = CRUDTrafficSimulatorConfig(SimulatorConfig)
simulator_status = CRUDSimulatorStatus(SimulatorStatus)
