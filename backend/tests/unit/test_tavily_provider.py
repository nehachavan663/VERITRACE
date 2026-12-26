from __future__ import annotations

import httpx2
import pytest
from pydantic import SecretStr

from app.providers.search_base import SearchProviderNotConfiguredError
from app.providers.tavily import TavilySearchProvider


@pytest.mark.asyncio
async def test_tavily_provider_maps_results() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.headers.get("accept") == "application/json"
        import json

        payload = json.loads(request.content.decode())
        assert payload["api_key"] == "test-key"
        assert payload["query"] == "analyst: ferry schedule"
        assert payload["days"] == 7
        return httpx2.Response(
            200,
            json={
                "results": [
                    {
                        "url": "https://example.com/a",
                        "title": "A",
                        "content": "Snippet A",
                        "published_date": "2026-12-20T00:00:00Z",
                        "score": 0.9,
                    }
                ]
            },
        )

    transport = httpx2.MockTransport(handler)
    provider = TavilySearchProvider(api_key=SecretStr("test-key"), transport=transport)
    results = await provider.search(
        query="ferry schedule",
        role="analyst",
        max_age_days=7,
        max_results=5,
        timeout_seconds=10,
    )
    assert len(results) == 1
    assert results[0].url == "https://example.com/a"
    assert results[0].date == "2026-12-20"
    assert results[0].score == 0.9


@pytest.mark.asyncio
async def test_tavily_provider_rejects_missing_key() -> None:
    with pytest.raises(SearchProviderNotConfiguredError):
        TavilySearchProvider(api_key=SecretStr("   "))
