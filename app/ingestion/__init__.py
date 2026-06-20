"""Скрейпинг (.ru RSS/HTML) и нормализация/дедуп новостей.

Публичный API модуля: оркестратор `run_ingestion` и чистые шаги пайплайна.
"""

from app.ingestion.pipeline import (
    NormalizedItem,
    dedup_items,
    extract_main_text,
    filter_russian,
    normalize_entry,
    run_ingestion,
)
from app.ingestion.rss import RawEntry, parse_feed
from app.ingestion.sources import FeedSource, get_feeds

__all__ = [
    "run_ingestion",
    "normalize_entry",
    "dedup_items",
    "filter_russian",
    "extract_main_text",
    "NormalizedItem",
    "RawEntry",
    "parse_feed",
    "FeedSource",
    "get_feeds",
]
