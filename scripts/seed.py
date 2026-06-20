"""Загрузка демо-данных и их обработка.

Вставляет небольшой офлайн-набор новостей (без обращения к сети) и прогоняет сквозной
пайплайн обработки (NER/кластер/тональность), чтобы эндпоинты сразу отдавали
осмысленный «новостной фон». Идемпотентно: уже существующие по url новости пропускаются.

Запуск:
    python -m scripts.seed
    (в Docker) docker compose exec app python -m scripts.seed
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db.models import NewsItem
from app.db.session import AsyncSessionLocal
from app.services.processing import process_pending

_NOW = datetime.now(timezone.utc)

# Демо-новости: несколько компаний, дубль одной истории, разная тональность.
DEMO: list[dict] = [
    # Два почти идентичных перепечатанных сообщения одной истории (как реальные
    # перепечатки новостной ленты) -> должны попасть в один кластер. Тела намеренно
    # совпадают: лексический дефолт-эмбеддер склеивает дубли по высокому пересечению
    # слов (семантическая модель из [nlp] склеивала бы и более свободные перефразы).
    {
        "url": "https://demo.ru/gazprom-loss-1",
        "title": "Газпром понёс убытки из-за аварии на газопроводе",
        "raw_text": "Компания сообщила об убытках после аварии на магистральном газопроводе.",
        "days_ago": 1,
    },
    {
        "url": "https://demo.ru/gazprom-loss-2",
        "title": "Газпром получил убытки из-за аварии на газопроводе",
        "raw_text": "Компания сообщила об убытках после аварии на магистральном газопроводе.",
        "days_ago": 1,
    },
    {
        "url": "https://demo.ru/gazprom-profit",
        "title": "Газпром показал рост прибыли и выгодный контракт",
        "raw_text": "Компания отчиталась о росте прибыли и заключила выгодный экспортный контракт.",
        "days_ago": 3,
    },
    {
        "url": "https://demo.ru/sber-profit",
        "title": "Сбербанк показал рост прибыли",
        "raw_text": "Банк сообщил о росте прибыли по итогам квартала.",
        "days_ago": 2,
    },
    {
        "url": "https://demo.ru/sber-fine",
        "title": "Сбербанк получил штраф и иск от регулятора",
        "raw_text": "Регулятор наложил штраф; подан иск из-за нарушения требований.",
        "days_ago": 5,
    },
    {
        "url": "https://demo.ru/yandex-launch",
        "title": "Яндекс запустил успешный цифровой сервис",
        "raw_text": "Компания представила новый цифровой сервис и нарастила прибыль.",
        "days_ago": 4,
    },
    {
        "url": "https://demo.ru/minfin-budget",
        "title": "Минфин уточнил параметры бюджета",
        "raw_text": "Ведомство уточнило параметры федерального бюджета на следующий год.",
        "days_ago": 6,
    },
]


async def main() -> None:
    async with AsyncSessionLocal() as session:
        existing = set((await session.execute(select(NewsItem.url))).scalars())

        added = 0
        for row in DEMO:
            if row["url"] in existing:
                continue
            session.add(
                NewsItem(
                    source="demo",
                    url=row["url"],
                    title=row["title"],
                    raw_text=row["raw_text"],
                    language="ru",
                    published_at=_NOW - timedelta(days=row["days_ago"]),
                )
            )
            added += 1
        await session.commit()

        processed = await process_pending(session)

    print(f"seed: добавлено новостей={added}, обработано={processed}")


if __name__ == "__main__":
    asyncio.run(main())
