"""Точка входа FastAPI-приложения (async).

Связывает ingestion + clustering + sentiment за REST-слоем:
/ingest, /news, /companies/{name}/background, /clusters/{id}, /health.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import clusters, companies, health, ingest, news
from app.core.config import get_settings
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Фабрика приложения — удобно для тестов и переопределения конфигурации."""
    settings = get_settings()
    configure_logging("DEBUG" if settings.debug else "INFO")

    app = FastAPI(
        title="News Analysis Service",
        description=(
            "Прототип сервиса анализа новостного фона компаний "
            "по новостям из домена .ru."
        ),
        version="0.0.1",
        debug=settings.debug,
    )

    for module in (health, ingest, news, clusters, companies):
        app.include_router(module.router)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Логируем со стеком, наружу отдаём обезличенную 500 (не светим внутренности).
        logger.exception("необработанная ошибка на %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Внутренняя ошибка сервера"})

    return app


app = create_app()
