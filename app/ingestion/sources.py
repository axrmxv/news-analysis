"""Список новостных лент (.ru). Вынесен из кода, переопределяется через окружение.

Все ленты — публичные RSS. Переопределить можно переменной окружения
`INGESTION_FEEDS` в формате `name=url,name=url`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class FeedSource:
    name: str
    url: str


# Публичные RSS-ленты крупных российских изданий (домен .ru).
DEFAULT_FEEDS: tuple[FeedSource, ...] = (
    FeedSource("lenta", "https://lenta.ru/rss/news"),
    FeedSource("rbc", "https://rssexport.rbc.ru/rbcnews/news/30/full.rss"),
    FeedSource("tass", "https://tass.ru/rss/v2.xml"),
    FeedSource("interfax", "https://www.interfax.ru/rss.asp"),
)


def get_feeds() -> list[FeedSource]:
    """Ленты из окружения (INGESTION_FEEDS) либо дефолтный список."""
    raw = os.getenv("INGESTION_FEEDS", "").strip()
    if not raw:
        return list(DEFAULT_FEEDS)

    feeds: list[FeedSource] = []
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk or "=" not in chunk:
            continue
        name, url = chunk.split("=", 1)
        feeds.append(FeedSource(name.strip(), url.strip()))
    return feeds or list(DEFAULT_FEEDS)
