# syntax=docker/dockerfile:1

# ---------- Stage 1: builder ----------
# Ставим зависимости в изолированный venv, чтобы итоговый образ был чистым.
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Создаём venv в /opt/venv и кладём туда зависимости.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Сначала только метаданные проекта — для кэширования слоя зависимостей.
COPY pyproject.toml ./
COPY app ./app
COPY README.md ./README.md

RUN pip install --upgrade pip && pip install .

# ---------- Stage 2: runtime ----------
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

# Непривилегированный пользователь — не запускаем контейнер от root.
RUN groupadd --system app && useradd --system --gid app --no-create-home appuser

WORKDIR /app

# Переносим готовый venv и код из builder-стейджа.
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app/app /app/app

USER appuser

EXPOSE 8000

# HEALTHCHECK через сам /health (python-only, без curl в slim-образе).
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
