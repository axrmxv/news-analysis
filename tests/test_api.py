"""End-to-end тесты REST-слоя на офлайн-БД (aiosqlite, без сети).

Проверяем всю цепочку: /ingest -> фоновая обработка (NER/кластер/тональность) ->
/news, /clusters/{id}, /companies/{name}/background, /health.

ingestion подменяется фейком, который засевает «сырые» новости в тестовую БД и
возвращает их число — так эндпоинт /ingest тестируется без выхода в сеть.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.api.deps import get_ingestion_runner, get_session, get_session_factory
from app.db.base import Base
from app.db.models import NewsItem
from app.main import create_app

NOW = datetime(2024, 6, 1, tzinfo=timezone.utc)

# «Сырые» новости (id заданы явно — sqlite не автоинкрементит BIGINT PK).
SEED = [
    dict(id=1, source="t", url="https://e.ru/1",
         title="Газпром понёс убытки из-за аварии на газопроводе"),
    dict(id=2, source="t", url="https://e.ru/2",
         title="Газпром получил убытки из-за аварии на газопроводе"),
    dict(id=3, source="t", url="https://e.ru/3",
         title="Газпром показал рост прибыли и выгодный контракт"),
    dict(id=4, source="t", url="https://e.ru/4",
         title="Сбербанк показал рост прибыли"),
    dict(id=5, source="t", url="https://e.ru/5",
         title="Минфин уточнил параметры бюджета"),
]


@pytest_asyncio.fixture
async def client():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # Встроенный lower() в SQLite не понимает кириллицу; на Postgres это работает
    # из коробки. Регистрируем Unicode-aware lower() только для теста.
    @event.listens_for(engine.sync_engine, "connect")
    def _register_unicode_lower(dbapi_conn, _record):  # noqa: ANN001
        dbapi_conn.create_function("lower", 1, lambda s: s.lower() if s else s)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    TestSession = async_sessionmaker(engine, expire_on_commit=False)

    async def fake_runner(*, limit: int = 50) -> int:
        async with TestSession() as session:
            for row in SEED[:limit]:
                session.add(
                    NewsItem(
                        raw_text="",
                        language="ru",
                        published_at=NOW,
                        **row,
                    )
                )
            await session.commit()
        return len(SEED[:limit])

    async def override_session():
        async with TestSession() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_session_factory] = lambda: TestSession
    app.dependency_overrides[get_ingestion_runner] = lambda: fake_runner

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    await engine.dispose()


async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_ingest_then_full_chain(client):
    # 1. ingest: быстрый ответ + фоновая обработка отрабатывает в рамках ASGI-цикла
    resp = await client.post("/ingest", json={"limit": 50})
    assert resp.status_code == 202
    assert resp.json()["new_items"] == 5

    # 2. новости размечены (тональность + компания + кластер)
    resp = await client.get("/news")
    body = resp.json()
    assert body["total"] == 5
    assert all(it["sentiment_label"] is not None for it in body["items"])
    gazprom = [it for it in body["items"] if it["company"] == "Газпром"]
    assert len(gazprom) == 3


async def test_news_filters(client):
    await client.post("/ingest", json={"limit": 50})

    # фильтр по компании
    resp = await client.get("/news", params={"company": "газпром"})  # без учёта регистра
    assert resp.json()["total"] == 3

    # фильтр по тональности
    resp = await client.get("/news", params={"sentiment": "negative"})
    neg = resp.json()["items"]
    assert len(neg) == 2
    assert all(it["sentiment_score"] < 0 for it in neg)

    # некорректная метка -> 422
    resp = await client.get("/news", params={"sentiment": "bad"})
    assert resp.status_code == 422


async def test_company_background(client):
    await client.post("/ingest", json={"limit": 50})

    resp = await client.get("/companies/Газпром/background")
    assert resp.status_code == 200
    bg = resp.json()
    assert bg["company"] == "Газпром"
    assert bg["count"] == 3
    assert abs(bg["negative_share"] - 2 / 3) < 1e-9
    # два кластера: дубль про аварию (size 2) и про прибыль (size 1)
    sizes = sorted(c["size"] for c in bg["clusters"])
    assert sizes == [1, 2]
    assert len(bg["top_negative"]) >= 2

    # неизвестная компания -> 404
    resp = await client.get("/companies/Несуществующая/background")
    assert resp.status_code == 404


async def test_cluster_endpoint(client):
    await client.post("/ingest", json={"limit": 50})

    # берём кластер одной из негативных новостей про Газпром (дубль -> size 2)
    neg = (await client.get("/news", params={"sentiment": "negative"})).json()["items"]
    cluster_id = neg[0]["cluster_id"]

    resp = await client.get(f"/clusters/{cluster_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 2
    assert all(it["cluster_id"] == cluster_id for it in data["items"])

    # несуществующий кластер -> 404
    resp = await client.get("/clusters/99999")
    assert resp.status_code == 404
