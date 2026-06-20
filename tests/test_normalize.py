"""Тесты нормализации текста и определения языка (офлайн)."""

from app.ingestion.normalize import (
    collapse_whitespace,
    detect_language,
    is_russian,
    normalize_title,
    strip_html,
)


def test_strip_html_removes_tags():
    assert strip_html("<p>Привет, <b>мир</b>!</p>") == "Привет, мир !"


def test_collapse_whitespace():
    assert collapse_whitespace("  а\n\n б\t в  ") == "а б в"


def test_detect_language_russian():
    assert detect_language("Компания отчиталась о росте прибыли") == "ru"
    assert is_russian("Сбербанк запустил новый сервис")


def test_detect_language_english():
    assert detect_language("Apple releases a new iPhone model") == "en"
    assert not is_russian("Apple releases a new iPhone model")


def test_detect_language_ukrainian_specific_letters():
    # Украинские спецбуквы не должны классифицироваться как русский.
    assert detect_language("Підприємство збільшило прибуток") == "uk"


def test_detect_language_empty():
    assert detect_language("12345 !!! ???") == "unknown"


def test_normalize_title_canonicalizes_punctuation_and_case():
    a = normalize_title("Компания «Газпром» отчиталась о росте прибыли")
    b = normalize_title("Компания Газпром отчиталась о росте прибыли.")
    assert a == b
    assert a == "компания газпром отчиталась о росте прибыли"
