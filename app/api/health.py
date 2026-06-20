"""Health-check роутер.

В фазе 0 проверка намеренно минимальна (liveness): сервис поднялся и отвечает.
Проверку доступности БД (readiness) добавим в фазе 2, когда появится слой данных.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
async def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.environment,
    )
