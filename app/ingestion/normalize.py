"""Чистка текста, определение языка и ключи дедупликации.

Все функции чистые и детерминированные — их легко тестировать офлайн.

Определение языка реализовано эвристикой по доле кириллицы (без сетевых/тяжёлых
зависимостей). Для PoC этого достаточно: новости из .ru-лент почти всегда на русском,
а задача фильтра — отсечь явно нерусские (англоязычные вставки, украиноязычные ленты).
В production — fasttext lid.176 или аналогичный langid-классификатор.
"""

from __future__ import annotations

import re
import unicodedata

from bs4 import BeautifulSoup

_WS_RE = re.compile(r"\s+")
# Спецбуквы, характерные для украинского/белорусского — отделяем от русского.
_UK_SPECIFIC = set("іїєґІЇЄҐ")
_RU_EXTRA = {"ё", "ъ", "ы", "э"}


def strip_html(value: str) -> str:
    """Убрать HTML-теги и схлопнуть пробелы; вернуть голый текст."""
    if not value:
        return ""
    text = BeautifulSoup(value, "html.parser").get_text(separator=" ")
    return collapse_whitespace(text)


def collapse_whitespace(value: str) -> str:
    """Схлопнуть любые последовательности пробелов/переводов строк в один пробел."""
    return _WS_RE.sub(" ", value or "").strip()


def detect_language(text: str) -> str:
    """Грубое определение языка: 'ru', 'uk', 'en' или 'unknown'.

    Эвристика по доле кириллических/латинских букв среди всех буквенных символов.
    """
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "unknown"

    if any(c in _UK_SPECIFIC for c in text):
        return "uk"

    cyrillic = sum(1 for c in letters if _is_cyrillic(c))
    latin = sum(1 for c in letters if _is_latin(c))
    total = len(letters)

    if cyrillic / total >= 0.5:
        return "ru"
    if latin / total >= 0.5:
        return "en"
    return "unknown"


def is_russian(text: str) -> bool:
    return detect_language(text) == "ru"


def normalize_title(title: str) -> str:
    """Канонический ключ заголовка для дедупа.

    Нижний регистр, убраны HTML и пунктуация, схлопнуты пробелы. Две формулировки
    одной новости с разной пунктуацией/регистром дают одинаковый ключ.
    """
    text = strip_html(title).lower()
    # Оставляем только буквы/цифры/пробелы (пунктуация и кавычки не влияют на ключ).
    cleaned = "".join(
        ch if (ch.isalnum() or ch.isspace()) else " "
        for ch in text
    )
    return collapse_whitespace(cleaned)


def _is_cyrillic(ch: str) -> bool:
    try:
        return "CYRILLIC" in unicodedata.name(ch)
    except ValueError:
        return False


def _is_latin(ch: str) -> bool:
    try:
        return "LATIN" in unicodedata.name(ch)
    except ValueError:
        return False
