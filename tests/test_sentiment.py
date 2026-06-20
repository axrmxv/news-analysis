"""Тесты тональности и ранжирования на размеченных примерах (офлайн)."""

from dataclasses import dataclass
from datetime import datetime

from app.sentiment.lexicon import LexiconSentimentProvider
from app.sentiment.service import (
    NEGATIVE,
    NEUTRAL,
    POSITIVE,
    SentimentService,
    label_from_score,
)


@dataclass
class NewsDoc:
    title: str
    raw_text: str = ""
    published_at: datetime | None = None
    company: str | None = None
    sentiment_label: str | None = None
    sentiment_score: float | None = None


NEG = "Компания понесла убытки, начались сокращения и проверки"
POS = "Компания показала рост прибыли и заключила выгодный контракт"
NEU = "Компания провела ежегодное собрание акционеров"


def make_service() -> SentimentService:
    return SentimentService(LexiconSentimentProvider(), neutral_band=0.15)


def test_negative_text_scores_below_zero():
    svc = make_service()
    item = NewsDoc(NEG)
    svc.score_news([item])
    assert item.sentiment_score < 0
    assert item.sentiment_label == NEGATIVE


def test_positive_text_scores_above_zero():
    svc = make_service()
    item = NewsDoc(POS)
    svc.score_news([item])
    assert item.sentiment_score > 0
    assert item.sentiment_label == POSITIVE


def test_neutral_text_near_zero():
    svc = make_service()
    item = NewsDoc(NEU)
    svc.score_news([item])
    assert item.sentiment_score == 0.0
    assert item.sentiment_label == NEUTRAL


def test_score_not_aggressively_rounded():
    # одно негативное слово -> заметно мягче, чем -1.0 (сглаживание +1)
    svc = make_service()
    item = NewsDoc("Зафиксирован штраф")
    svc.score_news([item])
    assert -1.0 < item.sentiment_score < 0.0


def test_label_from_score_bands():
    assert label_from_score(0.5) == POSITIVE
    assert label_from_score(-0.5) == NEGATIVE
    assert label_from_score(0.1) == NEUTRAL
    assert label_from_score(0.15) == POSITIVE  # граница включительно


def test_rank_news_negative_first_by_default():
    svc = make_service()
    items = [NewsDoc(POS), NewsDoc(NEG), NewsDoc(NEU)]
    ranked = svc.rank_news(items)
    scores = [it.sentiment_score for it in ranked]
    assert scores == sorted(scores)  # по возрастанию
    assert ranked[0].title == NEG
    assert ranked[-1].title == POS


def test_rank_news_descending():
    svc = make_service()
    items = [NewsDoc(POS), NewsDoc(NEG), NewsDoc(NEU)]
    ranked = svc.rank_news(items, descending=True)
    scores = [it.sentiment_score for it in ranked]
    assert scores == sorted(scores, reverse=True)
    assert ranked[0].title == POS


def test_rank_news_scores_missing_on_the_fly():
    svc = make_service()
    items = [NewsDoc(NEG), NewsDoc(POS)]
    svc.rank_news(items)
    assert all(it.sentiment_score is not None for it in items)
