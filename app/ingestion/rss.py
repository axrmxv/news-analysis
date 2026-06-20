"""Парсинг RSS-лент через feedparser.

`parse_feed` принимает уже скачанный контент (строку/байты), поэтому не ходит в сеть и
тестируется на офлайн-фикстурах. Сетевую часть берёт на себя `fetch.Fetcher`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from time import struct_time

import feedparser


@dataclass
class RawEntry:
    """Сырая запись из RSS до нормализации."""

    source: str
    url: str
    title: str
    summary: str
    published_at: datetime | None


def parse_feed(content: str | bytes, source: str) -> list[RawEntry]:
    """Распарсить RSS/Atom-контент в список RawEntry.

    Записи без ссылки или заголовка пропускаются — без них новость бесполезна.
    """
    parsed = feedparser.parse(content)
    entries: list[RawEntry] = []
    for item in parsed.entries:
        url = (item.get("link") or "").strip()
        title = (item.get("title") or "").strip()
        if not url or not title:
            continue
        entries.append(
            RawEntry(
                source=source,
                url=url,
                title=title,
                summary=item.get("summary", "") or "",
                published_at=_to_datetime(item.get("published_parsed")),
            )
        )
    return entries


def _to_datetime(value: struct_time | None) -> datetime | None:
    """feedparser отдаёт время как struct_time в UTC -> aware datetime."""
    if value is None:
        return None
    return datetime(*value[:6], tzinfo=timezone.utc)
