from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.models.research import ResearchStatus
from app.models.verification import VerificationStatus
from app.services import research_engine


class _FakeDB:
    def __init__(self) -> None:
        self.added = []
        self.commits = 0

    def add(self, obj):  # type: ignore[no-untyped-def]
        self.added.append(obj)

    async def commit(self) -> None:
        self.commits += 1

    async def refresh(self, _obj):  # type: ignore[no-untyped-def]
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

    async def fake_search(*_a, **_k):  # type: ignore[no-untyped-def]
        return [
            {
                "url": "https://example.com/a",
                "title": "A",
                "date": None,
                "snippet": "s",
                "score": 1.0,
            }
        ]

    async def fake_ingest(*_a, **_k):  # type: ignore[no-untyped-def]
        return [
            SimpleNamespace(
                index=1,
                url="https://example.com/a",
                title="A",
                snippet="s",
                excerpt="text",
            )
        ]

    async def fake_draft(*_a, **_k):  # type: ignore[no-untyped-def]
        return "Draft answer [1]."

    async def fake_submit_verification(*_a, **_k):  # type: ignore[no-untyped-def]
        return verification

    async def fake_load(_db, _id):  # type: ignore[no-untyped-def]
        # return the session object that was added
        return db.added[0]

    monkeypatch.setattr(research_engine, "_search_sources", fake_search)
    monkeypatch.setattr(research_engine, "_ingest_sources", fake_ingest)
    monkeypatch.setattr(research_engine, "_generate_draft", fake_draft)
    monkeypatch.setattr(
        research_engine.verification_engine, "submit_verification", fake_submit_verification
    )
    monkeypatch.setattr(research_engine, "_load_session", fake_load)

    result = await research_engine.submit_research(
        db, settings, object(), object(), user, question="What happened?"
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

    async def fake_search(*_a, **_k):  # type: ignore[no-untyped-def]
        return [
            {
                "url": "https://example.com/a",
                "title": "A",
                "date": None,
                "snippet": "s",
                "score": 1.0,
            }
        ]

    async def fake_ingest(*_a, **_k):  # type: ignore[no-untyped-def]
        return [
            SimpleNamespace(
                index=1,
                url="https://example.com/a",
                title="A",
                snippet="s",
                excerpt="text",
            )
        ]

    async def fake_draft(*_a, **_k):  # type: ignore[no-untyped-def]
        return "Draft answer [1]."

    async def fake_submit_verification(*_a, **_k):  # type: ignore[no-untyped-def]
        return verification

    async def fake_load(_db, _id):  # type: ignore[no-untyped-def]
        return db.added[0]

    monkeypatch.setattr(research_engine, "_search_sources", fake_search)
    monkeypatch.setattr(research_engine, "_ingest_sources", fake_ingest)
    monkeypatch.setattr(research_engine, "_generate_draft", fake_draft)
    monkeypatch.setattr(
        research_engine.verification_engine, "submit_verification", fake_submit_verification
    )
    monkeypatch.setattr(research_engine, "_load_session", fake_load)

    result = await research_engine.submit_research(
        db, settings, object(), object(), user, question="What happened?"
    )

    assert result.status == ResearchStatus.COMPLETED
    assert result.verification_session_id == verification.id
    assert result.error_code is None
    assert result.error_message is None
