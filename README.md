# News Analysis Service

Прототип сервиса анализа **новостного фона компаний** по новостям из домена `.ru`.

Конвейер (целевой): scraper (.ru) → нормализация/дедуп → кластеризация
(компания/локация/отрасль) → тональность (−1..+1) → агрегированный «новостной фон
компании», обёрнутый в FastAPI и Docker.

> Статус: модули ingestion / clustering / sentiment связаны за FastAPI (фаза 5). См.
> план в [`docs/prompts/prompts-playbook.md`](docs/prompts/prompts-playbook.md).

## Стек
Python 3.12 · FastAPI (async) · PostgreSQL · Docker / Compose.

## Структура

```
app/
  api/          # FastAPI роутеры (сейчас: /health)
  core/         # конфиг (pydantic-settings)
  db/           # модели, сессии, миграции   (фаза 2)
  ingestion/    # скрейпинг и нормализация    (фаза 2)
  clustering/   # кластеризация               (фаза 3)
  sentiment/    # тональность                 (фаза 4)
  services/     # бизнес-логика, агрегация    (фаза 5)
tests/
docker/         # вспомогательные файлы сборки (фаза 6)
```

## Запуск

### Через Docker (рекомендуется)

```bash
# 1. (опционально) подготовить переменные окружения
cp .env.example .env

# 2. поднять app + postgres
docker compose up --build
```

Проверка:

```bash
curl http://localhost:8000/health
# {"status":"ok","service":"news-analysis","environment":"development"}
```

Интерактивная OpenAPI-документация: http://localhost:8000/docs

Остановить:

```bash
docker compose down          # остановить
docker compose down -v       # остановить и удалить данные postgres
```

### Локально (без Docker)

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

## REST API

Все эндпоинты задокументированы в OpenAPI (`/docs`). Пайплайн одной новости —
нормализация → NER/отрасль/кластер → тональность → сохранение — оформлен как
переиспользуемый `app.services.process_pending`.

| Метод | Путь | Описание |
|---|---|---|
| `POST` | `/ingest` | Запустить сбор (`{"limit": N}`); возвращает число новых новостей, NER/кластер/тональность считаются в фоне |
| `GET` | `/news` | Список с фильтрами `company`, `date_from`, `date_to`, `min_score`, `sentiment` + пагинация |
| `GET` | `/companies/{name}/background` | Новостной фон: средний score, доля негатива, кластеры, топ негативных |
| `GET` | `/clusters/{id}` | Новости одного кластера |
| `GET` | `/health` | Liveness |

Примеры (сервис поднят через `docker compose up`):

```bash
# запустить сбор и фоновую обработку
curl -X POST localhost:8000/ingest -H 'Content-Type: application/json' -d '{"limit": 20}'

# негативные новости по компании
curl 'localhost:8000/news?company=Газпром&sentiment=negative'

# новостной фон компании
curl localhost:8000/companies/Газпром/background

# новости кластера
curl localhost:8000/clusters/0
```

## Миграции БД (alembic)

URL берётся из переменных окружения (`POSTGRES_*`), в `alembic.ini` секретов нет.

```bash
# применить миграции (нужна поднятая postgres)
alembic upgrade head

# посмотреть SQL без применения (offline, БД не нужна)
alembic upgrade head --sql
```

## Сбор новостей (ingestion)

Оркестратор `app.ingestion.run_ingestion(limit)` собирает новости из публичных RSS-лент
`.ru` (список — в `app/ingestion/sources.py`, переопределяется переменной
`INGESTION_FEEDS`), нормализует, дедуплицирует и сохраняет новые в БД. Сбор этичный:
проверка `robots.txt`, User-Agent, rate-limit, ретраи с backoff. REST-эндпоинт `/ingest`
появится в фазе 5; пока запуск из Python:

```bash
python -c "import asyncio; from app.ingestion import run_ingestion; print(asyncio.run(run_ingestion(limit=20)))"
```

## Кластеризация (clustering)

`app.clustering.cluster_news(items)` заполняет у новостей `company` / `location` /
`industry` / `cluster_id`. Двухуровнево: извлечение атрибутов (NER + словарная отрасль +
нормализация названия компании) → группировка по компании → семантическая кластеризация
дублей одной истории (эмбеддинги + agglomerative по косинусу, порог в конфиге,
`CLUSTER_SIMILARITY_THRESHOLD=0.72`).

Компоненты сменные через конфиг. По умолчанию — детерминированные провайдеры без сети и
torch (`NER_BACKEND=keyword`, `EMBEDDER_BACKEND=hashing`). Production-путь (Natasha +
rubert-tiny2) включается так:

```bash
pip install -e ".[nlp]"            # тяжёлые модели (natasha, sentence-transformers)
export NER_BACKEND=natasha
export EMBEDDER_BACKEND=sentence-transformers
```

## Тональность и фон компании (sentiment)

`app.sentiment` размечает новости и агрегирует «новостной фон»:

- `score_news(items)` / `rank_news(items, descending=False)` — проставляют непрерывный
  `sentiment_score ∈ [-1, 1]` (по договорённости `score = P(pos) − P(neg)`) и метку
  `negative/neutral/positive` (нейтральная полоса `SENTIMENT_NEUTRAL_BAND=0.15`),
  ранжируют от негативных к позитивным (или наоборот).
- `aggregate_company_sentiment(items_by_company)` — по каждой компании: средневзвешенный
  score (вес по свежести, период полураспада `SENTIMENT_HALF_LIFE_DAYS=7`), доля
  негатива, топ-N самых негативных новостей.

Провайдер сменный. По умолчанию — лексиконный (детерминированный, офлайн,
`SENTIMENT_BACKEND=lexicon`). Production-путь на Dostoevsky:

```bash
pip install -e ".[nlp]"
python -m dostoevsky download fasttext-social-network-model
export SENTIMENT_BACKEND=dostoevsky
```

## Тесты

```bash
pip install -e ".[dev]"
pytest
```

Тесты офлайновые (без сети и без БД), запускаются и без поднятого Docker.

---

Журнал использования AI — [`AI-USAGE.md`](AI-USAGE.md).
