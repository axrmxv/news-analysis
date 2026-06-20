"""Контракты компонентов кластеризации.

Все тяжёлые модели (Natasha, sentence-transformers) скрыты за этими интерфейсами и
внедряются в сервис извне. Это позволяет:
- в тестах/PoC использовать детерминированные lightweight-реализации (без сети/torch);
- в production подменить их на Natasha NER и rubert-эмбеддинги, не трогая сервис.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class NerExtractor(Protocol):
    """Извлечение организации и локации из текста новости."""

    def extract(self, text: str) -> tuple[str | None, str | None]:
        """Вернуть (company_raw, location) — любое поле может быть None."""
        ...


@runtime_checkable
class IndustryClassifier(Protocol):
    """Определение отрасли новости."""

    def classify(self, text: str) -> str | None: ...


@runtime_checkable
class Embedder(Protocol):
    """Векторизация текстов (для семантической группировки дублей)."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Вернуть L2-нормированные векторы (cosine = скалярное произведение)."""
        ...


@runtime_checkable
class ClusterAlgorithm(Protocol):
    """Кластеризация набора векторов в метки 0..k-1."""

    def cluster(self, vectors: list[list[float]], threshold: float) -> list[int]: ...


@runtime_checkable
class Clusterable(Protocol):
    """Что должен уметь объект новости, чтобы его можно было кластеризовать.

    NewsItem (ORM) и тестовый NewsDoc удовлетворяют этому протоколу.
    """

    title: str
    raw_text: str
    company: str | None
    location: str | None
    industry: str | None
    cluster_id: int | None
