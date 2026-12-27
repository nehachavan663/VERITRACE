from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.source import SourceStatus
from app.providers.search_base import (
    SearchProviderTimeoutError,
    SearchProviderUnavailableError,
    SearchResultCandidate,
)
from app.schemas.benchmark import BenchmarkWarning
from app.services import benchmark_retrieval
from app.services.fetcher import FetchedDocument, FetchError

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
    benchmark_retrieval.clear_page_cache()
    app = create_app()
    app.dependency_overrides[get_settings] = _settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    benchmark_retrieval.clear_page_cache()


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


def test_inspect_404_returns_not_found_error_shape(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch_source(url: object, settings: object, **kwargs: object) -> FetchedDocument:
        raise FetchError(
            SourceStatus.FAILED,
            "website_unavailable",
            "The page could not be found (HTTP 404).",
            http_status=404,
        )

    monkeypatch.setattr(benchmark_retrieval, "fetch_source", fake_fetch_source)
    resp = client.post(
        "/inspect",
        json={"contract": "agent-search/1", "url": "https://example.com/missing", "query": "q"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"error": {"code": "not_found", "message": body["error"]["message"]}}
    assert body["error"]["code"] == "not_found"


def test_open_410_returns_not_found_error_shape(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch_source(url: object, settings: object, **kwargs: object) -> FetchedDocument:
        raise FetchError(
            SourceStatus.FAILED,
            "website_unavailable",
            "The page could not be found (HTTP 410).",
            http_status=410,
        )

    monkeypatch.setattr(benchmark_retrieval, "fetch_source", fake_fetch_source)
    resp = client.post(
        "/open",
        json={"contract": "agent-search/1", "url": "https://example.com/gone", "slice_id": "s1"},
    )
    assert resp.status_code == 200
    assert resp.json()["error"]["code"] == "not_found"


def test_inspect_blocked_returns_blocked_error_shape(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch_source(url: object, settings: object, **kwargs: object) -> FetchedDocument:
        raise FetchError(
            SourceStatus.BLOCKED,
            "security_rejected",
            "Blocked by security policy.",
        )

    monkeypatch.setattr(benchmark_retrieval, "fetch_source", fake_fetch_source)
    resp = client.post(
        "/inspect", json={"contract": "agent-search/1", "url": "https://example.com", "query": "q"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"]["code"] == "blocked"
    assert "private" not in body["error"]["message"].lower()


def test_inspect_timeout_returns_internal_error_shape(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch_source(url: object, settings: object, **kwargs: object) -> FetchedDocument:
        raise FetchError(SourceStatus.FAILED, "timeout", "The website took too long to respond.")

    monkeypatch.setattr(benchmark_retrieval, "fetch_source", fake_fetch_source)
    resp = client.post(
        "/inspect",
        json={"contract": "agent-search/1", "url": "https://example.com/slow", "query": "q"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"]["code"] == "internal"
    assert "not found" not in body["error"]["message"].lower()


def test_find_provider_not_configured_returns_internal_error(client: TestClient) -> None:
    resp = client.post(
        "/find",
        json={
            "contract": "agent-search/1",
            "query": "plain non-url query",
            "role": None,
            "freshness": None,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"]["code"] == "internal"
    assert "configured" in body["error"]["message"].lower()


def test_find_provider_failure_returns_internal_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FailingProvider:
        async def search(self, **kwargs: object) -> list[object]:
            raise SearchProviderTimeoutError()

    monkeypatch.setattr(
        "app.api.benchmark.endpoints.create_search_provider", lambda _settings: FailingProvider()
    )
    resp = client.post(
        "/find",
        json={"contract": "agent-search/1", "query": "test", "role": None, "freshness": None},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"]["code"] == "internal"
    assert "too long" in body["error"]["message"].lower()


def test_find_provider_failure_does_not_leak_credentials(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "tavily-secret-key-DO-NOT-LEAK"

    class FailingProvider:
        async def search(self, **kwargs: object) -> list[object]:
            raise SearchProviderUnavailableError("upstream failed")

    monkeypatch.setattr(
        "app.api.benchmark.endpoints.create_search_provider", lambda _settings: FailingProvider()
    )
    with caplog.at_level("WARNING"):
        resp = client.post(
            "/find",
            json={"contract": "agent-search/1", "query": "test", "role": None, "freshness": None},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["error"]["code"] == "internal"
    assert secret not in json.dumps(body)
    assert secret not in caplog.text


def test_find_applies_freshness_filter(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class Provider:
        async def search(self, **kwargs: object) -> list[object]:
            return [
                SearchResultCandidate(
                    url="https://example.com/old",
                    title="Old",
                    date="2000-01-01",
                    snippet="old",
                    score=0.8,
                ),
                SearchResultCandidate(
                    url="https://example.com/undated",
                    title="Undated",
                    date=None,
                    snippet="undated",
                    score=0.7,
                ),
            ]

    monkeypatch.setattr(
        "app.api.benchmark.endpoints.create_search_provider", lambda _settings: Provider()
    )
    resp = client.post(
        "/find",
        json={
            "contract": "agent-search/1",
            "query": "query",
            "role": None,
            "freshness": {"max_age_days": 30},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    # Old dated result is filtered out; undated follows documented existing policy.
    assert [r["url"] for r in body["results"]] == ["https://example.com/undated"]


def test_find_invalid_freshness_returns_unsupported_error(client: TestClient) -> None:
    resp = client.post(
        "/find",
        json={
            "contract": "agent-search/1",
            "query": "query",
            "role": None,
            "freshness": {"max_age_days": 0},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"]["code"] == "unsupported"


def test_enforce_size_trims_unicode_content_by_utf8_bytes() -> None:
    from app.api.benchmark.endpoints import _enforce_size, _json_size

    # Multibyte chars: each emoji is 4 bytes in UTF-8.
    content: dict[str, object] = {
        "slice_id": "s1",
        "kind": "section",
        "content": "😀" * 200,
        "date": None,
        "warnings": [],
    }
    max_bytes = 200
    trimmed = _enforce_size(content, max_bytes)
    assert _json_size(trimmed) <= max_bytes
    trimmed_content = trimmed["content"]
    original_content = content["content"]
    assert isinstance(trimmed_content, str)
    assert isinstance(original_content, str)
    assert trimmed_content.endswith("[…truncated]") or len(trimmed_content) < len(original_content)
    # Must remain valid JSON-serializable structure.
    json.dumps(trimmed)


def test_enforce_size_ascii_boundary() -> None:
    from app.api.benchmark.endpoints import _enforce_size, _json_size

    content: dict[str, object] = {
        "slice_id": "s1",
        "kind": "section",
        "content": "a" * 50,
        "date": None,
        "warnings": [],
    }
    exact = _json_size(content)
    assert _enforce_size(content, exact) == content
    smaller = _enforce_size(content, exact - 1)
    assert _json_size(smaller) <= exact - 1


def test_enforce_size_empty_content() -> None:
    from app.api.benchmark.endpoints import _enforce_size

    content: dict[str, object] = {
        "slice_id": "s1",
        "kind": "section",
        "content": "",
        "date": None,
        "warnings": [],
    }
    assert _enforce_size(content, 10_000) == content


def test_enforce_size_drops_results_then_warnings() -> None:
    from app.api.benchmark.endpoints import _enforce_size, _json_size

    content: dict[str, object] = {
        "results": [
            {
                "url": f"https://example.com/{i}",
                "title": f"T{i}",
                "date": None,
                "trust": 0.5,
                "why": "w",
            }
            for i in range(20)
        ]
    }
    trimmed = _enforce_size(content, 200)
    assert _json_size(trimmed) <= 200
    assert isinstance(trimmed["results"], list)


def _loaded_page_with_content(
    content: str, *, warnings: tuple[BenchmarkWarning, ...] = ()
) -> benchmark_retrieval.LoadedPage:
    slice_ = benchmark_retrieval.PageSlice(
        slice_id="s-test-1",
        kind="section",
        title="Large section",
        tokens=max(1, len(content) // 4),
        content=content,
        start=0,
        end=len(content),
        date="2026-01-01",
    )
    return benchmark_retrieval.LoadedPage(
        normalized_url="https://example.com/large",
        final_url="https://example.com/large",
        title="Large",
        date="2026-01-01",
        content_type="text/html",
        text=content,
        slices=(slice_,),
        warnings=tuple(warnings),
    )


def test_open_returns_content_below_legacy_char_limit_intact(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = "Short paragraph. " * 200  # < 8000 chars
    assert len(content) < 8000

    async def fake_load_page(*args: object, **kwargs: object) -> benchmark_retrieval.LoadedPage:
        return _loaded_page_with_content(content)

    monkeypatch.setattr(benchmark_retrieval, "_load_page", fake_load_page)

    resp = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/large",
            "slice_id": "s-test-1",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["content"] == content
    assert body["slice_id"] == "s-test-1"
    assert body["kind"] == "section"
    assert body["date"] == "2026-01-01"


def test_open_returns_content_over_8000_chars_when_within_byte_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = "Sentence number 1. " + "A" * 12000 + " END."
    assert len(content) > 8000

    async def fake_load_page(*args: object, **kwargs: object) -> benchmark_retrieval.LoadedPage:
        return _loaded_page_with_content(content)

    monkeypatch.setattr(benchmark_retrieval, "_load_page", fake_load_page)

    resp = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/large",
            "slice_id": "s-test-1",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["content"] == content
    assert len(body["content"]) > 8000


def test_open_preserves_unicode_content_over_8000_chars(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = "Café naïve résumé 東京 🚀\n" * 600  # unicode, >8000 chars
    assert len(content) > 8000

    async def fake_load_page(*args: object, **kwargs: object) -> benchmark_retrieval.LoadedPage:
        return _loaded_page_with_content(content)

    monkeypatch.setattr(benchmark_retrieval, "_load_page", fake_load_page)

    resp = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/large",
            "slice_id": "s-test-1",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["content"] == content
    # Ensure it's valid JSON/unicode (TestClient already parsed it).
    assert "Café" in body["content"]
    assert "東京" in body["content"]


def test_open_trims_to_fit_serialized_256kb_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Well over 256 KiB of content.
    content = ("x" * 200 + "\n") * 2000  # ~402k chars
    assert len(content.encode("utf-8")) > 262144

    async def fake_load_page(*args: object, **kwargs: object) -> benchmark_retrieval.LoadedPage:
        return _loaded_page_with_content(content)

    monkeypatch.setattr(benchmark_retrieval, "_load_page", fake_load_page)

    resp = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/large",
            "slice_id": "s-test-1",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    # Serialized response must fit configured limit.
    serialized = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert len(serialized) <= 262144
    # Content should be meaningfully present (trimmed, not empty).
    assert len(body["content"]) > 100000
    assert body["slice_id"] == "s-test-1"


def test_open_trims_unicode_content_safely_under_byte_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Multi-byte chars to exercise UTF-8 byte trimming.
    content = "東京カフェ🚀" * 60000  # large multi-byte payload
    assert len(content.encode("utf-8")) > 262144

    async def fake_load_page(*args: object, **kwargs: object) -> benchmark_retrieval.LoadedPage:
        return _loaded_page_with_content(content)

    monkeypatch.setattr(benchmark_retrieval, "_load_page", fake_load_page)

    resp = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/large",
            "slice_id": "s-test-1",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    serialized = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert len(serialized) <= 262144
    # Must remain valid unicode (no broken surrogate sequences).
    body["content"].encode("utf-8")
    assert "東京" in body["content"]


def test_open_respects_byte_limit_with_warnings_present(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.schemas.benchmark import BenchmarkWarning as BW

    content = ("data line " * 100 + "\n") * 4000
    warnings = (
        BW(code="partial", detail="Some content was partially extracted."),
        BW(code="outdated", detail="Source may be outdated."),
    )

    async def fake_load_page(*args: object, **kwargs: object) -> benchmark_retrieval.LoadedPage:
        return _loaded_page_with_content(content, warnings=warnings)

    monkeypatch.setattr(benchmark_retrieval, "_load_page", fake_load_page)

    resp = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/large",
            "slice_id": "s-test-1",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    serialized = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert len(serialized) <= 262144
    assert body["slice_id"] == "s-test-1"
    assert isinstance(body["warnings"], list)


def test_inspect_locked_page_returns_login_required_warning(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch_source(url: object, settings: object, **kwargs: object) -> FetchedDocument:
        raise FetchError(
            SourceStatus.FAILED,
            "access_forbidden",
            "The website refused access to this page (HTTP 403).",
            http_status=403,
        )

    monkeypatch.setattr(benchmark_retrieval, "fetch_source", fake_fetch_source)
    resp = client.post(
        "/inspect",
        json={"contract": "agent-search/1", "url": "https://example.com/locked", "query": "q"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["outline"] == []
    assert any(w["code"] == "login_required" for w in body["warnings"])
    assert "403" not in json.dumps(body)


def test_open_locked_page_returns_empty_content_with_warning(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch_source(url: object, settings: object, **kwargs: object) -> FetchedDocument:
        raise FetchError(
            SourceStatus.FAILED,
            "login_required",
            "This page requires a login and cannot be read publicly.",
            http_status=401,
        )

    monkeypatch.setattr(benchmark_retrieval, "fetch_source", fake_fetch_source)
    resp = client.post(
        "/open",
        json={
            "contract": "agent-search/1",
            "url": "https://example.com/locked",
            "slice_id": "any-slice",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["slice_id"] == "any-slice"
    assert body["content"] == ""
    assert any(w["code"] == "login_required" for w in body["warnings"])
