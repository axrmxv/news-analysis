"""Pydantic-схемы запросов и ответов REST-слоя."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SentimentLabel = Literal["negative", "neutral", "positive"]


# --- Новость ---
class NewsItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    url: str
    published_at: datetime | None
    title: str
    company: str | None
    location: str | None
    industry: str | None
    sentiment_label: str | None
    sentiment_score: float | None
    cluster_id: int | None


# --- /ingest ---
class IngestRequest(BaseModel):
    limit: int = Field(default=50, ge=1, le=1000, description="Сколько новостей собрать")


class IngestResponse(BaseModel):
    new_items: int = Field(description="Сколько новых новостей сохранено")
    processing: str = Field(description="Статус фоновой обработки (NER/кластер/тональность)")


# --- /news ---
class NewsListResponse(BaseModel):
    items: list[NewsItemOut]
    total: int
    limit: int
    offset: int


# --- /clusters/{id} ---
class ClusterResponse(BaseModel):
    cluster_id: int
    count: int
    items: list[NewsItemOut]


# --- /companies/{name}/background ---
class ClusterSummaryOut(BaseModel):
    cluster_id: int
    size: int
    sample_title: str


class CompanyBackgroundResponse(BaseModel):
    company: str
    count: int
    avg_score: float = Field(description="Средневзвешенный score (вес по свежести)")
    negative_share: float
    positive_share: float
    clusters: list[ClusterSummaryOut]
    top_negative: list[NewsItemOut]


# --- Ошибки ---
class ErrorResponse(BaseModel):
    detail: str
