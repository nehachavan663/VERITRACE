from __future__ import annotations

from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.research import ResearchStatus
from app.models.user import User
from app.models.verification import VerificationStatus
from app.providers.base import StructuredLLMProvider
from app.providers.search_base import SearchProvider
from app.services import research_engine, verification_engine


class _FakeDB:
    def __init__(self) -> None:
        self.added: list[object] = []
        self.commits = 0

    def add(self, obj: object) -> None:
        self.added.append(obj)

    async def commit(self) -> None:
        self.commits += 1

    async def refresh(self, _obj: object) -> None:
        return None


@pytest.mark.asyncio
async def test_submit_research_marks_failed_when_verification_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _FakeDB()
    user = SimpleNamespace(id=uuid4())
    settings = SimpleNamespace(tavily_timeout_seconds=10, llm_timeout_seconds=10)
    verification = SimpleNamespace(
        id=uuid4(),
        status=VerificationStatus.FAILED,
        error_code="provider_unavailable",
        error_message="The AI provider is temporarily unavailable. Please try again.",
    )

    async def fake_search(*_a: object, **_k: object) -> list[dict[str, object]]:
        return [
            {
                "url": "https://example.com/a",
                "title": "A",
                "date": None,
                "snippet": "s",
                "score": 1.0,
            }
        ]

    async def fake_ingest(*_a: object, **_k: object) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(
                index=1,
                url="https://example.com/a",
                title="A",
                snippet="s",
                excerpt="text",
            )
        ]

    async def fake_draft(*_a: object, **_k: object) -> str:
        return "Draft answer [1]."

    async def fake_submit_verification(*_a: object, **_k: object) -> SimpleNamespace:
        return verification

    async def fake_load(_db: object, _id: object) -> object:
        # return the session object that was added
        return db.added[0]

    monkeypatch.setattr(research_engine, "_search_sources", fake_search)
    monkeypatch.setattr(research_engine, "_ingest_sources", fake_ingest)
    monkeypatch.setattr(research_engine, "_generate_draft", fake_draft)
    monkeypatch.setattr(verification_engine, "submit_verification", fake_submit_verification)
    monkeypatch.setattr(research_engine, "_load_session", fake_load)

    result = await research_engine.submit_research(
        cast(AsyncSession, db),
        cast(Settings, settings),
        cast(StructuredLLMProvider | None, object()),
        cast(SearchProvider | None, object()),
        cast(User, user),
        question="What happened?",
    )

    assert result.status == ResearchStatus.FAILED
    assert result.verification_session_id == verification.id
    assert result.error_code == "provider_unavailable"
    assert "temporarily unavailable" in (result.error_message or "")


@pytest.mark.asyncio
async def test_submit_research_marks_completed_when_verification_completes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _FakeDB()
    user = SimpleNamespace(id=uuid4())
    settings = SimpleNamespace(tavily_timeout_seconds=10, llm_timeout_seconds=10)
    verification = SimpleNamespace(
        id=uuid4(),
        status=VerificationStatus.COMPLETED,
        error_code=None,
        error_message=None,
    )

    async def fake_search(*_a: object, **_k: object) -> list[dict[str, object]]:
        return [
            {
                "url": "https://example.com/a",
                "title": "A",
                "date": None,
                "snippet": "s",
                "score": 1.0,
            }
        ]

    async def fake_ingest(*_a: object, **_k: object) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(
                index=1,
                url="https://example.com/a",
                title="A",
                snippet="s",
                excerpt="text",
            )
        ]

    async def fake_draft(*_a: object, **_k: object) -> str:
        return "Draft answer [1]."

    async def fake_submit_verification(*_a: object, **_k: object) -> SimpleNamespace:
        return verification

    async def fake_load(_db: object, _id: object) -> object:
        return db.added[0]

    monkeypatch.setattr(research_engine, "_search_sources", fake_search)
    monkeypatch.setattr(research_engine, "_ingest_sources", fake_ingest)
    monkeypatch.setattr(research_engine, "_generate_draft", fake_draft)
    monkeypatch.setattr(verification_engine, "submit_verification", fake_submit_verification)
    monkeypatch.setattr(research_engine, "_load_session", fake_load)

    result = await research_engine.submit_research(
        cast(AsyncSession, db),
        cast(Settings, settings),
        cast(StructuredLLMProvider | None, object()),
        cast(SearchProvider | None, object()),
        cast(User, user),
        question="What happened?",
    )

    assert result.status == ResearchStatus.COMPLETED
    assert result.verification_session_id == verification.id
    assert result.error_code is None
    assert result.error_message is None


def test_research_query_variants_simple_question_single() -> None:
    assert research_engine._research_query_variants("What happened?") == ["What happened?"]


def test_research_query_variants_complex_question_bounded() -> None:
    variants = research_engine._research_query_variants(
        "How did inflation unemployment and interest rates change in 2024"
    )
    assert 1 <= len(variants) <= 2
    assert variants[0] == "How did inflation unemployment and interest rates change in 2024"
