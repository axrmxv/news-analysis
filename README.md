# News Analysis Service

Прототип сервиса анализа **новостного фона компаний** по новостям из домена `.ru`.

Конвейер (целевой): scraper (.ru) → нормализация/дедуп → кластеризация
(компания/локация/отрасль) → тональность (−1..+1) → агрегированный «новостной фон
компании», обёрнутый в FastAPI и Docker.

> Статус: сквозной прототип работает в Docker — `docker compose up` поднимает app +
> postgres, миграции применяются автоматически, демо-данные загружаются (фаза 6). См.
> план в [`docs/prompts/prompts-playbook.md`](docs/prompts/prompts-playbook.md).

## Стек
Python 3.12 · FastAPI (async) · PostgreSQL · Docker / Compose.

## Структура

```
app/
  api/          # FastAPI роутеры и схемы
  core/         # конфиг (pydantic-settings), логирование
  db/           # модели, сессии
  ingestion/    # скрейпинг и нормализация
  clustering/   # кластеризация (company/location/industry + дедуп)
  sentiment/    # тональность и агрегация фона компании
  services/     # сквозной пайплайн (process_pending) и запросы
alembic/        # миграции БД
scripts/        # seed демо-данных
docker/         # entrypoint (авто-миграции + опц. seed)
tests/          # офлайн-тесты (без сети и без БД)
.github/        # CI (ruff + pytest + docker build)
Makefile        # команды эксплуатации/разработки
```

## Запуск

### Через Docker (рекомендуется)

С чистого клона:

```bash
# 1. (опционально) подготовить переменные окружения
cp .env.example .env

# 2. поднять app + postgres (миграции применяются автоматически в entrypoint)
docker compose up --build

# 2-альтернатива: поднять и сразу загрузить демо-данные
AUTO_SEED=true docker compose up --build      # или: make demo
```

Проверка:

```bash
curl http://localhost:8000/health
# {"status":"ok","service":"news-analysis","environment":"development"}
```

Если поднимали без `AUTO_SEED`, загрузить демо-данные отдельно:

```bash
docker compose exec app python -m scripts.seed     # или: make seed
```

Интерактивная OpenAPI-документация: http://localhost:8000/docs

Остановить:

```bash
docker compose down          # остановить (данные сохраняются)
docker compose down -v       # остановить и удалить данные postgres
```

### Команды (Makefile)

Обёртки над `docker compose` / `pytest` / `ruff`. На Windows запускать из Git Bash или
WSL; без `make` используйте команды из колонки справа.

| Команда | Эквивалент |
|---|---|
| `make up` | `docker compose up --build -d` |
| `make demo` | `AUTO_SEED=true docker compose up --build -d` |
| `make seed` | `docker compose exec app python -m scripts.seed` |
| `make migrate` | `docker compose exec app alembic upgrade head` |
| `make down` | `docker compose down` |
| `make clean` | `docker compose down -v` |
| `make logs` | `docker compose logs -f app` |
| `make test` | `pytest` |
| `make lint` | `ruff check app tests scripts` |
| `make run` | `uvicorn app.main:app --reload` |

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
проверка `robots.txt`, User-Agent, rate-limit, ретраи с backoff. Запускается через
REST (`POST /ingest`) или напрямую из Python:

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

## LLM-агент починки транзакций PostgreSQL (Часть 3)

`app/db/transaction_doctor.py` ловит ошибки psycopg/SQLAlchemy, собирает контекст
(SQLSTATE, текст, SQL, уровень изоляции, состояние транзакции) и формирует запрос к LLM
по промпту из [`docs/agent_prompt.md`](docs/agent_prompt.md). Безопасность: **действие
решает детерминированный код** (`classify`) с guardrail'ами, LLM лишь обогащает текст
диагноза — модель не может эскалировать до ретрая ошибки данных или деструктивного SQL.
Авто-действия ограничены retry (40001/40P01) и rollback к savepoint (25P02).

Production-клиент к Anthropic — опциональный extra: `pip install -e ".[agent]"`.
Тесты используют моки (реальные классы `psycopg.errors`), БД и сеть не нужны.

## Тесты

```bash
pip install -e ".[dev]"
pytest
```

Тесты офлайновые (без сети и без БД), запускаются и без поднятого Docker.

---

Журнал использования AI — [`AI-USAGE.md`](AI-USAGE.md).
