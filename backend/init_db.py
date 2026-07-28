#!/usr/bin/env python3
"""
数据库初始化脚本
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import text

from app.core.config import settings
from app.core.security import get_password_hash
from app.db.session import engine
from app.db.base import Base
from app.models.user import User
from app.models.simulator_config import SimulatorConfig, SimulatorStatus  # 导入模拟器模型
from app.models.device import Device, DeviceIntersection, DeviceRTSPStream, DeviceCommunicationLog, DeviceCommand  # 导入设备模型


async def create_tables():
    """创建数据库表"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✅ 数据库表创建完成")


async def create_initial_user():
    """创建初始管理员用户"""
    from sqlalchemy.ext.asyncio import AsyncSession
    from app.db.session import async_session_factory

    async with async_session_factory() as session:
        # 检查是否已存在管理员用户
        result = await session.execute(text("SELECT COUNT(*) FROM users WHERE role = 'super_admin'"))
        count = result.scalar()

        if count == 0:
            # 创建初始超级管理员
            # 使用bcrypt直接生成哈希，避免passlib版本问题
            import bcrypt
            password_hash = bcrypt.hashpw("admin".encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

            admin_user = User(
                username="admin",
                password_hash=password_hash,
                role="super_admin",
                real_name="系统管理员",
                email="admin@traffic.com",
                is_active=True
            )
            session.add(admin_user)
            await session.commit()
            print("✅ 初始管理员用户创建完成")
            print("   用户名: admin")
            print("   密码: admin123")
            print("   角色: 超级管理员")
        else:
            print("ℹ️  管理员用户已存在，跳过创建")


async def main():
    """主函数"""
    print("🚀 开始初始化数据库...")
    try:
        await create_tables()
        await create_initial_user()
        print("🎉 数据库初始化完成！")
    except Exception as e:
        print(f"❌ 数据库初始化失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
