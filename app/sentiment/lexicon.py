"""Лексиконный провайдер тональности (детерминированный дефолт).

Считает совпадения позитивных/негативных стемм и выводит непрерывный score:

    score = (pos - neg) / (pos + neg + 1)

Знаменатель со сглаживанием (+1) намеренно НЕ даёт слабым сигналам прыгать к ±1
(«не округляй агрессивно»): одно негативное слово -> score ≈ -0.5, а не -1.0.

Это PoC-дефолт без зависимостей и сети — он прозрачен и хорош для тестов, но не
понимает контекст/иронию (например «рекордные убытки» поймает и «рекорд», и «убыт»).
Production-путь — Dostoevsky/rubert за тем же интерфейсом (см. providers.py).
"""

from __future__ import annotations

import re

from app.sentiment.interfaces import SentimentResult

_TOKEN_RE = re.compile(r"[а-яёa-z0-9]+")

# Стеммы-подстроки. Списки заведомо неполные — PoC.
_POSITIVE = (
    "рост", "выросл", "вырос", "прибыл", "рекорд", "успех", "выгод", "улучш",
    "увелич", "поддержк", "награ", "побед", "лидер", "запуск", "инвестиц",
    "развит", "эффективн", "одобр", "договорил", "соглашен", "премь",
)
_NEGATIVE = (
    "убыт", "паден", "упал", "снизил", "сниж", "кризис", "авари", "штраф",
    "иск", "долг", "банкрот", "санкци", "потер", "сокращ", "увольн", "скандал",
    "провал", "обвал", "дефолт", "утечк", "взлом", "катастроф", "проблем",
    "наруш", "обвин", "арест", "жалоб",
)


def _count(stems: tuple[str, ...], tokens: list[str]) -> int:
    return sum(1 for tok in tokens for stem in stems if stem in tok)


class LexiconSentimentProvider:
    """Тональность по словарю позитивных/негативных стемм."""

    def predict(self, texts: list[str]) -> list[SentimentResult]:
        return [self._predict_one(t) for t in texts]

    def _predict_one(self, text: str) -> SentimentResult:
        tokens = _TOKEN_RE.findall(text.casefold())
        pos = _count(_POSITIVE, tokens)
        neg = _count(_NEGATIVE, tokens)
        total = pos + neg
        if total == 0:
            return SentimentResult(score=0.0, scores={"pos": 0.0, "neg": 0.0})
        score = (pos - neg) / (total + 1)
        # Псевдо-вероятности для совместимости формата (доли совпадений).
        scores = {"pos": pos / total, "neg": neg / total}
        return SentimentResult(score=score, scores=scores)
