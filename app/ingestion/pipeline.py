"""Оркестрация ingestion: RSS -> полный текст -> нормализация -> дедуп -> БД.

Чистые шаги (extract_main_text, normalize_entry, dedup_items, filter_russian)
не зависят от сети/БД и тестируются офлайн. `run_ingestion` связывает их с загрузчиком
и хранилищем; идемпотентность обеспечивается upsert по url (ON CONFLICT DO NOTHING).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import NewsItem
from app.db.session import AsyncSessionLocal
from app.ingestion.fetch import Fetcher
from app.ingestion.normalize import (
    collapse_whitespace,
    detect_language,
    is_russian,
    normalize_title,
    strip_html,
)
from app.ingestion.rss import RawEntry, parse_feed
from app.ingestion.sources import FeedSource, get_feeds

logger = logging.getLogger(__name__)

# Теги, не несущие содержания статьи.
_BOILERPLATE_TAGS = ("script", "style", "noscript", "nav", "footer", "header", "aside", "form")


@dataclass
class NormalizedItem:
    """Нормализованная новость, готовая к сохранению."""

    source: str
    url: str
    title: str
    raw_text: str
    language: str
    published_at: datetime | None


class SupportsFetch(Protocol):
    """Минимальный интерфейс загрузчика — для подмены в тестах."""

    async def fetch_text(self, url: str) -> str | None: ...


def extract_main_text(html: str) -> str:
    """Достать основной текст статьи из HTML, выкинув скрипты/навигацию/подвал."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_BOILERPLATE_TAGS):
        tag.decompose()
    container = soup.find("article") or soup.find("main") or soup.body or soup
    return collapse_whitespace(container.get_text(separator=" "))


def normalize_entry(entry: RawEntry, full_text: str | None = None) -> NormalizedItem:
    """Привести сырую RSS-запись (+ опц. полный текст) к NormalizedItem."""
    title = strip_html(entry.title)
    body = full_text if full_text else strip_html(entry.summary)
    body = collapse_whitespace(body)
    language = detect_language(f"{title} {body}")
    return NormalizedItem(
        source=entry.source,
        url=entry.url,
        title=title,
        raw_text=body,
        language=language,
        published_at=entry.published_at,
    )


def filter_russian(items: Iterable[NormalizedItem]) -> list[NormalizedItem]:
    """Оставить только русскоязычные новости."""
    return [it for it in items if is_russian(f"{it.title} {it.raw_text}")]


def dedup_items(
    items: Iterable[NormalizedItem],
    known_urls: Iterable[str] = (),
    known_titles: Iterable[str] = (),
) -> list[NormalizedItem]:
    """Убрать дубли по url и по нормализованному заголовку.

    `known_urls`/`known_titles` — уже существующее в БД (чтобы не плодить дубли между
    запусками). Внутри батча первая встретившаяся версия выигрывает.
    """
    seen_urls = set(known_urls)
    seen_titles = set(known_titles)
    result: list[NormalizedItem] = []
    for item in items:
        title_key = normalize_title(item.title)
        if item.url in seen_urls or title_key in seen_titles:
            continue
        seen_urls.add(item.url)
        seen_titles.add(title_key)
        result.append(item)
    return result


async def _load_existing_keys(session: AsyncSession) -> tuple[set[str], set[str]]:
    """Считать url и нормализованные заголовки уже сохранённых новостей."""
    rows = (await session.execute(select(NewsItem.url, NewsItem.title))).all()
    urls = {row.url for row in rows}
    titles = {normalize_title(row.title) for row in rows}
    return urls, titles


async def _insert_new(session: AsyncSession, items: list[NormalizedItem]) -> int:
    """Вставить новости, игнорируя конфликт по url (идемпотентность). Вернуть число вставленных."""
    if not items:
        return 0
    values = [
        {
            "source": it.source,
            "url": it.url,
            "title": it.title,
            "raw_text": it.raw_text,
            "language": it.language,
            "published_at": it.published_at,
        }
        for it in items
    ]
    stmt = (
        pg_insert(NewsItem)
        .values(values)
        .on_conflict_do_nothing(index_elements=["url"])
        .returning(NewsItem.id)
    )
    result = await session.execute(stmt)
    inserted = len(result.scalars().all())
    await session.commit()
    return inserted


async def run_ingestion(
    limit: int = 100,
    *,
    feeds: list[FeedSource] | None = None,
    fetcher: SupportsFetch | None = None,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    fetch_full_text: bool = True,
) -> int:
    """Собрать новости из лент и сохранить новые в БД. Вернуть число добавленных.

    Идемпотентна: повторный запуск не плодит дубли (upsert по url + дедуп по заголовку).
    """
    feeds = feeds or get_feeds()
    own_fetcher = fetcher is None
    fetcher = fetcher or Fetcher()

    try:
        raw_entries: list[RawEntry] = []
        for feed in feeds:
            content = await fetcher.fetch_text(feed.url)
            if not content:
                continue
            raw_entries.extend(parse_feed(content, feed.name))

        raw_entries = raw_entries[:limit]

        normalized: list[NormalizedItem] = []
        for entry in raw_entries:
            full_text: str | None = None
            if fetch_full_text:
                html = await fetcher.fetch_text(entry.url)
                full_text = extract_main_text(html) if html else None
            normalized.append(normalize_entry(entry, full_text=full_text))

        normalized = filter_russian(normalized)

        async with session_factory() as session:
            known_urls, known_titles = await _load_existing_keys(session)
            fresh = dedup_items(normalized, known_urls, known_titles)
            inserted = await _insert_new(session, fresh)

        logger.info(
            "ingestion: лент=%d, записей=%d, новых=%d", len(feeds), len(normalized), inserted
        )
        return inserted
    finally:
        if own_fetcher and isinstance(fetcher, Fetcher):
            await fetcher.aclose()
