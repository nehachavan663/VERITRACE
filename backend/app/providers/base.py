"""Provider interfaces and safe provider errors shared by AI features."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


class LLMProviderError(Exception):
    """A provider failure with a safe, user-displayable code and message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ProviderNotConfiguredError(LLMProviderError):
    """The selected provider has no usable credentials or configuration."""

    def __init__(
        self,
        message: str = "The AI provider is not configured on the server.",
    ) -> None:
        super().__init__("provider_not_configured", message)


class ProviderTimeoutError(LLMProviderError):
    """The provider did not respond within the configured timeout."""

    def __init__(
        self,
        message: str = "The AI provider took too long to respond. Please try again.",
    ) -> None:
        super().__init__("provider_timeout", message)


class ProviderRateLimitedError(LLMProviderError):
    """The provider rejected the call because of rate limits or quota."""

    def __init__(
        self,
        message: str = (
            "The AI provider is rate limiting requests right now. Please wait and try again."
        ),
    ) -> None:
        super().__init__("provider_rate_limited", message)


class ProviderUnavailableError(LLMProviderError):
    """The provider could not be reached or returned a server failure."""

    def __init__(
        self,
        message: str = "The AI provider is temporarily unavailable. Please try again.",
    ) -> None:
        super().__init__("provider_unavailable", message)


class ProviderResponseError(LLMProviderError):
    """The provider responded, but not with usable structured output."""

    def __init__(
        self,
        message: str = "The AI provider returned an unusable response.",
        *,
        code: str = "invalid_provider_response",
    ) -> None:
        super().__init__(code, message)


@runtime_checkable
class StructuredLLMProvider(Protocol):
    """Minimal interface for providers that return schema-constrained JSON text."""

    async def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: dict[str, Any],
        timeout_seconds: float,
    ) -> str:
        """Generate one response constrained to the supplied JSON schema."""
        ...
