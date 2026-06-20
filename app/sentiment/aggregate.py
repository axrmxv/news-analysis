"""Агрегация «новостного фона компании».

По набору уже размеченных новостей считает для каждой компании:
- avg_score — средневзвешенный score, вес по свежести (свежие новости важнее);
- negative_share — доля негативных новостей;
- top_negative — N самых негативных новостей.

Вес свежести: экспоненциальное затухание с периодом полураспада `half_life_days`:
    weight = 0.5 ** (age_days / half_life_days)
Новость без даты считается «старой» (age = 2 * half_life) и слабо влияет на средний фон.

Функция чистая (зависит только от входа и опционального `now`) — детерминирована и
тестируется офлайн. Использует уже проставленные sentiment_score/label (см. service).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TypeVar

from app.sentiment.interfaces import Sentimentable
from app.sentiment.service import NEGATIVE

T = TypeVar("T", bound=Sentimentable)


@dataclass
class CompanyBackground:
    """Агрегированный новостной фон одной компании."""

    company: str
    count: int
    avg_score: float
    negative_share: float
    positive_share: float
    top_negative: list


def group_by_company(items: Sequence[T]) -> dict[str, list[T]]:
    """Сгруппировать новости по компании (без компании — пропускаются)."""
    groups: dict[str, list[T]] = defaultdict(list)
    for item in items:
        if item.company:
            groups[item.company].append(item)
    return dict(groups)


def _freshness_weight(
    published_at: datetime | None, now: datetime, half_life_days: float
) -> float:
    if published_at is None:
        age_days = 2 * half_life_days  # нет даты -> считаем старой
    else:
        # Наивные даты (например из SQLite) трактуем как UTC, чтобы не падать на
        # вычитании aware-naive.
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (now - published_at).total_seconds() / 86400.0)
    return 0.5 ** (age_days / half_life_days)


def _is_negative(item: Sentimentable, neutral_band: float) -> bool:
    if item.sentiment_label is not None:
        return item.sentiment_label == NEGATIVE
    return item.sentiment_score is not None and item.sentiment_score <= -neutral_band


def aggregate_company_sentiment(
    items_by_company: Mapping[str, Sequence[T]],
    *,
    now: datetime | None = None,
    top_n: int = 3,
    half_life_days: float = 7.0,
    neutral_band: float = 0.15,
) -> dict[str, CompanyBackground]:
    """Посчитать новостной фон по каждой компании."""
    now = now or datetime.now(timezone.utc)
    result: dict[str, CompanyBackground] = {}

    for company, items in items_by_company.items():
        items = list(items)
        if not items:
            continue

        weighted_sum = 0.0
        weight_total = 0.0
        for it in items:
            score = it.sentiment_score if it.sentiment_score is not None else 0.0
            w = _freshness_weight(it.published_at, now, half_life_days)
            weighted_sum += w * score
            weight_total += w
        avg_score = weighted_sum / weight_total if weight_total > 0 else 0.0

        neg_count = sum(1 for it in items if _is_negative(it, neutral_band))
        pos_count = sum(
            1
            for it in items
            if it.sentiment_score is not None and it.sentiment_score >= neutral_band
        )

        # Самые негативные — по возрастанию score (None в конец).
        scored = [it for it in items if it.sentiment_score is not None]
        top_negative = sorted(scored, key=lambda it: it.sentiment_score)[:top_n]

        result[company] = CompanyBackground(
            company=company,
            count=len(items),
            avg_score=avg_score,
            negative_share=neg_count / len(items),
            positive_share=pos_count / len(items),
            top_negative=top_negative,
        )

    return result
