"""GET /companies/{name}/background — агрегированный новостной фон компании."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.schemas import (
    ClusterSummaryOut,
    CompanyBackgroundResponse,
    ErrorResponse,
    NewsItemOut,
)
from app.core.config import get_settings
from app.services.queries import get_company_background

router = APIRouter(tags=["companies"])


@router.get(
    "/companies/{name}/background",
    response_model=CompanyBackgroundResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Новостной фон компании",
)
async def company_background(
    name: str,
    session: AsyncSession = Depends(get_session),
) -> CompanyBackgroundResponse:
    settings = get_settings()
    result = await get_company_background(
        session,
        name,
        half_life_days=settings.sentiment_half_life_days,
        neutral_band=settings.sentiment_neutral_band,
    )
    if result is None:
        raise HTTPException(status_code=404, detail=f"Нет новостей по компании «{name}»")

    bg = result.background
    return CompanyBackgroundResponse(
        company=bg.company,
        count=bg.count,
        avg_score=bg.avg_score,
        negative_share=bg.negative_share,
        positive_share=bg.positive_share,
        clusters=[
            ClusterSummaryOut(cluster_id=c.cluster_id, size=c.size, sample_title=c.sample_title)
            for c in result.clusters
        ],
        top_negative=[NewsItemOut.model_validate(it) for it in bg.top_negative],
    )
