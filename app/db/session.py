"""Async-движок и фабрика сессий SQLAlchemy.

Используется psycopg3 (драйвер `postgresql+psycopg`), который умеет работать
асинхронно — отдельный async-драйвер не нужен.
"""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    pool_pre_ping=True,
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=False,
)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI-зависимость: выдаёт сессию на время запроса и закрывает её."""
    async with AsyncSessionLocal() as session:
        yield session
