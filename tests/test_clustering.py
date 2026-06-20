"""Тесты кластеризации на маленьком размеченном наборе (офлайн, детерминированно).

Используются дефолтные lightweight-компоненты (keyword NER + hashing-эмбеддер +
agglomerative-cosine), поэтому без сети и без torch.
"""

from dataclasses import dataclass, field

import pytest

from app.clustering.algorithm import AgglomerativeCosine
from app.clustering.embedding import HashingEmbedder
from app.clustering.industry import DictionaryIndustryClassifier
from app.clustering.ner import KeywordNerExtractor
from app.clustering.service import ClusteringService


@dataclass
class NewsDoc:
    """Тестовый объект, удовлетворяющий протоколу Clusterable."""

    title: str
    raw_text: str = ""
    company: str | None = None
    location: str | None = None
    industry: str | None = None
    cluster_id: int | None = field(default=None)


@pytest.fixture
def service() -> ClusteringService:
    return ClusteringService(
        ner=KeywordNerExtractor(),
        industry=DictionaryIndustryClassifier(),
        embedder=HashingEmbedder(),
        algorithm=AgglomerativeCosine(),
        threshold=0.72,
    )


@pytest.fixture
def docs() -> list[NewsDoc]:
    return [
        # Газпром, событие 1 (прибыль) — две почти одинаковые заметки -> один кластер
        NewsDoc("Газпром отчитался о рекордной годовой прибыли"),
        NewsDoc("Газпром сообщил о рекордной годовой прибыли"),
        # Газпром, событие 2 (авария) — другой сюжет -> другой кластер
        NewsDoc("Газпром устранил аварию на газопроводе в Сибири"),
        # Другая компания -> отдельная группа/кластер
        NewsDoc("Сбербанк запустил новый сервис для бизнеса"),
        # Нет распознаваемой компании -> корзина «без компании»
        NewsDoc("Минфин повысил прогноз по инфляции"),
    ]


def test_attributes_extracted(service, docs):
    service.cluster_news(docs)
    assert docs[0].company == "Газпром"
    assert docs[2].location == "Сибирь"
    assert docs[3].company == "Сбербанк"
    assert docs[0].industry == "нефтегаз"
    # «без компании»
    assert docs[4].company is None


def test_same_story_same_cluster(service, docs):
    service.cluster_news(docs)
    assert docs[0].cluster_id == docs[1].cluster_id


def test_different_event_different_cluster(service, docs):
    service.cluster_news(docs)
    assert docs[0].cluster_id != docs[2].cluster_id


def test_different_company_different_cluster(service, docs):
    service.cluster_news(docs)
    sber = docs[3].cluster_id
    assert sber not in {docs[0].cluster_id, docs[2].cluster_id}


def test_all_clusters_assigned(service, docs):
    service.cluster_news(docs)
    assert all(d.cluster_id is not None for d in docs)
    # 4 различных кластера: газпром-прибыль, газпром-авария, сбербанк, без-компании
    assert len({d.cluster_id for d in docs}) == 4


def test_no_company_bucket_isolated(service, docs):
    service.cluster_news(docs)
    no_company_id = docs[4].cluster_id
    others = {d.cluster_id for d in docs[:4]}
    assert no_company_id not in others


def test_deterministic(service, docs):
    service.cluster_news(docs)
    first = [d.cluster_id for d in docs]
    # повторный прогон на новых объектах с тем же содержимым даёт те же id
    docs2 = [NewsDoc(d.title, d.raw_text) for d in docs]
    service.cluster_news(docs2)
    assert [d.cluster_id for d in docs2] == first


def test_empty_input(service):
    assert service.cluster_news([]) == []
