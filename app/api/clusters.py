"""GET /clusters/{id} — новости одного кластера."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.schemas import ClusterResponse, ErrorResponse, NewsItemOut
from app.services.queries import get_cluster_items

router = APIRouter(tags=["clusters"])


@router.get(
    "/clusters/{cluster_id}",
    response_model=ClusterResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Новости кластера",
)
async def get_cluster(
    cluster_id: int,
    session: AsyncSession = Depends(get_session),
) -> ClusterResponse:
    items = await get_cluster_items(session, cluster_id)
    if not items:
        raise HTTPException(status_code=404, detail=f"Кластер {cluster_id} не найден")
    return ClusterResponse(
        cluster_id=cluster_id,
        count=len(items),
        items=[NewsItemOut.model_validate(it) for it in items],
    )
