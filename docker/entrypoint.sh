#!/usr/bin/env sh
# Entrypoint контейнера app: применяем миграции, затем запускаем переданную команду.
set -e

echo "[entrypoint] applying database migrations (alembic upgrade head)..."
alembic upgrade head

# AUTO_SEED=true — загрузить демо-данные при старте (удобно для демонстрации).
if [ "${AUTO_SEED:-false}" = "true" ]; then
    echo "[entrypoint] seeding demo data..."
    python -m scripts.seed || echo "[entrypoint] seed skipped/failed (continuing)"
fi

echo "[entrypoint] starting: $*"
exec "$@"
