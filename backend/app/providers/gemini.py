"""Gemini structured-output provider adapter (REST, no SDK dependency)."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote

import httpx2
from pydantic import SecretStr

from app.providers.base import (
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_BLOCKED_FINISH_REASONS = {
    "SAFETY",
    "RECITATION",
    "PROHIBITED_CONTENT",
    "BLOCKLIST",
    "SPII",
    "IMAGE_SAFETY",
}


class GeminiProvider:
    """Calls Gemini's ``generateContent`` endpoint with JSON output mode.

    The API key is sent only in the ``x-goog-api-key`` header, never in the URL
    or logs. Provider response bodies are not echoed into errors so internal
    details or credentials cannot leak to clients.
    """

    def __init__(
        self,
        *,
        api_key: SecretStr,
        model: str,
        transport: httpx2.AsyncBaseTransport | None = None,
        base_url: str = GEMINI_API_BASE_URL,
    ) -> None:
        secret = api_key.get_secret_value().strip()
        if not secret:
            raise ProviderNotConfiguredError()
        self._api_key = SecretStr(secret)
        self._model = model
        self._transport = transport
        self._base_url = base_url.rstrip("/")

    async def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: dict[str, Any],
        timeout_seconds: float,
    ) -> str:
        url = f"{self._base_url}/models/{quote(self._model, safe='')}:generateContent"
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
                "responseSchema": response_schema,
            },
        }
        headers = {
            "x-goog-api-key": self._api_key.get_secret_value(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        timeout = httpx2.Timeout(
            connect=min(timeout_seconds, 10.0),
            read=timeout_seconds,
            write=min(timeout_seconds, 10.0),
            pool=min(timeout_seconds, 10.0),
        )
        try:
            async with asyncio.timeout(timeout_seconds):
                async with httpx2.AsyncClient(
                    timeout=timeout,
                    trust_env=False,
                    transport=self._transport,
                ) as client:
                    response = await client.post(url, headers=headers, json=payload)
        except TimeoutError as exc:
            raise ProviderTimeoutError() from exc
        except httpx2.TimeoutException as exc:
            raise ProviderTimeoutError() from exc
        except httpx2.HTTPError as exc:
            raise ProviderUnavailableError() from exc

        status_code = response.status_code
        if status_code == 429:
            raise ProviderRateLimitedError()
        if status_code in (401, 403):
            raise ProviderNotConfiguredError("The AI provider rejected the configured credentials.")
        if status_code >= 500:
            raise ProviderUnavailableError()
        if status_code >= 400:
            raise ProviderResponseError(
                "The AI provider rejected the extraction request.",
                code="provider_request_failed",
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderResponseError() from exc

        return self._extract_text(body)

    @staticmethod
    def _extract_text(body: object) -> str:
        if not isinstance(body, dict):
            raise ProviderResponseError()
        candidates = body.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            feedback = body.get("promptFeedback")
            if isinstance(feedback, dict) and feedback.get("blockReason"):
                raise ProviderResponseError(
                    "The AI provider blocked this request.",
                    code="provider_content_blocked",
                )
            raise ProviderResponseError()
        candidate = candidates[0]
        if not isinstance(candidate, dict):
            raise ProviderResponseError()

        finish_reason = candidate.get("finishReason")
        if isinstance(finish_reason, str) and finish_reason not in ("STOP", ""):
            if finish_reason in _BLOCKED_FINISH_REASONS:
                raise ProviderResponseError(
                    "The AI provider blocked this request.",
                    code="provider_content_blocked",
                )
            raise ProviderResponseError(
                "The AI provider returned an incomplete response.",
                code="incomplete_provider_response",
            )

        content = candidate.get("content")
        if not isinstance(content, dict):
            raise ProviderResponseError()
        parts = content.get("parts")
        if not isinstance(parts, list):
            raise ProviderResponseError()
        texts = [
            part["text"]
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        if not texts or not "".join(texts).strip():
            raise ProviderResponseError()
        return "".join(texts)
