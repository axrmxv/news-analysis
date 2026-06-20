"""Сквозной пайплайн обработки новостей.

process_pending: берёт новости, требующие обогащения, и доводит их до полного вида —
NER/отрасль/кластер (clustering) + тональность (sentiment) -> сохранение в БД.

О кластеризации: cluster_id — это глобальная группировка, которая меняется по мере
поступления новостей. Поэтому на PoC-масштабе кластеризацию пересчитываем по всему
корпусу за один проход (детерминированно и согласованно), а тональность — только для
новостей без оценки (она по-элементна и идемпотентна). В production это стало бы
инкрементальной кластеризацией (присвоение к ближайшему существующему кластеру).
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clustering.service import build_clustering_service
from app.db.models import NewsItem
from app.sentiment.service import build_sentiment_service

logger = logging.getLogger(__name__)


async def process_pending(
    session: AsyncSession,
    *,
    clustering=None,
    sentiment=None,
) -> int:
    """Обогатить новости, у которых не заполнены тональность или кластер.

    Возвращает число новостей, считавшихся «ожидающими обработки».
    """
    clustering = clustering or build_clustering_service()
    sentiment = sentiment or build_sentiment_service()

    items = list((await session.execute(select(NewsItem).order_by(NewsItem.id))).scalars())
    if not items:
        return 0

    pending = [it for it in items if it.sentiment_score is None or it.cluster_id is None]
    if not pending:
        return 0

    # Тональность — только для новостей без оценки.
    to_score = [it for it in items if it.sentiment_score is None]
    if to_score:
        sentiment.score_news(to_score)

    # Кластеризация — по всему корпусу ради согласованных cluster_id.
    clustering.cluster_news(items)

    await session.commit()
    logger.info(
        "process_pending: всего=%d, обработано=%d", len(items), len(pending)
    )
    return len(pending)


async def run_processing_job(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Фоновая задача: открыть сессию и прогнать process_pending.

    Исключения логируются и не валят процесс (запускается из BackgroundTasks).
    """
    try:
        async with session_factory() as session:
            await process_pending(session)
    except Exception:  # noqa: BLE001 - фоновая задача не должна падать молча наружу
        logger.exception("ошибка фоновой обработки новостей")
