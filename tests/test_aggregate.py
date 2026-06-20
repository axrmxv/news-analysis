"""Тесты агрегации «новостного фона компании» (офлайн, детерминированно).

Работаем на заранее размеченных NewsDoc (sentiment_score/label заданы вручную),
чтобы проверять именно логику агрегации, а не модель тональности.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.sentiment.aggregate import (
    aggregate_company_sentiment,
    group_by_company,
)

NOW = datetime(2024, 6, 1, tzinfo=timezone.utc)


@dataclass
class NewsDoc:
    title: str
    raw_text: str = ""
    published_at: datetime | None = None
    company: str | None = None
    sentiment_label: str | None = None
    sentiment_score: float | None = None


def _item(company, score, label, days_ago=0):
    return NewsDoc(
        title=f"{company} {label}",
        company=company,
        sentiment_score=score,
        sentiment_label=label,
        published_at=NOW - timedelta(days=days_ago),
    )


def test_group_by_company_skips_empty_company():
    items = [_item("Газпром", -0.5, "negative"), NewsDoc("без компании")]
    groups = group_by_company(items)
    assert set(groups) == {"Газпром"}


def test_negative_share_and_top_negative():
    items = [
        _item("Газпром", -0.8, "negative"),
        _item("Газпром", -0.3, "negative"),
        _item("Газпром", 0.6, "positive"),
    ]
    bg = aggregate_company_sentiment({"Газпром": items}, now=NOW)["Газпром"]
    assert bg.count == 3
    assert abs(bg.negative_share - 2 / 3) < 1e-9
    assert abs(bg.positive_share - 1 / 3) < 1e-9
    # топ-негатив отсортирован по возрастанию score
    assert [it.sentiment_score for it in bg.top_negative] == [-0.8, -0.3, 0.6]
    assert bg.top_negative[0].sentiment_score == -0.8


def test_recency_weighting_recent_dominates():
    # свежий негатив против старого позитива той же силы -> средний фон негативный
    items = [
        _item("Сбербанк", -0.6, "negative", days_ago=0),
        _item("Сбербанк", 0.6, "positive", days_ago=30),
    ]
    bg = aggregate_company_sentiment(
        {"Сбербанк": items}, now=NOW, half_life_days=7.0
    )["Сбербанк"]
    assert bg.avg_score < 0


def test_top_n_limit():
    items = [_item("X", -0.1 * i, "negative", days_ago=i) for i in range(1, 6)]
    bg = aggregate_company_sentiment({"X": items}, now=NOW, top_n=2)["X"]
    assert len(bg.top_negative) == 2


def test_missing_date_is_downweighted():
    # новость без даты должна слабо влиять на фон по сравнению со свежей
    fresh = _item("Y", 0.9, "positive", days_ago=0)
    undated = NewsDoc("Y old", company="Y", sentiment_score=-0.9, sentiment_label="negative")
    bg = aggregate_company_sentiment({"Y": [fresh, undated]}, now=NOW)["Y"]
    # свежий позитив перевешивает недатированный негатив
    assert bg.avg_score > 0
