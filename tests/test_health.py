"""Тесты health-эндпоинта. Без сети и без БД (фаза 0)."""

from fastapi.testclient import TestClient

from app.main import create_app

client = TestClient(create_app())


def test_health_returns_200():
    resp = client.get("/health")
    assert resp.status_code == 200


def test_health_payload_shape():
    resp = client.get("/health")
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"]  # имя сервиса не пустое
    assert "environment" in body
