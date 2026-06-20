"""POST /ingest — запустить сбор новостей; тяжёлую обработку увести в фон."""

from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_ingestion_runner, get_session_factory
from app.api.schemas import IngestRequest, IngestResponse
from app.services.processing import run_processing_job

logger = logging.getLogger(__name__)
router = APIRouter(tags=["ingestion"])


@router.post(
    "/ingest",
    response_model=IngestResponse,
    status_code=202,
    summary="Собрать новости и запланировать обработку",
)
async def ingest(
    request: IngestRequest,
    background: BackgroundTasks,
    runner=Depends(get_ingestion_runner),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
) -> IngestResponse:
    """Синхронно собирает новости (возвращает число новых), а NER/кластер/тональность
    выполняет в фоне — эндпоинт отвечает быстро."""
    new_items = await runner(limit=request.limit)
    background.add_task(run_processing_job, session_factory)
    logger.info("ingest: запрошено=%d, новых=%d", request.limit, new_items)
    return IngestResponse(new_items=new_items, processing="scheduled")
