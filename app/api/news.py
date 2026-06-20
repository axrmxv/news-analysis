"""GET /news — список новостей с фильтрами и пагинацией."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.schemas import NewsItemOut, NewsListResponse, SentimentLabel
from app.services.queries import list_news

router = APIRouter(tags=["news"])


@router.get("/news", response_model=NewsListResponse, summary="Список новостей")
async def get_news(
    company: str | None = Query(default=None, description="Фильтр по компании (без учёта регистра)"),
    date_from: datetime | None = Query(default=None, description="Опубликовано не раньше"),
    date_to: datetime | None = Query(default=None, description="Опубликовано не позже"),
    min_score: float | None = Query(default=None, ge=-1.0, le=1.0, description="Минимальный score"),
    sentiment: SentimentLabel | None = Query(default=None, description="Метка тональности"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> NewsListResponse:
    items, total = await list_news(
        session,
        company=company,
        date_from=date_from,
        date_to=date_to,
        min_score=min_score,
        sentiment=sentiment,
        limit=limit,
        offset=offset,
    )
    return NewsListResponse(
        items=[NewsItemOut.model_validate(it) for it in items],
        total=total,
        limit=limit,
        offset=offset,
    )
