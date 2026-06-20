"""Кластеризация новостей (компания/локация/отрасль + дедуп истории).

Публичный API: `cluster_news` / `build_clustering_service` и сменные компоненты за
интерфейсами из `interfaces`.
"""

from app.clustering.algorithm import AgglomerativeCosine
from app.clustering.embedding import HashingEmbedder, SentenceTransformerEmbedder
from app.clustering.industry import DictionaryIndustryClassifier
from app.clustering.ner import KeywordNerExtractor, NatashaNerExtractor
from app.clustering.normalize import company_key, normalize_company
from app.clustering.service import (
    NO_COMPANY,
    ClusteringService,
    build_clustering_service,
    cluster_news,
)

__all__ = [
    "cluster_news",
    "build_clustering_service",
    "ClusteringService",
    "NO_COMPANY",
    "AgglomerativeCosine",
    "HashingEmbedder",
    "SentenceTransformerEmbedder",
    "DictionaryIndustryClassifier",
    "KeywordNerExtractor",
    "NatashaNerExtractor",
    "normalize_company",
    "company_key",
]
