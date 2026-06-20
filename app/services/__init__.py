"""Бизнес-логика и агрегация «новостного фона компании».

Сквозной пайплайн (`process_pending`) и запросы для REST-слоя.
"""

from app.services.processing import process_pending, run_processing_job
from app.services.queries import (
    BackgroundResult,
    ClusterSummary,
    get_cluster_items,
    get_company_background,
    list_news,
)

__all__ = [
    "process_pending",
    "run_processing_job",
    "list_news",
    "get_cluster_items",
    "get_company_background",
    "BackgroundResult",
    "ClusterSummary",
]
