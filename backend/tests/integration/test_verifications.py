"""PostgreSQL-backed tests for Phase 5 verification endpoints."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.dependencies import get_claim_provider
from app.db.session import get_db
from app.models.source import Source, SourceStatus
from app.models.source_chunk import SourceChunk
from app.models.user import User
from app.services import source_ingestion
from tests.integration.conftest import resolve_test_database_url

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_DB_TESTS") != "1",
        reason="Set RUN_DB_TESTS=1 and a reachable DATABASE_URL to run database tests.",
    ),
]

PASSWORD = "verify-test-password-123"
ANSWER_TEXT = (
    "Apple was founded in 1976 [1]. "
    "Apple is headquartered in London [1]. "
    "Apple makes the iPhone [1]. "
    "Apple acquired Mars in 2020 [1]."
)

CLAIM_EXTRACTION_RESPONSE: dict[str, Any] = {
    "claims": [
        {"sentence_index": 0, "text": "Apple was founded in 1976."},
        {"sentence_index": 1, "text": "Apple is headquartered in London."},
        {"sentence_index": 2, "text": "Apple makes the iPhone."},
        {"sentence_index": 3, "text": "Apple acquired Mars in 2020."},
    ],
    "non_verifiable": [],
}


class ScriptedProvider:
    """Fake structured provider that returns scripted responses in order."""

    def __init__(self, responses: list[dict[str, Any] | str | Exception]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    async def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: dict[str, Any],
        timeout_seconds: float,
    ) -> str:
        self.calls.append(
            {
                "system_instruction": system_instruction,
                "prompt": prompt,
                "response_schema": response_schema,
                "timeout_seconds": timeout_seconds,
            }
        )
        if not self.responses:
            raise AssertionError("No scripted provider response left.")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, str):
            return response
        return json.dumps(response)


@dataclass
class VerificationContext:
    app: FastAPI
    client: httpx2.AsyncClient
    session_factory: async_sessionmaker[AsyncSession]
    provider: ScriptedProvider | None = None
    tracked_user_ids: list[UUID] = field(default_factory=list)

    @staticmethod
    def bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    async def register(self) -> tuple[UUID, str]:
        response = await self.client.post(
            "/api/v1/auth/register",
            json={"email": f"verify-{uuid4().hex}@claim-test.example", "password": PASSWORD},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        user_id = UUID(body["user"]["id"])
        self.tracked_user_ids.append(user_id)
        return user_id, body["access_token"]


@pytest.fixture
async def ctx(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[VerificationContext]:
    engine = create_async_engine(resolve_test_database_url(), poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    holder: dict[str, ScriptedProvider | None] = {"provider": None}

    def override_provider() -> ScriptedProvider | None:
        return holder["provider"]

    async def fake_submit_source(db: AsyncSession, _settings: Any, user: User, url: str):  # type: ignore[no-untyped-def]
        # Return a readable source with deterministic chunks; no network.
        normalized = str(url).rstrip("/")
        source = Source(
            user_id=user.id,
            original_url=url,
            normalized_url=normalized,
            final_url=url,
            domain="example.com",
            title="Example source",
            status=SourceStatus.EXTRACTED,
            extracted_text=(
                "Apple was founded in 1976. Apple is headquartered in Cupertino, California. "
                "Apple makes the iPhone."
            ),
        )
        db.add(source)
        await db.flush()
        source.chunks = [
            SourceChunk(
                chunk_index=0,
                text="Apple was founded in 1976.",
                char_start=0,
                char_end=25,
                page_start=None,
                page_end=None,
            ),
            SourceChunk(
                chunk_index=1,
                text="Apple is headquartered in Cupertino, California.",
                char_start=26,
                char_end=74,
                page_start=None,
                page_end=None,
            ),
            SourceChunk(
                chunk_index=2,
                text="Apple makes the iPhone.",
                char_start=75,
                char_end=98,
                page_start=None,
                page_end=None,
            ),
        ]
        await db.commit()
        await db.refresh(source)
        return source, True

    monkeypatch.setattr(source_ingestion, "submit_source", fake_submit_source)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_claim_provider] = override_provider
    transport = httpx2.ASGITransport(app=app)
    context = VerificationContext(app=app, client=None, session_factory=session_factory)  # type: ignore[arg-type]

    def set_provider(provider: ScriptedProvider | None) -> ScriptedProvider | None:
        holder["provider"] = provider
        context.provider = provider
        return provider

    context.use_provider = set_provider  # type: ignore[attr-defined]
    try:
        async with httpx2.AsyncClient(transport=transport, base_url="http://testserver") as client:
            context.client = client
            yield context
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_claim_provider, None)
        if context.tracked_user_ids:
            async with session_factory() as session:
                await session.execute(delete(User).where(User.id.in_(context.tracked_user_ids)))
                await session.commit()
        await engine.dispose()


async def test_verification_end_to_end_all_verdicts_history_and_claim_detail(
    ctx: VerificationContext,
) -> None:
    _user_id, token = await ctx.register()
    provider = ScriptedProvider(
        [
            CLAIM_EXTRACTION_RESPONSE,  # claim extraction
            {  # claim 1 supported
                "verdict": "SUPPORTED",
                "confidence": 0.95,
                "explanation": "The source states Apple was founded in 1976.",
                "evidence": [
                    {
                        "passage_index": 0,
                        "stance": "SUPPORTS",
                        "quote_text": "Apple was founded in 1976.",
                    }
                ],
            },
            {  # claim 2 contradicted
                "verdict": "CONTRADICTED",
                "confidence": 0.92,
                "explanation": "The source says Cupertino, California, not London.",
                "evidence": [
                    {
                        "passage_index": 0,
                        "stance": "CONTRADICTS",
                        "quote_text": "Apple is headquartered in Cupertino, California.",
                    }
                ],
            },
            {  # claim 3 unsupported by evidence (readable but not found) - model says UNSUPPORTED
                "verdict": "UNSUPPORTED",
                "confidence": 0.7,
                "explanation": (
                    "The source mentions the iPhone but does not establish this exact claim."
                ),
                "evidence": [
                    {
                        "passage_index": 0,
                        "stance": "NEUTRAL",
                        "quote_text": "Apple makes the iPhone.",
                    }
                ],
            },
            {  # claim 4 insufficient
                "verdict": "INSUFFICIENT_EVIDENCE",
                "confidence": 0.8,
                "explanation": "The source does not mention an acquisition of Mars.",
                "evidence": [],
            },
        ]
    )
    ctx.use_provider(provider)  # type: ignore[attr-defined]

    response = await ctx.client.post(
        "/api/v1/verifications",
        headers=ctx.bearer(token),
        json={"text": ANSWER_TEXT, "citation_urls": ["https://example.com/apple"]},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "COMPLETED"
    assert body["claim_count"] == 4
    assert body["supported_count"] == 1
    assert body["contradicted_count"] == 1
    assert body["unsupported_count"] == 1
    assert body["insufficient_count"] == 1
    verdicts = [item["verdict"] for item in body["claim_verifications"]]
    assert verdicts == ["SUPPORTED", "CONTRADICTED", "UNSUPPORTED", "INSUFFICIENT_EVIDENCE"]
    # quotation validation persisted
    assert body["claim_verifications"][0]["evidence_passages"][0]["quote_verified"] is True
    assert (
        body["claim_verifications"][0]["evidence_passages"][0]["quote_text"]
        == "Apple was founded in 1976."
    )

    session_id = body["id"]
    # history
    hist = await ctx.client.get("/api/v1/verifications", headers=ctx.bearer(token))
    assert hist.status_code == 200
    assert hist.json()["total"] == 1
    assert hist.json()["items"][0]["id"] == session_id

    # detail
    detail = await ctx.client.get(f"/api/v1/verifications/{session_id}", headers=ctx.bearer(token))
    assert detail.status_code == 200
    assert detail.json()["original_text"] == ANSWER_TEXT

    # claim evidence endpoint
    claim_verification_id = body["claim_verifications"][0]["id"]
    claim = await ctx.client.get(
        f"/api/v1/verifications/{session_id}/claims/{claim_verification_id}",
        headers=ctx.bearer(token),
    )
    assert claim.status_code == 200
    assert claim.json()["verdict"] == "SUPPORTED"


async def test_verification_rejects_invalid_url_and_requires_auth(ctx: VerificationContext) -> None:
    no_auth = await ctx.client.post(
        "/api/v1/verifications", json={"text": "hi", "citation_urls": []}
    )
    assert no_auth.status_code == 401

    _user_id, token = await ctx.register()
    bad = await ctx.client.post(
        "/api/v1/verifications",
        headers=ctx.bearer(token),
        json={"text": "hi", "citation_urls": ["ftp://bad"]},
    )
    assert bad.status_code == 422


async def test_verification_ownership_enforced(
    ctx: VerificationContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    _u1, token1 = await ctx.register()
    _u2, token2 = await ctx.register()
    provider = ScriptedProvider(
        [
            {
                "claims": [{"sentence_index": 0, "text": "Apple was founded in 1976."}],
                "non_verifiable": [],
            },
            {
                "verdict": "INSUFFICIENT_EVIDENCE",
                "confidence": 0.2,
                "explanation": "No readable evidence.",
                "evidence": [],
            },
        ]
    )
    ctx.use_provider(provider)  # type: ignore[attr-defined]

    async def fake_failed_source(db: AsyncSession, _settings: Any, user: User, url: str):  # type: ignore[no-untyped-def]
        source = Source(
            user_id=user.id,
            original_url=url,
            normalized_url=str(url).rstrip("/"),
            final_url=url,
            domain="example.com",
            status=SourceStatus.FAILED,
            error_message="timeout",
        )
        db.add(source)
        await db.commit()
        await db.refresh(source)
        return source, True

    monkeypatch.setattr(source_ingestion, "submit_source", fake_failed_source)
    created = await ctx.client.post(
        "/api/v1/verifications",
        headers=ctx.bearer(token1),
        json={"text": "Apple was founded in 1976 [1].", "citation_urls": ["https://example.com/a"]},
    )
    assert created.status_code == 201
    session_id = created.json()["id"]

    other = await ctx.client.get(f"/api/v1/verifications/{session_id}", headers=ctx.bearer(token2))
    assert other.status_code == 404

    missing_claim = await ctx.client.get(
        f"/api/v1/verifications/{session_id}/claims/{created.json()['claim_verifications'][0]['id']}",
        headers=ctx.bearer(token2),
    )
    assert missing_claim.status_code == 404
