"""Точка входа FastAPI-приложения (async).

Фаза 0: минимальное приложение с эндпоинтом /health. Роутеры ingestion/clustering/
sentiment/services подключаются в следующих фазах.
"""

from fastapi import FastAPI

from app.api import health
from app.core.config import get_settings


def create_app() -> FastAPI:
    """Фабрика приложения — удобно для тестов и переопределения конфигурации."""
    settings = get_settings()

    app = FastAPI(
        title="News Analysis Service",
        description=(
            "Прототип сервиса анализа новостного фона компаний "
            "по новостям из домена .ru."
        ),
        version="0.0.1",
        debug=settings.debug,
    )

    app.include_router(health.router)
    return app


app = create_app()
