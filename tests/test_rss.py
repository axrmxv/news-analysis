"""Тесты парсинга RSS на офлайн-фикстуре (без сети)."""

from datetime import datetime, timezone

from app.ingestion.rss import parse_feed


def test_parse_feed_extracts_entries(sample_feed):
    entries = parse_feed(sample_feed, source="test")
    assert len(entries) == 4

    first = entries[0]
    assert first.source == "test"
    assert first.url == "https://example.ru/news/2024/01/01/gazprom/"
    assert "Газпром" in first.title
    assert first.published_at == datetime(2024, 1, 1, 9, 0, tzinfo=timezone.utc)


def test_parse_feed_all_have_url_and_title(sample_feed):
    entries = parse_feed(sample_feed, source="test")
    assert all(e.url and e.title for e in entries)
