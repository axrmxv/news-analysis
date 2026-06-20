"""LLM-агент диагностики и безопасного восстановления транзакций PostgreSQL.

Часть 3 задания. Обёртка ловит ошибки psycopg/SQLAlchemy, собирает контекст
(SQLSTATE, текст, SQL, уровень изоляции, состояние транзакции), строит запрос к LLM по
промпту из docs/agent_prompt.md и применяет безопасную политику ретраев.

ГЛАВНЫЙ ПРИНЦИП БЕЗОПАСНОСТИ: решение о действии принимает детерминированный код
(`classify`) с жёсткими guardrail'ами, а LLM лишь обогащает ТЕКСТ диагноза
(root_cause / human_recommendation / suggested_sql). Даже если модель предложит «retry»
для ошибки данных или деструктивный SQL — код это проигнорирует. Так автономия агента
ограничена тем, что заведомо безопасно: ретрай 40001/40P01 и rollback к savepoint 25P02.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Protocol, TypeVar, runtime_checkable

logger = logging.getLogger(__name__)

T = TypeVar("T")

# --- Множества SQLSTATE по категориям (guardrail) ---
TRANSIENT_CODES = frozenset({"40001", "40P01"})  # serialization_failure, deadlock
FAILED_TX_CODES = frozenset({"25P02"})  # in_failed_sql_transaction
RESOURCE_CODES = frozenset({"55P03", "57014"})  # lock_not_available, statement_timeout

DEFAULT_MAX_ATTEMPTS = 3

# Человекочитаемые описания известных кодов.
_CODE_NAMES = {
    "40001": "serialization_failure (конфликт сериализации)",
    "40P01": "deadlock_detected (взаимная блокировка)",
    "25P02": "in_failed_sql_transaction (транзакция в состоянии ошибки)",
    "23505": "unique_violation (нарушение уникальности)",
    "23503": "foreign_key_violation (нарушение внешнего ключа)",
    "23502": "not_null_violation (NULL в NOT NULL колонке)",
    "23514": "check_violation (нарушение CHECK-ограничения)",
    "55P03": "lock_not_available (блокировка недоступна)",
    "57014": "statement_timeout (превышен таймаут запроса)",
}

# Канонический системный промпт (дубль docs/agent_prompt.md — образ Docker не включает docs/).
SYSTEM_PROMPT = """\
Роль: ты — ассистент по восстановлению транзакций PostgreSQL. Твоя задача —
по контексту ошибки определить первопричину, классифицировать её и предложить (а для
безопасных случаев — выполнить) исправление. Ты работаешь в продакшене, поэтому
безопасность важнее автономности.

Тебе на вход подаются: SQLSTATE и текст ошибки; SQL-запрос(ы) и порядок их выполнения;
уровень изоляции и состояние транзакции (active / failed / idle-in-transaction);
по возможности DDL задействованных таблиц и ограничений, релевантные логи.

Классифицируй ошибку (40001/40P01 — временные/повторяемые; 55P03/57014 —
ресурсные/таймауты; 25P02 — нужен rollback к savepoint; класс 23 — ошибки данных, ретрай
не поможет; 53xxx — нехватка ресурсов; idle-in-transaction — незакрытая транзакция),
сформулируй первопричину и предложи исправление.

Жёсткие ограничения: НИКОГДА не выполняй автоматически деструктивные операции (DROP,
TRUNCATE, DELETE/UPDATE без WHERE, ALTER, изменение прав) — только предлагай. Автоматически
допускается ТОЛЬКО ретрай для 40001/40P01 и rollback для 25P02, в рамках savepoint, с
лимитом попыток и логированием. Действия идемпотентны. Если контекста мало — не действуй,
задай уточняющий вопрос.

