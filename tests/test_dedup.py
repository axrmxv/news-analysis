"""Тесты дедупликации и фильтра по языку на end-to-end офлайн-цепочке.

Прогоняем фикстуру RSS через нормализацию -> фильтр языка -> дедуп, как это делает
run_ingestion, но без сети и БД.
"""

from app.ingestion.pipeline import (
    NormalizedItem,
    dedup_items,
    filter_russian,
    normalize_entry,
)
from app.ingestion.rss import parse_feed


def _pipeline(sample_feed):
    entries = parse_feed(sample_feed, source="test")
    normalized = [normalize_entry(e) for e in entries]
    russian = filter_russian(normalized)
    return dedup_items(russian)


def test_english_news_filtered_out(sample_feed):
    russian = filter_russian([normalize_entry(e) for e in parse_feed(sample_feed, "test")])
    urls = {it.url for it in russian}
    assert "https://example.ru/news/2024/01/01/apple/" not in urls


def test_dedup_collapses_same_story(sample_feed):
    result = _pipeline(sample_feed)
    urls = [it.url for it in result]
    # 4 записи в ленте: англоязычная отброшена, два варианта про Газпром схлопнуты
    # в один -> остаётся Газпром + Сбербанк.
    assert len(result) == 2
    assert "https://example.ru/news/2024/01/01/gazprom/" in urls
    assert "https://example.ru/news/2024/01/01/gazprom-copy/" not in urls
    assert "https://example.ru/news/2024/01/02/sber/" in urls


def test_dedup_respects_known_urls():
    items = [
        NormalizedItem("s", "https://a.ru/1", "Заголовок один", "текст", "ru", None),
        NormalizedItem("s", "https://a.ru/2", "Заголовок два", "текст", "ru", None),
    ]
    # url первого уже есть в БД -> остаётся только второй.
    result = dedup_items(items, known_urls={"https://a.ru/1"})
    assert [it.url for it in result] == ["https://a.ru/2"]


def test_dedup_respects_known_titles():
    items = [
        NormalizedItem("s", "https://a.ru/3", "Газпром отчитался", "т", "ru", None),
    ]
    # такой заголовок уже сохранён ранее (нормализованная форма) -> пропускаем.
    result = dedup_items(items, known_titles={"газпром отчитался"})
    assert result == []


def test_dedup_within_batch_first_wins():
    items = [
        NormalizedItem("s", "https://a.ru/4", "Одна история!", "т", "ru", None),
        NormalizedItem("s", "https://a.ru/5", "Одна история.", "т", "ru", None),
    ]
    result = dedup_items(items)
    assert [it.url for it in result] == ["https://a.ru/4"]
