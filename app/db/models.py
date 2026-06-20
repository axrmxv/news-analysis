"""ORM-модели слоя данных.

Пока одна сущность — NewsItem. Поля под NLP-обогащение (company/location/industry/
sentiment_*/cluster_id) на этом этапе nullable: их заполняют фазы 3–4.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NewsItem(Base):
    """Единица новости: сырьё из ingestion + поля под обогащение анализом."""

    __tablename__ = "news_item"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    # --- Источник / идентификация ---
    source: Mapped[str] = mapped_column(String(128), nullable=False)
    # url уникален — на нём строится идемпотентность ingestion (upsert по url).
    url: Mapped[str] = mapped_column(String(2048), nullable=False, unique=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- Контент ---
    title: Mapped[str] = mapped_column(String(1024), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="ru")

    # --- Обогащение (фазы 3–4) ---
    company: Mapped[str | None] = mapped_column(String(512), nullable=True)
    location: Mapped[str | None] = mapped_column(String(512), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)

    sentiment_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    sentiment_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    cluster_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    # --- Служебное ---
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        # score хранится в диапазоне [-1, 1]; NULL допустим (ещё не размечено).
        CheckConstraint(
            "sentiment_score IS NULL OR (sentiment_score >= -1 AND sentiment_score <= 1)",
            name="ck_news_item_sentiment_score_range",
        ),
        Index("ix_news_item_company", "company"),
        Index("ix_news_item_published_at", "published_at"),
        Index("ix_news_item_cluster_id", "cluster_id"),
    )

    def __repr__(self) -> str:  # pragma: no cover - отладочное представление
        return f"<NewsItem id={self.id} source={self.source!r} url={self.url!r}>"
