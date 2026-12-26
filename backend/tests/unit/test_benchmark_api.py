from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from app.services import benchmark_retrieval
from app.services.fetcher import FetchedDocument

HTML_PAGE = b"""<!doctype html>
<html><head><title>Ferry Schedule</title></head>
<body>
<h1>Weekend departures</h1>
<p>Sat/Sun: 09:00, 14:00.</p>
<table><tr><th>Day</th><th>Time</th></tr><tr><td>Sat</td><td>09:00</td></tr></table>
</body></html>
"""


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


def test_find_rejects_bad_contract(client: TestClient) -> None:
    resp = client.post(
        "/find", json={"contract": "bad", "query": "x", "role": None, "freshness": None}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"]["code"] == "unsupported"
    assert "message" in body["error"]


def test_find_returns_url_query_fallback(client: TestClient) -> None:
    resp = client.post(
        "/find",
        json={
            "contract": "agent-search/1",
            "query": "https://example.com/ferry",
            "role": None,
            "freshness": None,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "results" in body
    assert body["results"][0]["url"] == "https://example.com/ferry"


def test_inspect_and_open_flow(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_fetch_source(url: object, settings: object, **kwargs: object) -> FetchedDocument:
        from app.services.source_url import NormalizedSourceURL

        assert isinstance(url, NormalizedSourceURL)
        return FetchedDocument(
            requested_url=url.normalized,
            final_url=url.normalized,
            content_type="text/html",
            charset="utf-8",
            body=HTML_PAGE,
        )

    monkeypatch.setattr(benchmark_retrieval, "fetch_source", fake_fetch_source)

    inspect = client.post(
        "/inspect",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/ferry",
            "query": "weekend schedule",
        },
    )
    assert inspect.status_code == 200
    body = inspect.json()
    assert isinstance(body["outline"], list)
    assert isinstance(body["warnings"], list)
    assert body["outline"]
    slice_id = body["outline"][0]["slice_id"]
    assert isinstance(slice_id, str) and slice_id

    opened = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/ferry",
            "slice_id": slice_id,
        },
    )
    assert opened.status_code == 200
    opened_body = opened.json()
    assert opened_body["slice_id"] == slice_id
    assert isinstance(opened_body["content"], str)
    assert "Sat/Sun" in opened_body["content"] or "Weekend" in opened_body["content"]
    assert isinstance(opened_body["warnings"], list)


def test_open_unknown_slice_returns_not_found(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch_source(url: object, settings: object, **kwargs: object) -> FetchedDocument:
        from app.services.source_url import NormalizedSourceURL

        assert isinstance(url, NormalizedSourceURL)
        return FetchedDocument(
            requested_url=url.normalized,
            final_url=url.normalized,
            content_type="text/html",
            charset="utf-8",
            body=HTML_PAGE,
        )

    monkeypatch.setattr(benchmark_retrieval, "fetch_source", fake_fetch_source)
    resp = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/ferry",
            "slice_id": "missing",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"]["code"] == "not_found"


def test_find_rejects_non_json(client: TestClient) -> None:
    resp = client.post("/find", content="not json", headers={"Content-Type": "application/json"})
    assert resp.status_code == 200
    assert resp.json()["error"]["code"] == "unsupported"
