# Фаза 2 — Модель данных и сбор новостей

Полный текст промпта, использованного на этой фазе (источник —
[`prompts-playbook.md`](prompts-playbook.md), раздел «Фаза 2»).

---

```
Реализуй слой данных и ingestion.

1. SQLAlchemy-модель NewsItem (+ alembic-миграция):
   id, source, url (unique), published_at, title, raw_text, language,
   company (nullable), location (nullable), industry (nullable),
   sentiment_label (nullable), sentiment_score (nullable, float -1..1),
   cluster_id (nullable), created_at. Индексы по company, published_at, cluster_id.

2. Модуль app/ingestion:
   - RSS-сборщик на feedparser для нескольких .ru новостных источников (вынеси список
     лент в конфиг). Для полного текста — аккуратный парсинг HTML через httpx +
     beautifulsoup4.
   - Соблюдай этику и закон: проверяй robots.txt, ставь User-Agent, делай rate-limit и
     ретраи с backoff, используй только публично доступные ленты/страницы. Не обходи
     никакие ограничения доступа.
   - Нормализация: чистка HTML, дедупликация по url и по нормализованному заголовку,
     определение языка, фильтр только русскоязычных новостей.
   - Идемпотентность: повторный запуск не плодит дубли (upsert по url).

3. Функция-оркестратор run_ingestion(limit) -> сохраняет новые NewsItem в БД.

4. Тесты на нормализацию и дедуп на офлайн-фикстурах (сохрани пару RSS/HTML-сэмплов в
   tests/fixtures, не ходи в сеть в тестах).

Покажи модели, ingestion-модуль и тесты целиком.
```
