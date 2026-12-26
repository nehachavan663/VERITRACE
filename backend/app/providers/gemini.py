"""Gemini structured-output provider adapter (REST, no SDK dependency)."""

from __future__ import annotations

import asyncio
import random
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote

import httpx2
from pydantic import SecretStr

from app.core.logging import get_logger
from app.providers.base import (
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
logger = get_logger(__name__)
_MAX_ATTEMPTS = 3
_BASE_RETRY_DELAY_SECONDS = 0.5
_MAX_RETRY_DELAY_SECONDS = 4.0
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
        deadline = asyncio.get_running_loop().time() + timeout_seconds
        last_retryable_status: int | None = None

        for attempt in range(1, _MAX_ATTEMPTS + 1):
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise ProviderTimeoutError()
            try:
                async with asyncio.timeout(remaining):
                    async with httpx2.AsyncClient(
                        timeout=timeout,
                        trust_env=False,
                        transport=self._transport,
                    ) as client:
                        response = await client.post(url, headers=headers, json=payload)
            except TimeoutError as exc:
                logger.warning(
                    "gemini.request_timeout", error_type=type(exc).__name__, model=self._model
                )
                raise ProviderTimeoutError() from exc
            except httpx2.TimeoutException as exc:
                logger.warning(
                    "gemini.request_timeout", error_type=type(exc).__name__, model=self._model
                )
                raise ProviderTimeoutError() from exc
            except httpx2.HTTPError as exc:
                logger.warning(
                    "gemini.transport_error", error_type=type(exc).__name__, model=self._model
                )
                raise ProviderUnavailableError() from exc

            status_code = response.status_code
            safe_message = self._safe_error_message(response)

            if status_code in (429, 503):
                last_retryable_status = status_code
                if attempt < _MAX_ATTEMPTS:
                    delay = self._retry_delay_seconds(response, attempt, deadline)
                    if delay is not None:
                        logger.warning(
                            "gemini.retrying_transient_failure",
                            status_code=status_code,
                            attempt=attempt,
                            max_attempts=_MAX_ATTEMPTS,
                            delay_seconds=round(delay, 2),
                            model=self._model,
                            provider_message=safe_message or None,
                        )
                        await asyncio.sleep(delay)
                        continue
                # retries exhausted or no budget
                if status_code == 429:
                    logger.warning(
                        "gemini.request_failed",
                        status_code=status_code,
                        error_code="provider_rate_limited",
                        provider_message=safe_message or None,
                    )
                    raise ProviderRateLimitedError()
                logger.warning(
                    "gemini.request_failed",
                    status_code=status_code,
                    error_code="provider_unavailable",
                    provider_message=safe_message or None,
                )
                raise ProviderUnavailableError()

            if status_code in (401, 403):
                logger.warning(
                    "gemini.request_failed",
                    status_code=status_code,
                    error_code="provider_not_configured",
                )
                raise ProviderNotConfiguredError(
                    "The AI provider rejected the configured credentials."
                )
            if status_code >= 500:
                logger.warning(
                    "gemini.request_failed",
                    status_code=status_code,
                    error_code="provider_unavailable",
                    provider_message=safe_message or None,
                )
                raise ProviderUnavailableError()
            if status_code == 404:
                body_message = safe_message.lower()
                if (
                    "model" in body_message and "not found" in body_message
                ) or "no longer available" in body_message:
                    logger.warning(
                        "gemini.request_failed",
                        status_code=status_code,
                        error_code="provider_model_unavailable",
                        provider_message=safe_message or None,
                    )
                    raise ProviderResponseError(
                        "The configured Gemini model is unavailable for this API key or project. "
                        "Set LLM_MODEL to an available Gemini model and restart the backend.",
                        code="provider_model_unavailable",
                    )
                logger.warning(
                    "gemini.request_failed",
                    status_code=status_code,
                    error_code="provider_request_failed",
                    provider_message=safe_message or None,
                )
                raise ProviderResponseError(
                    "The AI provider endpoint or model was not found. "
                    "Check LLM_MODEL configuration.",
                    code="provider_request_failed",
                )
            if status_code >= 400:
                logger.warning(
                    "gemini.request_failed",
                    status_code=status_code,
                    error_code="provider_request_failed",
                    provider_message=safe_message or None,
                )
                raise ProviderResponseError(
                    "The AI provider rejected the extraction request.",
                    code="provider_request_failed",
                )

            try:
                body = response.json()
            except ValueError as exc:
                raise ProviderResponseError() from exc

            return self._extract_text(body)

        # Defensive fallback (loop should always return/raise).
        if last_retryable_status == 429:
            raise ProviderRateLimitedError()
        raise ProviderUnavailableError()

    @staticmethod
    def _retry_delay_seconds(
        response: httpx2.Response, attempt: int, deadline: float
    ) -> float | None:
        """Bounded exponential backoff with jitter, honoring Retry-After when safe."""
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0.05:
            return None
        retry_after = response.headers.get("Retry-After")
        delay: float | None = None
        if retry_after:
            value = retry_after.strip()
            if value.isdigit():
                delay = float(int(value))
            else:
                try:
                    dt = parsedate_to_datetime(value)
                    delay = dt.timestamp() - asyncio.get_running_loop().time()
                except Exception:
                    delay = None
        if delay is None:
            base = min(_MAX_RETRY_DELAY_SECONDS, _BASE_RETRY_DELAY_SECONDS * (2 ** (attempt - 1)))
            delay = random.uniform(0, base)
        # Cap by configured max and remaining budget (leave a small margin for request).
        delay = max(0.0, min(delay, _MAX_RETRY_DELAY_SECONDS, remaining - 0.05))
        if delay <= 0:
            return None
        return delay

    @staticmethod
    def _safe_error_message(response: httpx2.Response) -> str:
        """Extract a non-sensitive provider error message for diagnostics."""
        try:
            body = response.json()
        except ValueError:
            return ""
        if not isinstance(body, dict):
            return ""
        error = body.get("error")
        if not isinstance(error, dict):
            return ""
        message = error.get("message")
        if isinstance(message, str):
            # Keep only a short, sanitized snippet; never include credentials.
            return " ".join(message.split())[:300]
        return ""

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
