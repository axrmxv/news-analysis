"""Сервис кластеризации: извлечение атрибутов + семантическая группировка.

Двухуровневый подход (см. задание):
A. Для каждой новости извлекаем company/location/industry.
B. Группируем новости по компании, внутри группы кластеризуем семантически (дубли
   одной истории -> один cluster_id). Новости без распознанной компании идут в
   отдельную корзину «без компании» и кластеризуются между собой там же.

Компоненты (NER, классификатор отрасли, эмбеддер, алгоритм) внедряются через конструктор
— это и есть «чистый интерфейс с внедрением зависимостей» из требований.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from typing import TypeVar

from app.clustering.algorithm import AgglomerativeCosine
from app.clustering.embedding import HashingEmbedder
from app.clustering.industry import DictionaryIndustryClassifier
from app.clustering.interfaces import (
    ClusterAlgorithm,
    Clusterable,
    Embedder,
    IndustryClassifier,
    NerExtractor,
)
from app.clustering.ner import KeywordNerExtractor
from app.clustering.normalize import company_key, normalize_company

# Ключ корзины «без компании».
NO_COMPANY = "\x00no_company"

T = TypeVar("T", bound=Clusterable)


class ClusteringService:
    """Оркестрирует извлечение атрибутов и кластеризацию новостей."""

    def __init__(
        self,
        ner: NerExtractor,
        industry: IndustryClassifier,
        embedder: Embedder,
        algorithm: ClusterAlgorithm,
        *,
        threshold: float = 0.72,
    ) -> None:
        self.ner = ner
        self.industry = industry
        self.embedder = embedder
        self.algorithm = algorithm
        self.threshold = threshold

    def cluster_news(self, items: Sequence[T]) -> Sequence[T]:
        """Заполнить company/location/industry/cluster_id у всех items (мутирует на месте)."""
        if not items:
            return items

        # --- A. Атрибуты ---
        for item in items:
            text = self._text_of(item)
            company_raw, location = self.ner.extract(text)
            item.company = normalize_company(company_raw)
            item.location = location
            item.industry = self.industry.classify(text)

        # --- B. Группировка по компании + кластеризация внутри группы ---
        groups: dict[str, list[T]] = defaultdict(list)
        for item in items:
            key = company_key(item.company) or NO_COMPANY
            groups[key].append(item)

        next_cluster_id = 0
        # Стабильный порядок групп -> воспроизводимые id (корзина «без компании» в конце).
        for key in sorted(groups, key=lambda k: (k == NO_COMPANY, k)):
            group = groups[key]
            vectors = self.embedder.embed([self._text_of(it) for it in group])
            labels = self.algorithm.cluster(vectors, self.threshold)

            local_to_global: dict[int, int] = {}
            for item, label in zip(group, labels):
                if label not in local_to_global:
                    local_to_global[label] = next_cluster_id
                    next_cluster_id += 1
                item.cluster_id = local_to_global[label]

        return items

    @staticmethod
    def _text_of(item: Clusterable) -> str:
        return f"{item.title} {item.raw_text}".strip()


def build_clustering_service(settings: object | None = None) -> ClusteringService:
    """Собрать сервис из конфигурации.

    Дефолт — детерминированные компоненты (keyword NER + hashing-эмбеддер): работают
    офлайн, без torch. Переключение на Natasha/sentence-transformers — через настройки
    (`ner_backend`, `embedder_backend`), импорт тяжёлых пакетов ленивый.
    """
    from app.core.config import get_settings

    cfg = settings or get_settings()

    ner: NerExtractor
    if getattr(cfg, "ner_backend", "keyword") == "natasha":
        from app.clustering.ner import NatashaNerExtractor

        ner = NatashaNerExtractor()
    else:
        ner = KeywordNerExtractor()

    embedder: Embedder
    if getattr(cfg, "embedder_backend", "hashing") == "sentence-transformers":
        from app.clustering.embedding import SentenceTransformerEmbedder

        embedder = SentenceTransformerEmbedder(
            getattr(cfg, "embedder_model", "cointegrated/rubert-tiny2")
        )
    else:
        embedder = HashingEmbedder()

    return ClusteringService(
        ner=ner,
        industry=DictionaryIndustryClassifier(),
        embedder=embedder,
        algorithm=AgglomerativeCosine(),
        threshold=getattr(cfg, "cluster_similarity_threshold", 0.72),
    )


def cluster_news(items: Sequence[T], settings: object | None = None) -> Sequence[T]:
    """Удобная обёртка: собрать дефолтный сервис и кластеризовать."""
    return build_clustering_service(settings).cluster_news(items)
