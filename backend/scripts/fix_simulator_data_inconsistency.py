"""
修复 simulator_configs 与 intersection_data_sources 表的不一致数据

执行：
    cd /root/backend
    python3 -m scripts.fix_simulator_data_inconsistency

检测逻辑：
1. 查找 SimulatorConfig.is_active=True 但 IntersectionDataSource.data_source_type='real' 的路口
2. 查找 IntersectionDataSource.data_source_type='simulation' 但无 SimulatorConfig 的路口
3. 自动修复：
   - 情况1：保留真实路口设置，将 SimulatorConfig.is_active 设为 False（避免模拟数据覆盖真实数据）
   - 情况2：跳过（这些路口不会注入数据，但如果需要可单独创建 SimulatorConfig）
"""
import asyncio
import logging
from sqlalchemy.future import select

from app.db.session import async_session_factory
from app.models.simulator_config import SimulatorConfig
from app.models.intersection_data_source import IntersectionDataSource

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def check_inconsistency(db) -> dict:
    """检查不一致情况"""
    sim_cfgs = (await db.execute(
        select(SimulatorConfig).where(SimulatorConfig.is_active == True)
    )).scalars().all()
    active_sim_intersections = {c.intersection_id for c in sim_cfgs}

    sources = (await db.execute(select(IntersectionDataSource))).scalars().all()
    sim_intersections = {s.intersection_id for s in sources if s.data_source_type == "simulation" and s.is_active}
    real_intersections = {s.intersection_id for s in sources if s.data_source_type == "real" and s.is_active}

    conflicts = active_sim_intersections & real_intersections
    orphan_sim_configs = active_sim_intersections - sim_intersections - real_intersections

    return {
        "conflicts": conflicts,  # 配置为模拟但路口是真实
        "orphan_sim_configs": orphan_sim_configs,  # 配置为模拟但 IntersectionDataSource 未标记
        "active_sim_configs": active_sim_intersections,
        "simulation_intersections": sim_intersections,
        "real_intersections": real_intersections,
    }


async def fix_conflicts(db, conflicts: set):
    """修复冲突：真实路口不应被模拟器注入数据"""
    if not conflicts:
        logger.info("[Fix] 没有冲突路口")
        return

    for iid in conflicts:
        result = await db.execute(
            select(SimulatorConfig).where(SimulatorConfig.intersection_id == iid)
        )
        config = result.scalars().first()
        if config:
            config.is_active = False
            logger.warning(
                f"[Fix] ⚠️  路口 {iid} 是真实设备路口，已将 SimulatorConfig.is_active 设为 False "
                f"（避免模拟数据覆盖真实数据）"
            )

    await db.commit()


async def fix_orphan_configs(db, orphans: set):
    """修复孤立的 SimulatorConfig：补充 IntersectionDataSource 记录"""
    from app.schemas.intersection_data_source import IntersectionDataSourceCreate
    from app import crud

    if not orphans:
        logger.info("[Fix] 没有孤立的 SimulatorConfig")
        return

    for iid in orphans:
        source_in = IntersectionDataSourceCreate(
            intersection_id=iid,
            data_source_type="simulation",
            is_active=True,
        )
        await crud.intersection_data_source.create(db, obj_in=source_in)
        logger.info(f"[Fix] ✅ 为路口 {iid} 补充了 simulation 类型 IntersectionDataSource 记录")

    await db.commit()


async def main():
    async with async_session_factory() as db:
        logger.info("=" * 60)
        logger.info("检查 simulator_configs 与 intersection_data_sources 表的不一致")
        logger.info("=" * 60)

        info = await check_inconsistency(db)

        logger.info(f"\n[Summary]")
        logger.info(f"  SimulatorConfig.is_active=True: {len(info['active_sim_configs'])} 个")
        logger.info(f"  IntersectionDataSource 'simulation': {len(info['simulation_intersections'])} 个")
        logger.info(f"  IntersectionDataSource 'real': {len(info['real_intersections'])} 个")

        logger.info(f"\n[冲突]")
        logger.info(f"  ⚠️  被错误激活的真实路口: {len(info['conflicts'])} 个")
        for iid in info['conflicts']:
            logger.info(f"    - {iid}")

        logger.info(f"\n[孤立配置]")
        logger.info(f"  ⚠️  SimulatorConfig 激活但 IntersectionDataSource 未标记: {len(info['orphan_sim_configs'])} 个")
        for iid in info['orphan_sim_configs']:
            logger.info(f"    - {iid}")

        if info['conflicts'] or info['orphan_sim_configs']:
            logger.info("\n" + "=" * 60)
            logger.info("开始修复...")
            logger.info("=" * 60)
            await fix_conflicts(db, info['conflicts'])
            await fix_orphan_configs(db, info['orphan_sim_configs'])
            logger.info("\n✅ 修复完成")
        else:
            logger.info("\n✅ 没有需要修复的不一致数据")


if __name__ == "__main__":
    asyncio.run(main())