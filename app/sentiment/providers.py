"""Production-провайдеры тональности (ленивая загрузка моделей).

DostoevskyProvider — быстрый дефолт на FastText. Модель грузится при первом вызове,
чтобы импорт модуля и офлайн-тесты не требовали dostoevsky/fasttext.

Установка модели (один раз):
    pip install -e ".[nlp]"
    python -m dostoevsky download fasttext-social-network-model
"""

from __future__ import annotations

from app.sentiment.interfaces import SentimentResult


class DostoevskyProvider:
    """Тональность через FastTextSocialNetworkModel (Dostoevsky)."""

    def __init__(self) -> None:
        self._model = None
        self._tokenizer = None

    def _ensure(self) -> None:
        if self._model is not None:
            return
        from dostoevsky.models import FastTextSocialNetworkModel  # ленивый импорт
        from dostoevsky.tokenization import RegexTokenizer

        self._tokenizer = RegexTokenizer()
        self._model = FastTextSocialNetworkModel(tokenizer=self._tokenizer)

    def predict(self, texts: list[str]) -> list[SentimentResult]:
        self._ensure()
        # Dostoevsky возвращает по тексту dict вероятностей классов
        # {negative, positive, neutral, skip, speech}.
        raw = self._model.predict(texts, k=5)
        results: list[SentimentResult] = []
        for probs in raw:
            p_pos = float(probs.get("positive", 0.0))
            p_neg = float(probs.get("negative", 0.0))
            p_neu = float(probs.get("neutral", 0.0))
            results.append(
                SentimentResult(
                    score=p_pos - p_neg,  # см. договорённость в interfaces
                    scores={"pos": p_pos, "neg": p_neg, "neu": p_neu},
                )
            )
        return results
