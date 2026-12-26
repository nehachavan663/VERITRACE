"""Swappable external provider adapters (Gemini, Tavily, embeddings).

Phase 3 introduces the structured LLM provider interface and the Gemini Flash
adapter. Search and embedding providers remain reserved for later phases.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.providers.base import StructuredLLMProvider
from app.providers.gemini import GeminiProvider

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


__all__ = ["GeminiProvider", "StructuredLLMProvider", "create_llm_provider"]
