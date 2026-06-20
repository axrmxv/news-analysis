"""Запросы к БД для REST-слоя: список новостей, кластер, фон компании."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import NewsItem
from app.sentiment.aggregate import (
    CompanyBackground,
    aggregate_company_sentiment,
)


@dataclass
class ClusterSummary:
    cluster_id: int
    size: int
    sample_title: str


@dataclass
class BackgroundResult:
    background: CompanyBackground
    clusters: list[ClusterSummary]


async def list_news(
    session: AsyncSession,
    *,
    company: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    min_score: float | None = None,
    sentiment: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[NewsItem], int]:
    """Список новостей с фильтрами и пагинацией. Возвращает (items, total)."""
    conditions = []
    if company:
        # lower() с обеих сторон: на Postgres даёт регистронезависимость (в т.ч.
        # кириллицы); параметр приводится к нижнему регистру средствами БД.
        conditions.append(func.lower(NewsItem.company) == func.lower(company))
    if date_from:
        conditions.append(NewsItem.published_at >= date_from)
    if date_to:
        conditions.append(NewsItem.published_at <= date_to)
    if min_score is not None:
        conditions.append(NewsItem.sentiment_score >= min_score)
    if sentiment:
        conditions.append(NewsItem.sentiment_label == sentiment)

    base = select(NewsItem)
    for cond in conditions:
        base = base.where(cond)

    total = await session.scalar(
        select(func.count()).select_from(base.subquery())
    )

    rows = (
        await session.execute(
            base.order_by(NewsItem.published_at.desc().nullslast(), NewsItem.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars()
    return list(rows), int(total or 0)


async def get_cluster_items(session: AsyncSession, cluster_id: int) -> list[NewsItem]:
    """Новости одного кластера (по возрастанию даны публикации)."""
    rows = (
        await session.execute(
            select(NewsItem)
            .where(NewsItem.cluster_id == cluster_id)
            .order_by(NewsItem.published_at.asc().nullslast(), NewsItem.id.asc())
        )
    ).scalars()
    return list(rows)


async def get_company_background(
    session: AsyncSession,
    name: str,
    *,
    top_n: int = 5,
    half_life_days: float = 7.0,
    neutral_band: float = 0.15,
) -> BackgroundResult | None:
    """Агрегированный новостной фон компании. None, если новостей нет."""
    items = list(
        (
            await session.execute(
                select(NewsItem).where(func.lower(NewsItem.company) == func.lower(name))
            )
        ).scalars()
    )
    if not items:
        return None

    # Каноническое имя — как сохранено в БД (берём из первой новости).
    canonical = items[0].company or name
    aggregated = aggregate_company_sentiment(
        {canonical: items},
        top_n=top_n,
        half_life_days=half_life_days,
        neutral_band=neutral_band,
    )
    background = aggregated[canonical]

    clusters = _summarize_clusters(items)
    return BackgroundResult(background=background, clusters=clusters)


def _summarize_clusters(items: list[NewsItem]) -> list[ClusterSummary]:
    buckets: dict[int, list[NewsItem]] = {}
    for it in items:
        if it.cluster_id is None:
            continue
        buckets.setdefault(it.cluster_id, []).append(it)

    summaries = [
        ClusterSummary(
            cluster_id=cid,
            size=len(group),
            sample_title=group[0].title,
        )
        for cid, group in buckets.items()
    ]
    summaries.sort(key=lambda s: (-s.size, s.cluster_id))
    return summaries
