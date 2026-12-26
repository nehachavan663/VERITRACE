"""Safety guard for DB integration tests.

These tests must only run against an isolated test database.
They must never run against the development database.
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit

import pytest

from app.core.config import get_settings


def _db_name(url: str) -> str:
    return (urlsplit(url).path or "").lstrip("/")


def resolve_test_database_url() -> str:
    """Resolve and validate the DB URL for integration tests.

    Prefers TEST_DATABASE_URL. Falls back to DATABASE_URL/settings only when it
    is clearly a test database. Refuses the development database.
    """
    url = (
        os.environ.get("TEST_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
        or get_settings().database_url
    )
    name = _db_name(url)
    if not name:
        raise RuntimeError(
            "Integration tests require a database URL with an explicit database name."
        )
    lowered = name.lower()
    if lowered == "veritrace":
        raise RuntimeError(
            "Refusing to run integration tests against the development database 'veritrace'. "
            "Set TEST_DATABASE_URL to an isolated test database (name must contain 'test')."
        )
    if "test" not in lowered:
        raise RuntimeError(
            f"Refusing to run integration tests against non-test database '{name}'. "
            "Use an isolated database whose name contains 'test'."
        )
    return url


@pytest.fixture(scope="session", autouse=True)
def _guard_test_database() -> None:
    if os.environ.get("RUN_DB_TESTS") == "1":
        resolve_test_database_url()


@pytest.fixture(scope="session")
def test_database_url() -> str:
    return resolve_test_database_url()