Отвечай ТОЛЬКО строгим JSON по схеме:
{"sqlstate","category","root_cause","auto_action","retry_policy","human_recommendation",
"suggested_sql","requires_confirmation"}.
"""


@dataclass
class ErrorContext:
    """Контекст ошибки транзакции, собираемый из исключения и окружения."""

    sqlstate: str | None
    message: str
    sql: str | None = None
    isolation_level: str | None = None
    tx_state: str | None = None
    table_ddl: str | None = None
    logs: str | None = None


@dataclass(frozen=True)
class Diagnosis:
    """Диагноз ошибки. Поля строго соответствуют JSON-схеме из промпта."""

    sqlstate: str | None
    category: str  # transient | data | resource | state | unknown
    root_cause: str
    auto_action: str  # retry | rollback_to_savepoint | none
    retry_policy: dict | None
    human_recommendation: str
    suggested_sql: str | None
    requires_confirmation: bool

    def to_dict(self) -> dict:
        return {
            "sqlstate": self.sqlstate,
            "category": self.category,
            "root_cause": self.root_cause,
            "auto_action": self.auto_action,
            "retry_policy": self.retry_policy,
            "human_recommendation": self.human_recommendation,
            "suggested_sql": self.suggested_sql,
            "requires_confirmation": self.requires_confirmation,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


@runtime_checkable
class LLMClient(Protocol):
    """Клиент LLM. complete(system, user) -> строка с JSON-ответом."""

    def complete(self, system: str, user: str) -> str: ...


# ----------------------------------------------------------------------------
# Извлечение контекста
# ----------------------------------------------------------------------------
def _sqlstate_of(exc: BaseException) -> str | None:
    """Достать SQLSTATE из ошибки psycopg/SQLAlchemy (рекурсивно через .orig)."""
    for attr in ("sqlstate", "pgcode"):
        value = getattr(exc, attr, None)
        if value:
            return str(value)
    orig = getattr(exc, "orig", None)
    if orig is not None and orig is not exc:
        return _sqlstate_of(orig)
    return None


def extract_context(
    exc: BaseException,
    *,
    sql: str | None = None,
    isolation_level: str | None = None,
    tx_state: str | None = None,
    table_ddl: str | None = None,
    logs: str | None = None,
) -> ErrorContext:
    """Собрать ErrorContext из исключения и (опционально) окружения."""
    return ErrorContext(
        sqlstate=_sqlstate_of(exc),
        message=str(exc),
        sql=sql,
        isolation_level=isolation_level,
        tx_state=tx_state,
        table_ddl=table_ddl,
        logs=logs,
    )


# ----------------------------------------------------------------------------
# Детерминированная классификация (guardrail — источник истины о действии)
# ----------------------------------------------------------------------------
def _suggested_sql_for_data(code: str) -> str | None:
    if code == "23505":
        return "-- рассмотрите INSERT ... ON CONFLICT (...) DO UPDATE/NOTHING вместо INSERT"
    if code == "23503":
        return "-- проверьте наличие родительской строки перед вставкой/обновлением"
    return None


def classify(context: ErrorContext) -> Diagnosis:
    """Детерминированно классифицировать ошибку и выбрать безопасное действие."""
    code = (context.sqlstate or "").upper()
    name = _CODE_NAMES.get(code, code or "неизвестно")
    tx_state = (context.tx_state or "").lower()

    if code in TRANSIENT_CODES:
        return Diagnosis(
            sqlstate=code,
            category="transient",
            root_cause=f"Временная ошибка конкуренции: {name}.",
            auto_action="retry",
            retry_policy={"max_attempts": DEFAULT_MAX_ATTEMPTS, "backoff": "exponential+jitter"},
            human_recommendation=(
                "Повторить транзакцию с backoff+jitter. Для дедлоков — унифицировать "
                "порядок блокировок и сократить длительность транзакции."
            ),
            suggested_sql=None,
            requires_confirmation=False,
        )

    if code in FAILED_TX_CODES:
        return Diagnosis(
            sqlstate=code,
            category="state",
            root_cause=f"{name}: предыдущая команда в транзакции упала, транзакция отравлена.",
            auto_action="rollback_to_savepoint",
            retry_policy=None,
            human_recommendation=(
                "Выполнить ROLLBACK TO SAVEPOINT и повторить корректный шаг; оборачивать "
                "рискованные шаги в savepoint'ы."
            ),
            suggested_sql=None,
            requires_confirmation=False,
        )

    if code.startswith("23"):
        return Diagnosis(
            sqlstate=code,
            category="data",
            root_cause=f"Нарушение целостности данных: {name}. Ретрай не поможет.",
            auto_action="none",
            retry_policy=None,
            human_recommendation=(
                "Исправить данные/запрос (для 23505 — upsert; для 23503 — проверить FK; "
                "для 23502 — заполнить NOT NULL поле). Только рекомендация, ждать человека."
            ),
            suggested_sql=_suggested_sql_for_data(code),
            requires_confirmation=True,
        )

    if code in RESOURCE_CODES or code.startswith("53"):
        return Diagnosis(
            sqlstate=code,
            category="resource",
            root_cause=f"Ресурсная проблема/таймаут: {name}.",
            auto_action="none",
            retry_policy=None,
            human_recommendation=(
                "Оптимизировать запрос/добавить индексы, увеличить таймаут/лимиты ресурсов "
                "или снизить конкуренцию. Только рекомендация."
            ),
            suggested_sql=None,
            requires_confirmation=True,
        )

    if "idle" in tx_state:
        return Diagnosis(
            sqlstate=code or None,
            category="state",
            root_cause="Незакрытая транзакция (idle in transaction) удерживает ресурсы.",
            auto_action="none",
            retry_policy=None,
            human_recommendation="Закрыть транзакцию (COMMIT/ROLLBACK); проверить утечки сессий.",
            suggested_sql=None,
            requires_confirmation=True,
        )

    return Diagnosis(
        sqlstate=code or None,
        category="unknown",
        root_cause=f"Не удалось однозначно классифицировать ошибку ({name}).",
        auto_action="none",
        retry_policy=None,
        human_recommendation="Недостаточно контекста — требуется ручная диагностика.",
        suggested_sql=None,
        requires_confirmation=True,
    )


# ----------------------------------------------------------------------------
# Доктор: запрос к LLM (текст) + безопасная политика ретраев (действия)
# ----------------------------------------------------------------------------
class TransactionDoctor:
    """Диагностирует ошибки транзакций и безопасно их ретраит."""

    def __init__(
        self,
        *,
        llm_client: LLMClient | None = None,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        base_delay: float = 0.1,
        max_delay: float = 2.0,
        jitter: float = 0.05,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self.llm_client = llm_client
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.jitter = jitter
        self._sleep = sleep
        self._rng = rng or random.Random()

    def prepare_request(self, context: ErrorContext) -> dict:
        """Сформировать запрос к LLM по промпту агента (для текстового диагноза)."""
        user = json.dumps(
            {
                "sqlstate": context.sqlstate,
                "error": context.message,
                "sql": context.sql,
                "isolation_level": context.isolation_level,
                "tx_state": context.tx_state,
                "table_ddl": context.table_ddl,
                "logs": context.logs,
            },
            ensure_ascii=False,
            indent=2,
        )
        return {"system": SYSTEM_PROMPT, "user": user}

    def diagnose(self, context: ErrorContext) -> Diagnosis:
        """Диагноз = детерминированная классификация + (опц.) текстовое обогащение LLM.

        От LLM берём ТОЛЬКО повествовательные поля. Действие/категорию/флаг подтверждения
        определяет код — модель не может эскалировать до небезопасного действия.
        """
        diagnosis = classify(context)

        if self.llm_client is not None:
            try:
                raw = self.llm_client.complete(**self.prepare_request(context))
                data = json.loads(raw)
                diagnosis = replace(
                    diagnosis,
                    root_cause=str(data.get("root_cause") or diagnosis.root_cause),
                    human_recommendation=str(
                        data.get("human_recommendation") or diagnosis.human_recommendation
                    ),
                    suggested_sql=data.get("suggested_sql", diagnosis.suggested_sql),
                )
            except Exception:  # noqa: BLE001 - сбой LLM не должен влиять на безопасность
                logger.exception("LLM enrichment failed; using deterministic diagnosis")

        return diagnosis

    def _delay(self, attempt: int) -> float:
        base = min(self.max_delay, self.base_delay * (2 ** (attempt - 1)))
        return base + self._rng.uniform(0.0, self.jitter)

    async def run_with_retry(
        self,
        operation: Callable[[], Awaitable[T]],
        *,
        context_overrides: dict | None = None,
        savepoint_rollback: Callable[[], Awaitable[None]] | None = None,
        on_diagnosis: Callable[[Diagnosis], None] | None = None,
    ) -> T:
        """Выполнить operation с безопасным авто-восстановлением.

        Авто-ретрай — только для transient (retry) и failed-tx (rollback_to_savepoint),
        с лимитом попыток и backoff+jitter. Прочее (данные/ресурсы/неизвестное)
        пробрасывается наружу для решения человеком.
        """
        attempt = 0
        while True:
            attempt += 1
            try:
                return await operation()
            except Exception as exc:  # noqa: BLE001 - классифицируем и решаем по guardrail
                context = extract_context(exc, **(context_overrides or {}))
                diagnosis = self.diagnose(context)
                if on_diagnosis is not None:
                    on_diagnosis(diagnosis)

                retryable = diagnosis.auto_action in ("retry", "rollback_to_savepoint")
                logger.warning(
                    "tx error: attempt=%d sqlstate=%s category=%s action=%s",
                    attempt,
                    diagnosis.sqlstate,
                    diagnosis.category,
                    diagnosis.auto_action,
                )

                if not retryable or attempt >= self.max_attempts:
                    logger.info(
                        "не ретраим: action=%s attempt=%d/%d",
                        diagnosis.auto_action,
                        attempt,
                        self.max_attempts,
                    )
                    raise

                if diagnosis.auto_action == "rollback_to_savepoint" and savepoint_rollback:
                    logger.info("rollback to savepoint перед повтором")
                    await savepoint_rollback()

                delay = self._delay(attempt)
                logger.info("повтор через %.3fs (попытка %d)", delay, attempt + 1)
                await self._sleep(delay)


class AnthropicLLMClient:
    """Production-клиент к Anthropic API (ленивый импорт SDK)."""

    def __init__(self, model: str = "claude-sonnet-4-6", max_tokens: int = 1024) -> None:
        from anthropic import Anthropic  # ленивый импорт

        self._client = Anthropic()
        self._model = model
        self._max_tokens = max_tokens

    def complete(self, system: str, user: str) -> str:
        message = self._client.messages.create(
            model=self._model,
            max_tokens=self._max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(
            block.text for block in message.content if getattr(block, "type", None) == "text"
        )
