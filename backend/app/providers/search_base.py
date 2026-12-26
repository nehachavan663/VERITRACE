"""Search provider interface for benchmark retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class SearchProviderError(Exception):
    """A search-provider failure with a safe, user-displayable code and message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SearchProviderNotConfiguredError(SearchProviderError):
    def __init__(
        self, message: str = "The search provider is not configured on the server."
    ) -> None:
        super().__init__("search_provider_not_configured", message)


class SearchProviderTimeoutError(SearchProviderError):
    def __init__(self, message: str = "The search provider took too long to respond.") -> None:
        super().__init__("search_provider_timeout", message)


class SearchProviderRateLimitedError(SearchProviderError):
    def __init__(
        self, message: str = "The search provider is rate limiting requests right now."
    ) -> None:
        super().__init__("search_provider_rate_limited", message)


class SearchProviderUnavailableError(SearchProviderError):
    def __init__(self, message: str = "The search provider is temporarily unavailable.") -> None:
        super().__init__("search_provider_unavailable", message)


class SearchProviderResponseError(SearchProviderError):
    def __init__(self, message: str = "The search provider returned an unusable response.") -> None:
        super().__init__("search_provider_response_error", message)


@dataclass(frozen=True, slots=True)
class SearchResultCandidate:
    url: str
    title: str
    date: str | None
    snippet: str
    score: float


@runtime_checkable
class SearchProvider(Protocol):
    async def search(
        self,
        *,
        query: str,
        role: str | None,
        max_age_days: int | None,
        max_results: int,
        timeout_seconds: float,
    ) -> list[SearchResultCandidate]: ...
