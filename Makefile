# Makefile — обёртки над docker compose / pytest / ruff.
# На Windows запускать из Git Bash или WSL (нужна утилита make).
# Все команды продублированы в README на случай отсутствия make.

COMPOSE ?= docker compose

.DEFAULT_GOAL := help
.PHONY: help up down logs ps build migrate seed demo run test lint fmt clean

help: ## Показать список команд
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

# --- Docker / эксплуатация ---
up: ## Поднять app + postgres (миграции применяются автоматически в entrypoint)
	$(COMPOSE) up --build -d

down: ## Остановить сервисы (данные сохраняются)
	$(COMPOSE) down

logs: ## Логи приложения
	$(COMPOSE) logs -f app

ps: ## Статус сервисов
	$(COMPOSE) ps

build: ## Собрать образ
	$(COMPOSE) build

migrate: ## Применить миграции вручную в работающем контейнере
	$(COMPOSE) exec app alembic upgrade head

seed: ## Загрузить демо-данные в работающий контейнер
	$(COMPOSE) exec app python -m scripts.seed

demo: ## Поднять всё и загрузить демо-данные (up + seed)
	AUTO_SEED=true $(COMPOSE) up --build -d
	@echo "Демо поднято. Проверьте: curl http://localhost:8000/health"

clean: ## Остановить сервисы и удалить данные postgres
	$(COMPOSE) down -v

# --- Локальная разработка ---
run: ## Запустить локально (uvicorn --reload), нужна локальная postgres
	uvicorn app.main:app --reload

test: ## Прогнать тесты (офлайн, без сети и БД)
	pytest

lint: ## Проверка ruff
	ruff check app tests scripts

fmt: ## Автоформат/исправления ruff
	ruff check --fix app tests scripts
