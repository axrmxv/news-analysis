"""Тесты извлечения основного текста статьи из HTML (офлайн)."""

from app.ingestion.pipeline import extract_main_text


def test_extract_main_text_keeps_article_body(sample_article):
    text = extract_main_text(sample_article)
    assert "росте чистой прибыли" in text
    assert "экспортных поставок" in text


def test_extract_main_text_drops_boilerplate(sample_article):
    text = extract_main_text(sample_article)
    # навигация, реклама, скрипты и подвал не должны попасть в текст
    assert "Главная" not in text
    assert "Реклама" not in text
    assert "track(" not in text
    assert "Все права защищены" not in text
