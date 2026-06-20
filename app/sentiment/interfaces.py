"""Контракты модуля тональности.

Провайдер тональности скрыт за интерфейсом SentimentProvider и внедряется в сервис —
модель (Dostoevsky/rubert/лексикон) меняется без переписывания бизнес-логики.

Договорённость о score:
    score = P(pos) - P(neg)  ∈ [-1.0, +1.0]
где P(pos)/P(neg) — вероятности классов от модели. -1 — резкий негатив, +1 — резкий
позитив, около 0 — нейтрально/смешанно. Дискретная метка выводится из score по
нейтральной полосе (см. service.label_from_score), единообразно для всех провайдеров.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable


@dataclass
class SentimentResult:
    """Результат предсказания тональности для одного текста."""

    score: float  # P(pos) - P(neg), диапазон [-1, 1]
    scores: dict[str, float] | None = None  # сырые вероятности классов, если есть


@runtime_checkable
class SentimentProvider(Protocol):
    """Источник оценки тональности. Батч-интерфейс ради эффективности."""

    def predict(self, texts: list[str]) -> list[SentimentResult]: ...


@runtime_checkable
class Sentimentable(Protocol):
    """Что нужно от объекта новости для тональности/агрегации.

    NewsItem (ORM) и тестовый NewsDoc удовлетворяют этому протоколу.
    """

    title: str
    raw_text: str
    published_at: datetime | None
    company: str | None
    sentiment_label: str | None
    sentiment_score: float | None
