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
