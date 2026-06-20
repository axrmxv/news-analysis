"""Конфигурация приложения.

Все настройки читаются из переменных окружения (или из файла `.env` в dev).
В репозитории хранится только `.env.example` — реальных секретов в git нет.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки сервиса, собираемые из окружения."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Приложение ---
    app_name: str = "news-analysis"
    environment: str = "development"
    debug: bool = False

    # --- PostgreSQL ---
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_user: str = "news"
    postgres_password: str = "news"
    postgres_db: str = "news"

    # --- Прочее ---
    # User-Agent для будущего скрейпинга (этичный сбор — фаза 2).
    scraper_user_agent: str = Field(
        default="news-analysis-bot/0.1 (+https://example.com/bot)"
    )

    @property
    def database_url(self) -> str:
        """Async-DSN для SQLAlchemy/psycopg (используется начиная с фазы 2)."""
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def sync_database_url(self) -> str:
        """Синхронный DSN (нужен alembic для миграций)."""
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    """Кэшированный доступ к настройкам (один объект на процесс)."""
    return Settings()
