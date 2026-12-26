"""Swappable external provider adapters (Gemini, Tavily, embeddings).

Phase 3 introduces the structured LLM provider interface and the Gemini Flash
adapter. Phase 4 adds the Tavily search provider for benchmark retrieval.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.providers.base import StructuredLLMProvider
from app.providers.gemini import GeminiProvider
from app.providers.search_base import SearchProvider, SearchResultCandidate
from app.providers.tavily import TavilySearchProvider

if TYPE_CHECKING:
    from app.core.config import Settings


def create_llm_provider(settings: Settings) -> StructuredLLMProvider | None:
    """Build the configured LLM provider, or return ``None`` if unconfigured.

    Only approved providers are accepted by :class:`Settings`. Missing
    credentials are reported as an explicit extraction failure by the service
    rather than crashing the API.
    """
    if settings.llm_provider == "gemini" and settings.gemini_api_key is not None:
        return GeminiProvider(api_key=settings.gemini_api_key, model=settings.llm_model)
    return None


def create_search_provider(settings: Settings) -> SearchProvider | None:
    """Build the configured search provider, or return ``None`` if unconfigured."""
    if settings.search_provider == "tavily" and settings.tavily_api_key is not None:
        return TavilySearchProvider(
            api_key=settings.tavily_api_key,
            base_url=settings.tavily_api_base_url,
        )
    return None


__all__ = [
    "GeminiProvider",
    "SearchProvider",
    "SearchResultCandidate",
    "StructuredLLMProvider",
    "TavilySearchProvider",
    "create_llm_provider",
    "create_search_provider",
]
