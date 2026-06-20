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

    # --- Кластеризация (фаза 3) ---
    # Порог косинусной близости для склейки дублей одной истории. 0.72 подобран на
    # тестовых примерах: ниже (~0.5) склеивает разные новости, выше — дробит дубли.
    cluster_similarity_threshold: float = 0.72
    # Бэкенды компонентов: дефолт — детерминированные, без torch/сети.
    ner_backend: str = "keyword"  # keyword | natasha
    embedder_backend: str = "hashing"  # hashing | sentence-transformers
    embedder_model: str = "cointegrated/rubert-tiny2"

    # --- Тональность (фаза 4) ---
    sentiment_backend: str = "lexicon"  # lexicon | dostoevsky
    # Нейтральная полоса [-band, band] для дискретной метки из score.
    sentiment_neutral_band: float = 0.15
    # Период полураспада веса свежести (дни) при агрегации фона компании.
    sentiment_half_life_days: float = 7.0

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
