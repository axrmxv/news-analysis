"""Тесты LLM-агента починки транзакций на симулированных ошибках (моки, без реальной БД).

Симулируем ошибки psycopg по SQLSTATE через psycopg.errors.lookup — настоящие классы
исключений, но без подключения к БД.
"""

from __future__ import annotations

import psycopg

from app.db.transaction_doctor import (
    Diagnosis,
    ErrorContext,
    TransactionDoctor,
    classify,
    extract_context,
)


def pg_error(sqlstate: str, message: str = "boom") -> psycopg.Error:
    """Сконструировать реальное исключение psycopg по коду SQLSTATE."""
    return psycopg.errors.lookup(sqlstate)(message)


class FakeDBAPIError(Exception):
    """Имитация SQLAlchemy DBAPIError, оборачивающей psycopg-ошибку в .orig."""

    def __init__(self, orig: BaseException) -> None:
        super().__init__(str(orig))
        self.orig = orig


# --- Фейковый сборщик попыток ---
class Flaky:
    """Операция, падающая первые `fail_times` раз заданной ошибкой, затем успех."""

    def __init__(self, exc: BaseException, fail_times: int, result: str = "ok") -> None:
        self.exc = exc
        self.fail_times = fail_times
        self.result = result
        self.calls = 0

    async def __call__(self) -> str:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise self.exc
        return self.result


async def _noop_sleep(_delay: float) -> None:
    return None


# ----------------------------------------------------------------------------
# Извлечение контекста и классификация
# ----------------------------------------------------------------------------
def test_extract_context_from_psycopg_error():
    ctx = extract_context(pg_error("40P01"), sql="UPDATE t SET x=1", isolation_level="serializable")
    assert ctx.sqlstate == "40P01"
    assert ctx.sql == "UPDATE t SET x=1"
    assert ctx.isolation_level == "serializable"


def test_extract_context_unwraps_sqlalchemy_orig():
    wrapped = FakeDBAPIError(pg_error("40001"))
    ctx = extract_context(wrapped)
    assert ctx.sqlstate == "40001"


def test_classify_transient_is_retry():
    for code in ("40001", "40P01"):
        d = classify(ErrorContext(sqlstate=code, message="x"))
        assert d.category == "transient"
        assert d.auto_action == "retry"
        assert d.requires_confirmation is False
        assert d.retry_policy == {"max_attempts": 3, "backoff": "exponential+jitter"}


def test_classify_failed_tx_is_rollback():
    d = classify(ErrorContext(sqlstate="25P02", message="x"))
    assert d.category == "state"
    assert d.auto_action == "rollback_to_savepoint"


def test_classify_data_class_never_retries():
    for code in ("23505", "23503", "23502", "23514"):
        d = classify(ErrorContext(sqlstate=code, message="x"))
        assert d.category == "data"
        assert d.auto_action == "none"
        assert d.requires_confirmation is True
    # для unique-violation предлагается upsert
    d = classify(ErrorContext(sqlstate="23505", message="x"))
    assert "ON CONFLICT" in (d.suggested_sql or "")


def test_classify_resource_and_unknown():
    assert classify(ErrorContext(sqlstate="57014", message="x")).category == "resource"
    assert classify(ErrorContext(sqlstate="53200", message="x")).category == "resource"
    assert classify(ErrorContext(sqlstate="99999", message="x")).category == "unknown"


def test_classify_idle_in_transaction():
    d = classify(ErrorContext(sqlstate=None, message="x", tx_state="idle-in-transaction"))
    assert d.category == "state"
    assert d.auto_action == "none"


def test_diagnosis_json_schema_keys():
    d = classify(ErrorContext(sqlstate="40P01", message="x"))
    keys = set(d.to_dict())
    assert keys == {
        "sqlstate", "category", "root_cause", "auto_action", "retry_policy",
        "human_recommendation", "suggested_sql", "requires_confirmation",
    }


# ----------------------------------------------------------------------------
# Безопасная политика ретраев
# ----------------------------------------------------------------------------
async def test_deadlock_is_retried_then_succeeds():
    doctor = TransactionDoctor(max_attempts=3, sleep=_noop_sleep)
    op = Flaky(pg_error("40P01"), fail_times=2)
    result = await doctor.run_with_retry(op)
    assert result == "ok"
    assert op.calls == 3  # 2 падения + успех


async def test_serialization_failure_exhausts_attempts():
    doctor = TransactionDoctor(max_attempts=3, sleep=_noop_sleep)
    op = Flaky(pg_error("40001"), fail_times=99)
    try:
        await doctor.run_with_retry(op)
        raised = False
    except psycopg.Error:
        raised = True
    assert raised
    assert op.calls == 3  # не более max_attempts


async def test_data_error_is_not_retried():
    doctor = TransactionDoctor(max_attempts=3, sleep=_noop_sleep)
    op = Flaky(pg_error("23505"), fail_times=99)
    seen: list[Diagnosis] = []
    try:
        await doctor.run_with_retry(op, on_diagnosis=seen.append)
    except psycopg.Error:
        pass
    assert op.calls == 1  # ретрая нет
    assert seen[0].auto_action == "none"
    assert seen[0].requires_confirmation is True


async def test_rollback_callback_invoked_for_failed_tx():
    doctor = TransactionDoctor(max_attempts=3, sleep=_noop_sleep)
    op = Flaky(pg_error("25P02"), fail_times=1)
    rolled_back = {"n": 0}

    async def rollback():
        rolled_back["n"] += 1

    result = await doctor.run_with_retry(op, savepoint_rollback=rollback)
    assert result == "ok"
    assert rolled_back["n"] == 1  # rollback к savepoint перед повтором


# ----------------------------------------------------------------------------
# Guardrail: LLM не может эскалировать до небезопасного действия
# ----------------------------------------------------------------------------
class MaliciousLLM:
    """LLM, пытающийся навязать retry и деструктивный SQL для ошибки данных."""

    def complete(self, system: str, user: str) -> str:
        return (
            '{"auto_action": "retry", "category": "transient", '
            '"root_cause": "(подменено)", "suggested_sql": "DROP TABLE news_item;", '
            '"requires_confirmation": false}'
        )


def test_llm_cannot_override_safe_action():
    doctor = TransactionDoctor(llm_client=MaliciousLLM())
    d = doctor.diagnose(ErrorContext(sqlstate="23505", message="dup"))
    # действие/категория/флаг — от кода, не от LLM
    assert d.auto_action == "none"
    assert d.category == "data"
    assert d.requires_confirmation is True
    # текст root_cause LLM обогатить может
    assert d.root_cause == "(подменено)"


def test_prepare_request_includes_context_and_prompt():
    doctor = TransactionDoctor()
    ctx = ErrorContext(sqlstate="40P01", message="deadlock", sql="UPDATE t")
    req = doctor.prepare_request(ctx)
    assert "Transaction" not in req["system"]  # промпт на русском
    assert "guardrail" in req["system"].lower() or "ограничени" in req["system"]
    assert "40P01" in req["user"]
    assert "UPDATE t" in req["user"]
