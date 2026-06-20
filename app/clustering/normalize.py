"""Нормализация названий компаний к канону.

Убираем организационно-правовые формы (ООО/АО/ПАО/...) и кавычки, схлопываем пробелы,
чтобы «ПАО „Газпром"», «ООО Газпром» и «Газпром» сводились к одному ключу группировки.
"""

from __future__ import annotations

import re

# Орг-правовые формы (в верхнем регистре, для сравнения без учёта регистра).
_LEGAL_FORMS = {
    "ООО", "ОАО", "ПАО", "ЗАО", "АО", "НАО", "ПT",
    "ИП", "ГК", "НК", "ФГУП", "МУП", "ГУП", "КБ", "АКБ",
}
_QUOTES_RE = re.compile(r"[«»\"„“”'`]")
_WS_RE = re.compile(r"\s+")


def normalize_company(raw: str | None) -> str | None:
    """Привести сырое имя организации к каноническому виду.

    Возвращает None, если после очистки ничего осмысленного не осталось.
    """
    if not raw:
        return None

    text = _QUOTES_RE.sub(" ", raw)
    tokens = [t for t in text.split() if t]
    # Выкидываем токены-аббревиатуры орг-форм (с учётом завершающей точки).
    kept = [t for t in tokens if t.upper().strip(".") not in _LEGAL_FORMS]
    cleaned = _WS_RE.sub(" ", " ".join(kept)).strip()
    return cleaned or None


def company_key(name: str | None) -> str | None:
    """Ключ группировки по компании (регистронезависимый)."""
    if not name:
        return None
    return name.casefold()
