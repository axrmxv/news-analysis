"""Эмбеддеры для семантической группировки.

- HashingEmbedder — детерминированный лексический эмбеддер (hashing trick по словам).
  Без зависимостей и сети, стабилен между запусками. Для near-duplicate детекции
  (две заметки об одном событии сильно пересекаются по лексике) этого достаточно в PoC.
- SentenceTransformerEmbedder — production-путь на rubert-tiny2 (ленивый импорт torch),
  ловит перефразы/синонимы, которые лексический эмбеддер пропустит.

Оба возвращают L2-нормированные векторы, поэтому косинус = скалярное произведение.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict

_TOKEN_RE = re.compile(r"[a-zа-яё0-9]+")
# Минимальный стоп-лист: частотные служебные слова раздувают сходство «обо всём».
_STOPWORDS = frozenset(
    "и в во не на он но что а то по из за от до для о об с со к у же бы ли как это".split()
)


def _tokens(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.casefold()) if t not in _STOPWORDS]


class HashingEmbedder:
    """Лексический эмбеддер на hashing trick (bag-of-words в фикс. размерность)."""

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vectorize(t) for t in texts]

    def _vectorize(self, text: str) -> list[float]:
        counts: dict[int, float] = defaultdict(float)
        for token in _tokens(text):
            digest = hashlib.md5(token.encode("utf-8")).hexdigest()
            idx = int(digest, 16) % self.dim
            counts[idx] += 1.0

        vec = [0.0] * self.dim
        for idx, value in counts.items():
            vec[idx] = value

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec


class SentenceTransformerEmbedder:
    """Production-эмбеддер на sentence-transformers (модель из конфига)."""

    def __init__(self, model_name: str = "cointegrated/rubert-tiny2") -> None:
        self.model_name = model_name
        self._model = None

    def _ensure(self) -> None:
        if self._model is None:
            from sentence_transformers import SentenceTransformer  # ленивый импорт

            self._model = SentenceTransformer(self.model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        self._ensure()
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [list(map(float, v)) for v in vectors]
