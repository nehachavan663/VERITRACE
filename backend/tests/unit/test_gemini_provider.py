"""Unit tests for structured Gemini provider calls and safe error mapping."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.providers import GeminiProvider, create_llm_provider
from app.providers.base import (
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

API_KEY = "test-gemini-api-key-123"
SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {"claims": {"type": "ARRAY", "items": {"type": "STRING"}}},
    "required": ["claims"],
}
MODEL = "gemini-2.5-flash"


def success_body(text: str = '{"claims": ["A"]}') -> dict[str, Any]:
    return {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {"parts": [{"text": text}]},
            }
        ]
    }


async def test_generate_structured_sends_schema_and_key_only_in_header() -> None:
    captured: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        return httpx2.Response(200, json=success_body())

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    result = await provider.generate_structured(
        system_instruction="Only JSON.",
        prompt="Answer the question.",
        response_schema=SCHEMA,
        timeout_seconds=5.0,
    )

    assert json.loads(result) == {"claims": ["A"]}
    assert len(captured) == 1
    request = captured[0]
    assert request.method == "POST"
    assert request.url.path.endswith(f"/models/{MODEL}:generateContent")
    assert API_KEY not in str(request.url)
    assert request.headers["x-goog-api-key"] == API_KEY
    payload = json.loads(request.content)
    assert payload["systemInstruction"]["parts"][0]["text"] == "Only JSON."
    assert payload["contents"][0]["parts"][0]["text"] == "Answer the question."
    assert payload["generationConfig"]["temperature"] == 0.0
    assert payload["generationConfig"]["responseMimeType"] == "application/json"
    assert payload["generationConfig"]["responseSchema"] == SCHEMA


async def test_generate_structured_maps_http_errors_without_leaking_body() -> None:
    async def run(code: int) -> Exception:
        def handler(request: httpx2.Request) -> httpx2.Response:
            return httpx2.Response(code, text=f"secret body {API_KEY}")

        provider = GeminiProvider(
            api_key=SecretStr(API_KEY),
            model=MODEL,
            transport=httpx2.MockTransport(handler),
        )
        with pytest.raises(Exception) as exc_info:
            await provider.generate_structured(
                system_instruction="s",
                prompt="p",
                response_schema=SCHEMA,
                timeout_seconds=5.0,
            )
        return exc_info.value

    for status_code, expected in [
        (429, ProviderRateLimitedError),
        (401, ProviderNotConfiguredError),
        (403, ProviderNotConfiguredError),
        (500, ProviderUnavailableError),
        (503, ProviderUnavailableError),
    ]:
        error = await run(status_code)
        assert isinstance(error, expected)
        assert API_KEY not in str(error)
        assert "secret body" not in str(error)


async def test_generate_structured_maps_other_4xx_to_request_failure() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(400, text="invalid argument")

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    with pytest.raises(ProviderResponseError) as exc_info:
        await provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=5.0,
        )
    assert exc_info.value.code == "provider_request_failed"


async def test_generate_structured_maps_transport_timeout_and_connection_errors() -> None:
    def timeout_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("timed out", request=request)

    def connect_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("offline", request=request)

    timeout_provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(timeout_handler),
    )
    with pytest.raises(ProviderTimeoutError):
        await timeout_provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=5.0,
        )

    offline_provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(connect_handler),
    )
    with pytest.raises(ProviderUnavailableError):
        await offline_provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=5.0,
        )


async def test_generate_structured_enforces_total_timeout() -> None:
    async def slow_handler(request: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(1.0)
        return httpx2.Response(200, json=success_body())

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(slow_handler),
    )
    with pytest.raises(ProviderTimeoutError):
        await provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=0.01,
        )


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"candidates": []},
        {"candidates": [{}]},
        {"candidates": [{"finishReason": "STOP"}]},
        {"candidates": [{"finishReason": "STOP", "content": {"parts": []}}]},
        {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "  "}]}}]},
    ],
)
async def test_generate_structured_rejects_missing_content(body: dict[str, Any]) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json=body)

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    with pytest.raises(ProviderResponseError):
        await provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=5.0,
        )


async def test_generate_structured_maps_blocked_and_incomplete_responses() -> None:
    blocked_body = {"promptFeedback": {"blockReason": "SAFETY"}}
    safety_body = {
        "candidates": [{"finishReason": "SAFETY", "content": {"parts": [{"text": "x"}]}}]
    }
    truncated_body = {
        "candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "{"}]}}]
    }

    for body, expected_code in (
        (blocked_body, "provider_content_blocked"),
        (safety_body, "provider_content_blocked"),
        (truncated_body, "incomplete_provider_response"),
    ):

        def handler(
            request: httpx2.Request,
            payload: dict[str, Any] = body,
        ) -> httpx2.Response:
            return httpx2.Response(200, json=payload)

        provider = GeminiProvider(
            api_key=SecretStr(API_KEY),
            model=MODEL,
            transport=httpx2.MockTransport(handler),
        )
        with pytest.raises(ProviderResponseError) as exc_info:
            await provider.generate_structured(
                system_instruction="s",
                prompt="p",
                response_schema=SCHEMA,
                timeout_seconds=5.0,
            )
        assert exc_info.value.code == expected_code


async def test_generate_structured_rejects_non_json_body() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, text="<html>not json</html>")

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    with pytest.raises(ProviderResponseError):
        await provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=5.0,
        )


def test_blank_api_key_is_rejected() -> None:
    with pytest.raises(ProviderNotConfiguredError):
        GeminiProvider(api_key=SecretStr("   "), model=MODEL)


def test_factory_returns_gemini_only_when_key_is_configured() -> None:
    missing = Settings(gemini_api_key=None)
    assert create_llm_provider(missing) is None

    configured = Settings(gemini_api_key="key")
    provider = create_llm_provider(configured)
    assert isinstance(provider, GeminiProvider)


async def test_generate_structured_retries_503_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr("app.providers.gemini.asyncio.sleep", fake_sleep)
    monkeypatch.setattr("app.providers.gemini.random.uniform", lambda _a, b: b)

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx2.Response(503, json={"error": {"message": "high demand"}})
        return httpx2.Response(200, json=success_body('{"claims": ["ok"]}'))

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    result = await provider.generate_structured(
        system_instruction="s",
        prompt="p",
        response_schema=SCHEMA,
        timeout_seconds=10.0,
    )
    assert json.loads(result) == {"claims": ["ok"]}
    assert attempts == 3
    assert len(sleeps) == 2


async def test_generate_structured_exhausts_503_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = 0

    async def fake_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr("app.providers.gemini.asyncio.sleep", fake_sleep)
    monkeypatch.setattr("app.providers.gemini.random.uniform", lambda _a, b: b)

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        return httpx2.Response(503, json={"error": {"message": "high demand"}})

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    with pytest.raises(ProviderUnavailableError):
        await provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=10.0,
        )
    assert attempts == 3


async def test_generate_structured_retries_429_with_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr("app.providers.gemini.asyncio.sleep", fake_sleep)

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx2.Response(
                429,
                headers={"Retry-After": "2"},
                json={"error": {"message": "rate limited"}},
            )
        return httpx2.Response(200, json=success_body())

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    result = await provider.generate_structured(
        system_instruction="s",
        prompt="p",
        response_schema=SCHEMA,
        timeout_seconds=10.0,
    )
    assert json.loads(result) == {"claims": ["A"]}
    assert attempts == 2
    assert sleeps and sleeps[0] == pytest.approx(2.0, abs=0.2)


async def test_generate_structured_does_not_retry_permanent_400() -> None:
    attempts = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        return httpx2.Response(400, json={"error": {"message": "bad request"}})

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    with pytest.raises(ProviderResponseError) as exc_info:
        await provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=10.0,
        )
    assert exc_info.value.code == "provider_request_failed"
    assert attempts == 1


async def test_generate_structured_maps_404_model_unavailable() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            404,
            json={
                "error": {
                    "code": 404,
                    "message": (
                        "This model models/gemini-2.5-flash is no longer available to new users. "
                        "Please update your code."
                    ),
                    "status": "NOT_FOUND",
                }
            },
        )

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    with pytest.raises(ProviderResponseError) as exc_info:
        await provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=5.0,
        )
    err = exc_info.value
    assert err.code == "provider_model_unavailable"
    assert "LLM_MODEL" in err.message
    assert "unavailable" in err.message.lower()
    assert API_KEY not in str(err)
    assert "gemini-2.5-flash" not in err.message


async def test_generate_structured_maps_generic_404() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            404, json={"error": {"code": 404, "message": "Not found", "status": "NOT_FOUND"}}
        )

    provider = GeminiProvider(
        api_key=SecretStr(API_KEY),
        model=MODEL,
        transport=httpx2.MockTransport(handler),
    )
    with pytest.raises(ProviderResponseError) as exc_info:
        await provider.generate_structured(
            system_instruction="s",
            prompt="p",
            response_schema=SCHEMA,
            timeout_seconds=5.0,
        )
    assert exc_info.value.code == "provider_request_failed"
