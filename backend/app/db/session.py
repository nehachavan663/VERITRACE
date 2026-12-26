"""Async SQLAlchemy engine, session factory, and database readiness check."""

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    connect_args={"timeout": settings.db_connect_timeout},
)

SessionFactory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield a database session for the lifetime of a request."""
    async with SessionFactory() as session:
        yield session


async def check_database_connection() -> bool:
    """Return True when PostgreSQL accepts a trivial query."""
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("database.readiness_failed", error_type=type(exc).__name__)
        return False
    return True


async def dispose_engine() -> None:
    """Release pooled connections during application shutdown."""
    await engine.dispose()
