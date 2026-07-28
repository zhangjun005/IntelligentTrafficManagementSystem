"""
数据库会话管理
"""
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

# 创建异步数据库引擎
engine = create_async_engine(
    settings.DATABASE_URI,
    echo=False,  # 生产环境设为False
    future=True,
    pool_pre_ping=True,
    pool_recycle=300,
)

# 创建异步会话工厂
async_session_factory = sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncSession:
    """
    获取数据库会话的依赖注入函数

    注意：async with 上下文管理器会在退出时自动释放连接，
    不要手动调用 close()，否则会导致 IllegalStateChangeError。
    """
    async with async_session_factory() as session:
        yield session


# 向后兼容别名
AsyncSessionLocal = async_session_factory
