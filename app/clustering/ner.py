"""Извлечение организаций и локаций (NER).

Две реализации одного интерфейса NerExtractor:
- KeywordNerExtractor — детерминированный дефолт без зависимостей: газетир известных
  компаний/городов + эвристики на орг-формы и кавычки. Используется в PoC и тестах.
- NatashaNerExtractor — production-путь на Natasha (ленивая загрузка моделей, чтобы
  импорт модуля и офлайн-тесты не требовали natasha и не ходили в сеть).
"""

from __future__ import annotations

import re

# --- Газетиры дефолтной реализации (заведомо неполные, для PoC/тестов) ---
_COMPANY_GAZETTEER: dict[str, str] = {
    "газпром": "Газпром",
    "роснефть": "Роснефть",
    "лукойл": "Лукойл",
    "новатэк": "Новатэк",
    "сбербанк": "Сбербанк",
    "сбер": "Сбербанк",
    "втб": "ВТБ",
    "тинькофф": "Тинькофф",
    "яндекс": "Яндекс",
    "вконтакте": "ВКонтакте",
    "магнит": "Магнит",
    "озон": "Озон",
    "ozon": "Озон",
    "мтс": "МТС",
    "мегафон": "Мегафон",
    "северсталь": "Северсталь",
    "норникель": "Норникель",
    "ржд": "РЖД",
    "аэрофлот": "Аэрофлот",
}

_LOCATION_GAZETTEER: dict[str, str] = {
    "москв": "Москва",
    "санкт-петербург": "Санкт-Петербург",
    "петербург": "Санкт-Петербург",
    "новосибирск": "Новосибирск",
    "екатеринбург": "Екатеринбург",
    "казан": "Казань",
    "татарстан": "Татарстан",
    "сибир": "Сибирь",
    "урал": "Урал",
    "россии": "Россия",
}

# ООО «X», ПАО "X" и т.п. — захватываем имя в кавычках после орг-формы.
_LEGAL_ORG_RE = re.compile(
    r"\b(?:ООО|ОАО|ПАО|ЗАО|АО|НК|ГК)\s+[«\"„]?([А-ЯЁ][\w\-]+)",
)
# Любое имя в «кавычках-ёлочках».
_QUOTED_ORG_RE = re.compile(r"[«„]([А-ЯЁ][^»“]{1,60})[»“]")


class KeywordNerExtractor:
    """Детерминированный NER на газетирах и простых паттернах."""

    def __init__(
        self,
        companies: dict[str, str] | None = None,
        locations: dict[str, str] | None = None,
    ) -> None:
        self._companies = companies or _COMPANY_GAZETTEER
        self._locations = locations or _LOCATION_GAZETTEER

    def extract(self, text: str) -> tuple[str | None, str | None]:
        return self._company(text), self._location(text)

    def _company(self, text: str) -> str | None:
        low = text.casefold()
        # 1. известные компании по газетиру
        for stem, canon in self._companies.items():
            if stem in low:
                return canon
        # 2. орг-форма + имя
        m = _LEGAL_ORG_RE.search(text)
        if m:
            return m.group(1)
        # 3. имя в ёлочках
        m = _QUOTED_ORG_RE.search(text)
        if m:
            return m.group(1).strip()
        return None

    def _location(self, text: str) -> str | None:
        low = text.casefold()
        for stem, canon in self._locations.items():
            if stem in low:
                return canon
        return None


class NatashaNerExtractor:
    """Production-NER на Natasha. Модели грузятся лениво при первом вызове.

    Корректный пайплайн Natasha: Doc -> segment -> tag_ner, затем сбор span'ов типов
    ORG/LOC (типичная ошибка — вызывать несуществующие хелперы; здесь используется
    официальный API).
    """

    def __init__(self) -> None:
        self._ready = False
        self._segmenter = None
        self._ner_tagger = None

    def _ensure(self) -> None:
        if self._ready:
            return
        from natasha import NewsEmbedding, NewsNERTagger, Segmenter  # ленивый импорт

        self._segmenter = Segmenter()
        self._ner_tagger = NewsNERTagger(NewsEmbedding())
        self._ready = True

    def extract(self, text: str) -> tuple[str | None, str | None]:
        self._ensure()
        from natasha import Doc

        doc = Doc(text)
        doc.segment(self._segmenter)
        doc.tag_ner(self._ner_tagger)

        company: str | None = None
        location: str | None = None
        for span in doc.spans:
            if span.type == "ORG" and company is None:
                company = span.text
            elif span.type == "LOC" and location is None:
                location = span.text
            if company and location:
                break
        return company, location
