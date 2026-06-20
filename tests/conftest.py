"""Общие помощники для тестов: доступ к офлайн-фикстурам."""

from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_feed() -> str:
    return (FIXTURES_DIR / "sample_feed.xml").read_text(encoding="utf-8")


@pytest.fixture
def sample_article() -> str:
    return (FIXTURES_DIR / "sample_article.html").read_text(encoding="utf-8")
