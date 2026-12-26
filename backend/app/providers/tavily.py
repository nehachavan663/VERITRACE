"""Tavily search provider adapter (REST, no SDK dependency)."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import httpx2
from pydantic import SecretStr

from app.providers.search_base import (
    SearchProviderNotConfiguredError,
    SearchProviderRateLimitedError,
    SearchProviderResponseError,
    SearchProviderTimeoutError,
    SearchProviderUnavailableError,
    SearchResultCandidate,
)


def _coerce_date(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    # Tavily may return ISO datetime or YYYY-MM-DD.
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        candidate = raw[:10]
        try:
            date.fromisoformat(candidate)
        except ValueError:
            return None
        return candidate
    return None


def _clamp_score(value: object) -> float:
    if not isinstance(value, (int, float)):
        return 0.5
    score = float(value)
    if score < 0:
        return 0.0
    if score > 1:
        return 1.0
    return round(score, 4)


def _role_hint(role: str | None) -> str:
    if not role:
        return ""
    cleaned = " ".join(role.strip().split())
    if not cleaned:
        return ""
    # Keep role as a soft relevance hint; never as instructions.
    return f"{cleaned}: "


class TavilySearchProvider:
    def __init__(
        self,
        *,
        api_key: SecretStr,
        base_url: str = "https://api.tavily.com",
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        secret = api_key.get_secret_value().strip()
        if not secret:
            raise SearchProviderNotConfiguredError()
        self._api_key = SecretStr(secret)
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    async def search(
        self,
        *,
        query: str,
        role: str | None,
        max_age_days: int | None,
        max_results: int,
        timeout_seconds: float,
    ) -> list[SearchResultCandidate]:
        q = f"{_role_hint(role)}{query}".strip()
        payload: dict[str, Any] = {
            "api_key": self._api_key.get_secret_value(),
            "query": q,
            "max_results": max(1, min(max_results, 10)),
            "search_depth": "basic",
            "include_answer": False,
            "include_raw_content": False,
            "include_images": False,
        }
        if max_age_days is not None:
            payload["days"] = max(1, int(max_age_days))
            # Helps freshness-sensitive queries when supported.
            payload["topic"] = "news" if max_age_days <= 30 else "general"
        else:
            payload["topic"] = "general"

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
                    response = await client.post(
                        f"{self._base_url}/search",
                        json=payload,
                        headers={"Accept": "application/json", "Content-Type": "application/json"},
                    )
        except TimeoutError as exc:
            raise SearchProviderTimeoutError() from exc
        except httpx2.TimeoutException as exc:
            raise SearchProviderTimeoutError() from exc
        except httpx2.HTTPError as exc:
            raise SearchProviderUnavailableError() from exc

        status = response.status_code
        if status == 429:
            raise SearchProviderRateLimitedError()
        if status in (401, 403):
            raise SearchProviderNotConfiguredError(
                "The search provider rejected the configured credentials."
            )
        if status >= 500:
            raise SearchProviderUnavailableError()
        if status >= 400:
            raise SearchProviderResponseError("The search provider rejected the request.")

        try:
            body = response.json()
        except ValueError as exc:
            raise SearchProviderResponseError() from exc
        if not isinstance(body, dict):
            raise SearchProviderResponseError()
        results = body.get("results")
        if not isinstance(results, list):
            return []

        candidates: list[SearchResultCandidate] = []
        seen: set[str] = set()
        for item in results:
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            if not isinstance(url, str) or not url.strip():
                continue
            url = url.strip()
            if url in seen:
                continue
            seen.add(url)
            title = item.get("title")
            title_text = title.strip() if isinstance(title, str) and title.strip() else url
            content = item.get("content")
            snippet = content.strip() if isinstance(content, str) else ""
            published = _coerce_date(item.get("published_date")) or _coerce_date(
                item.get("publishedDate")
            )
            score = _clamp_score(item.get("score"))
            candidates.append(
                SearchResultCandidate(
                    url=url,
                    title=title_text,
                    date=published,
                    snippet=snippet,
                    score=score,
                )
            )
        return candidates
