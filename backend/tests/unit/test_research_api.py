from __future__ import annotations

from collections.abc import Iterator
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app


class _User:
    id = "00000000-0000-0000-0000-000000000001"


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret_key="test-secret-key-with-at-least-32-characters",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = _settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_research_rejects_empty_question(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api import dependencies

    async def fake_user() -> _User:
        return _User()

    app = cast(FastAPI, client.app)
    app.dependency_overrides[dependencies.get_current_user] = fake_user

    resp = client.post("/api/v1/research", json={"question": "   "})
    assert resp.status_code == 422
