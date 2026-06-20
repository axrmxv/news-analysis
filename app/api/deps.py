"""FastAPI-зависимости.

Вынесены отдельно, чтобы в тестах их легко переопределять (app.dependency_overrides):
сессия БД, фабрика сессий (для фоновой обработки) и запускатель ingestion (чтобы
не ходить в сеть из тестов).
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import AsyncSessionLocal
from app.ingestion import run_ingestion


async def get_session() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Фабрика сессий для фоновых задач (BackgroundTasks)."""
    return AsyncSessionLocal


def get_ingestion_runner():
    """Вернуть callable запуска ingestion (переопределяется в тестах)."""
    return run_ingestion
