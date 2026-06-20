"""Сервис тональности: разметка новостей и ранжирование.

- score_news: проставляет sentiment_score (float -1..1) и sentiment_label.
- rank_news: сортирует по score (по умолчанию от негативных к позитивным).

Метка выводится из score единой нейтральной полосой `neutral_band` для всех
провайдеров — так метка и score всегда согласованы.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar

from app.sentiment.interfaces import Sentimentable, SentimentProvider

T = TypeVar("T", bound=Sentimentable)

NEGATIVE = "negative"
NEUTRAL = "neutral"
POSITIVE = "positive"


def label_from_score(score: float, neutral_band: float = 0.15) -> str:
    """Дискретная метка из непрерывного score по нейтральной полосе [-band, band]."""
    if score >= neutral_band:
        return POSITIVE
    if score <= -neutral_band:
        return NEGATIVE
    return NEUTRAL


class SentimentService:
    """Размечает и ранжирует новости по тональности."""

    def __init__(
        self,
        provider: SentimentProvider,
        *,
        neutral_band: float = 0.15,
    ) -> None:
        self.provider = provider
        self.neutral_band = neutral_band

    def score_news(self, items: Sequence[T]) -> Sequence[T]:
        """Проставить sentiment_score и sentiment_label (мутирует на месте)."""
        if not items:
            return items
        texts = [f"{it.title} {it.raw_text}".strip() for it in items]
        results = self.provider.predict(texts)
        for item, result in zip(items, results):
            item.sentiment_score = result.score
            item.sentiment_label = label_from_score(result.score, self.neutral_band)
        return items

    def rank_news(self, items: Sequence[T], *, descending: bool = False) -> list[T]:
        """Отсортировать по score. По умолчанию — негативные первыми.

        Несосчитанные новости (sentiment_score is None) размечаются на лету.
        """
        pending = [it for it in items if it.sentiment_score is None]
        if pending:
            self.score_news(pending)
        return sorted(
            items,
            key=lambda it: it.sentiment_score if it.sentiment_score is not None else 0.0,
            reverse=descending,
        )


def build_sentiment_service(settings: object | None = None) -> SentimentService:
    """Собрать сервис из конфигурации (дефолт — лексиконный провайдер, офлайн)."""
    from app.core.config import get_settings

    cfg = settings or get_settings()

    provider: SentimentProvider
    if getattr(cfg, "sentiment_backend", "lexicon") == "dostoevsky":
        from app.sentiment.providers import DostoevskyProvider

        provider = DostoevskyProvider()
    else:
        from app.sentiment.lexicon import LexiconSentimentProvider

        provider = LexiconSentimentProvider()

    return SentimentService(
        provider,
        neutral_band=getattr(cfg, "sentiment_neutral_band", 0.15),
    )


def rank_news(
    items: Sequence[T], *, descending: bool = False, settings: object | None = None
) -> list[T]:
    """Удобная обёртка: собрать дефолтный сервис, разметить и ранжировать."""
    return build_sentiment_service(settings).rank_news(items, descending=descending)


def score_news(items: Sequence[T], settings: object | None = None) -> Sequence[T]:
    """Удобная обёртка: разметить новости дефолтным сервисом."""
    return build_sentiment_service(settings).score_news(items)
