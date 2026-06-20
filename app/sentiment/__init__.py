"""Анализ тональности новостей (score -1..+1 + метка) и агрегация фона компании.

Публичный API: разметка/ранжирование (`score_news`, `rank_news`) и агрегация
(`aggregate_company_sentiment`). Провайдеры сменные через интерфейс SentimentProvider.
"""

from app.sentiment.aggregate import (
    CompanyBackground,
    aggregate_company_sentiment,
    group_by_company,
)
from app.sentiment.interfaces import SentimentProvider, SentimentResult
from app.sentiment.lexicon import LexiconSentimentProvider
from app.sentiment.service import (
    SentimentService,
    build_sentiment_service,
    label_from_score,
    rank_news,
    score_news,
)

__all__ = [
    "score_news",
    "rank_news",
    "label_from_score",
    "SentimentService",
    "build_sentiment_service",
    "SentimentProvider",
    "SentimentResult",
    "LexiconSentimentProvider",
    "aggregate_company_sentiment",
    "group_by_company",
    "CompanyBackground",
]
