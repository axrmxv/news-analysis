# Фаза 0 — Инициализация репозитория и скелет

Полный текст промпта, использованного на этой фазе (источник —
[`prompts-playbook.md`](prompts-playbook.md), раздел «Фаза 0»).

---

```
Ты — senior Python-инженер. Создай скелет репозитория для прототипа сервиса анализа
новостного фона компаний по новостям из домена .ru.

Стек (обязателен по требованиям): Python 3.12, FastAPI, Docker, PostgreSQL.

Сделай:
1. Структуру проекта:
   app/
     api/            # FastAPI роутеры
     core/           # конфиг, настройки (pydantic-settings)
     db/             # модели, сессии, миграции
     ingestion/      # скрейпинг и нормализация
     clustering/     # модуль кластеризации
     sentiment/      # модуль тональности
     services/       # бизнес-логика, агрегация
   tests/
   docker/
2. pyproject.toml (зависимости: fastapi, uvicorn, pydantic-settings, sqlalchemy,
   psycopg[binary], alembic, feedparser, httpx, beautifulsoup4, pytest). NLP-библиотеки
   добавим в соответствующих фазах.
3. app/main.py с минимальным FastAPI-приложением и эндпоинтом /health.
4. app/core/config.py с настройками из переменных окружения (.env.example приложи).
5. .gitignore, README.md (пока только заголовок и раздел «Запуск»).
6. AI-USAGE.md по шаблону: разделы «Инструменты», «Журнал» (запись на фазу:
   Промпт → Что выдал AI → Правки руками и почему → Ограничения AI), «Итоговые
   наблюдения». И каталог docs/prompts/ для хранения полных текстов промптов по фазам.
7. docker-compose.yml с сервисами app и postgres (healthcheck для postgres).
8. Dockerfile (multi-stage, без запуска от root).

Команды запуска и тестов описывай прямо в README (docker compose / pytest), Makefile
не используем.

Код должен запускаться: `docker compose up` поднимает app + postgres, /health отвечает 200.
Используй async-стиль FastAPI. Покажи дерево файлов и ключевые файлы целиком.
```
