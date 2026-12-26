"""PostgreSQL-backed tests for source ingestion endpoints and ownership."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.db.session import get_db
from app.models.source import Source, SourceStatus
from app.models.source_chunk import SourceChunk
from app.models.user import User
from app.services import source_ingestion
from app.services.fetcher import FetchedDocument, FetchError
from app.services.source_url import NormalizedSourceURL
from tests.helpers import build_pdf
from tests.integration.conftest import resolve_test_database_url

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_DB_TESTS") != "1",
        reason="Set RUN_DB_TESTS=1 and a reachable DATABASE_URL to run database tests.",
    ),
]

PASSWORD = "source-test-password-123"
ARTICLE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Reservoir Levels Report</title>
  <meta name="author" content="Ada Lovelace">
  <meta property="article:published_time" content="2024-06-12T08:00:00Z">
  <link rel="canonical" href="https://example.com/articles/resevoir">
</head>
<body>
  <nav>Home About Contact</nav>
  <article>
    <h1>Reservoir Levels Report</h1>
    <p>The northern reservoir held 82 percent of its capacity at the end of June 2024.</p>
    <p>Measurements were verified by two independent hydrological stations.</p>
  </article>
  <footer>Copyright Example</footer>
</body>
</html>
"""


@dataclass
class SourceContext:
    client: httpx2.AsyncClient
    session_factory: async_sessionmaker[AsyncSession]
    tracked_user_ids: list[UUID] = field(default_factory=list)

    @staticmethod
    def bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    async def register(self) -> tuple[UUID, str]:
        response = await self.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"source-{uuid4().hex}@source-test.example",
                "password": PASSWORD,
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        user_id = UUID(body["user"]["id"])
        self.tracked_user_ids.append(user_id)
        return user_id, body["access_token"]

    async def guest(self) -> tuple[UUID, str]:
        response = await self.client.post("/api/v1/auth/guest")
        assert response.status_code == 201, response.text
        body = response.json()
        user_id = UUID(body["user"]["id"])
        self.tracked_user_ids.append(user_id)
        return user_id, body["access_token"]


@pytest.fixture
async def sources(app: FastAPI) -> AsyncIterator[SourceContext]:
    engine = create_async_engine(resolve_test_database_url(), poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = httpx2.ASGITransport(app=app)
    context = SourceContext(client=None, session_factory=session_factory)  # type: ignore[arg-type]
    try:
        async with httpx2.AsyncClient(transport=transport, base_url="http://testserver") as client:
            context.client = client
            yield context
    finally:
        app.dependency_overrides.pop(get_db, None)
        if context.tracked_user_ids:
            async with session_factory() as session:
                await session.execute(delete(User).where(User.id.in_(context.tracked_user_ids)))
                await session.commit()
        await engine.dispose()


def html_fetcher(
    calls: list[str] | None = None,
) -> Callable[[NormalizedSourceURL, Settings], Awaitable[FetchedDocument]]:
    async def fake_fetch(url: NormalizedSourceURL, settings: Settings) -> FetchedDocument:
        normalized = str(url.normalized)
        if calls is not None:
            calls.append(normalized)
        return FetchedDocument(
            requested_url=normalized,
            final_url=normalized,
            content_type="text/html",
            charset="utf-8",
            body=ARTICLE_HTML.encode("utf-8"),
        )

    return fake_fetch


async def test_submit_extracts_html_persists_chunks_and_deduplicates(
    sources: SourceContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, token = await sources.register()
    calls: list[str] = []
    monkeypatch.setattr(source_ingestion, "fetch_source", html_fetcher(calls))
    submitted = "https://EXAMPLE.com/articles/reservoir?utm_source=newsletter#top"

    response = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(token),
        json={"url": submitted},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "EXTRACTED"
    assert body["original_url"] == submitted
    assert body["normalized_url"] == "https://example.com/articles/reservoir"
    assert body["final_url"] == "https://example.com/articles/reservoir"
    assert body["domain"] == "example.com"
    assert body["title"] == "Reservoir Levels Report"
    assert body["author"] == "Ada Lovelace"
    assert body["published_date"].startswith("2024-06-12")
    assert body["language"] == "en"
    assert body["canonical_url"] == "https://example.com/articles/resevoir"
    assert body["content_type"] == "text/html"
    assert body["page_count"] is None
    assert body["error_code"] is None
    assert body["error_message"] is None
    assert body["fetched_at"] is not None
    assert body["extracted_at"] is not None
    assert len(body["content_hash"]) == 64
    assert "82 percent" in body["extracted_text"]
    assert body["chunks"]
    for index, chunk in enumerate(body["chunks"]):
        assert chunk["chunk_index"] == index
        assert body["extracted_text"][chunk["char_start"] : chunk["char_end"]] == chunk["text"]
        assert chunk["page_start"] is None
    first_chunk_count = len(body["chunks"])

    async with sources.session_factory() as db:
        source = await db.scalar(
            select(Source).options(selectinload(Source.chunks)).where(Source.id == UUID(body["id"]))
        )
        assert source is not None
        assert source.user_id == user_id
        assert source.status is SourceStatus.EXTRACTED
        assert [chunk.chunk_index for chunk in source.chunks] == list(range(len(source.chunks)))
        assert len(source.chunks) == first_chunk_count

    # Duplicate detection: a different tracking query and host casing normalize
    # to the same URL and return the existing row without another fetch.
    duplicate = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(token),
        json={"url": "https://example.com/articles/reservoir?utm_medium=email"},
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["id"] == body["id"]
    assert calls == ["https://example.com/articles/reservoir"]

    async with sources.session_factory() as db:
        rows = (await db.scalars(select(Source).where(Source.user_id == user_id))).all()
        chunks = (
            await db.scalars(select(SourceChunk).where(SourceChunk.source_id == UUID(body["id"])))
        ).all()
    assert len(rows) == 1
    assert len(chunks) == first_chunk_count

    # List is a lightweight summary; detail includes text and chunks.
    listing = await sources.client.get("/api/v1/sources", headers=sources.bearer(token))
    assert listing.status_code == 200
    listed = listing.json()
    assert listed["total"] == 1
    assert listed["limit"] == 20
    assert listed["offset"] == 0
    assert listed["items"][0]["id"] == body["id"]
    assert "extracted_text" not in listed["items"][0]
    assert "chunks" not in listed["items"][0]

    detail = await sources.client.get(
        f"/api/v1/sources/{body['id']}",
        headers=sources.bearer(token),
    )
    assert detail.status_code == 200
    assert detail.json() == body


async def test_source_endpoints_require_auth_and_enforce_ownership(
    sources: SourceContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(source_ingestion, "fetch_source", html_fetcher())
    owner_id, owner_token = await sources.register()
    other_id, other_token = await sources.register()
    guest_id, guest_token = await sources.guest()

    anonymous_list = await sources.client.get("/api/v1/sources")
    anonymous_create = await sources.client.post(
        "/api/v1/sources",
        json={"url": "https://example.com/article"},
    )
    assert anonymous_list.status_code == 401
    assert anonymous_create.status_code == 401
    assert anonymous_list.json()["error"]["code"] == "unauthorized"

    created = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(owner_token),
        json={"url": "https://example.com/article"},
    )
    assert created.status_code == 201
    source_id = created.json()["id"]

    anonymous_detail = await sources.client.get(f"/api/v1/sources/{source_id}")
    assert anonymous_detail.status_code == 401

    other_detail = await sources.client.get(
        f"/api/v1/sources/{source_id}",
        headers=sources.bearer(other_token),
    )
    assert other_detail.status_code == 404
    assert other_detail.json()["error"]["message"] == "Source not found."

    other_list = await sources.client.get(
        "/api/v1/sources",
        headers=sources.bearer(other_token),
    )
    assert other_list.status_code == 200
    assert other_list.json()["total"] == 0

    guest_create = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(guest_token),
        json={"url": "https://example.com/guest-article"},
    )
    assert guest_create.status_code == 201
    guest_source_id = guest_create.json()["id"]
    guest_detail = await sources.client.get(
        f"/api/v1/sources/{guest_source_id}",
        headers=sources.bearer(guest_token),
    )
    assert guest_detail.status_code == 200

    cross_detail = await sources.client.get(
        f"/api/v1/sources/{guest_source_id}",
        headers=sources.bearer(owner_token),
    )
    assert cross_detail.status_code == 404
    assert owner_id != other_id != guest_id

    # A source row is scoped to the owning user at the database level too.
    async with sources.session_factory() as db:
        owner_row = await db.scalar(select(Source).where(Source.id == UUID(source_id)))
        assert owner_row is not None
        assert owner_row.user_id == owner_id


async def test_invalid_urls_are_rejected_before_fetch_or_database_write(
    sources: SourceContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, token = await sources.register()
    calls: list[str] = []
    monkeypatch.setattr(source_ingestion, "fetch_source", html_fetcher(calls))

    for raw_url, expected in (
        ("", "Enter a URL"),
        ("ftp://example.com/file", "Only http:// and https:// URLs are supported."),
        ("https://user:secret@example.com/", "credentials are not supported"),
        ("https://example.com:99999/", "port is not valid"),
    ):
        response = await sources.client.post(
            "/api/v1/sources",
            headers=sources.bearer(token),
            json={"url": raw_url},
        )
        assert response.status_code == 422, (raw_url, response.text)
        body = response.json()
        assert body["error"]["code"] == "validation_error"
        assert "Traceback" not in response.text
        assert any(
            detail["field"] == "body.url" and expected in detail["message"]
            for detail in body["error"]["details"]
        )

    assert calls == []
    async with sources.session_factory() as db:
        rows = (await db.scalars(select(Source).where(Source.user_id == user_id))).all()
    assert rows == []


async def test_blocked_and_failed_sources_store_clear_errors_and_retry_in_place(
    sources: SourceContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, token = await sources.register()
    calls: list[str] = []

    async def blocked_fetch(url: NormalizedSourceURL, settings: Settings) -> FetchedDocument:
        calls.append(str(url.normalized))
        raise FetchError(
            SourceStatus.BLOCKED,
            "security_rejected",
            "Private, local, and reserved network addresses cannot be fetched.",
        )

    monkeypatch.setattr(source_ingestion, "fetch_source", blocked_fetch)
    blocked = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(token),
        json={"url": "https://internal.example/admin"},
    )
    assert blocked.status_code == 201
    blocked_body = blocked.json()
    assert blocked_body["status"] == "BLOCKED"
    assert blocked_body["error_code"] == "security_rejected"
    assert "Private" in blocked_body["error_message"]
    assert blocked_body["extracted_text"] is None
    assert blocked_body["chunks"] == []
    assert blocked_body["extracted_at"] is None
    source_id = blocked_body["id"]

    # Resubmitting a non-successful URL retries the same row and can recover.
    recover_calls: list[str] = []
    monkeypatch.setattr(source_ingestion, "fetch_source", html_fetcher(recover_calls))
    recovered = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(token),
        json={"url": "https://internal.example/admin"},
    )
    assert recovered.status_code == 200, recovered.text
    recovered_body = recovered.json()
    assert recovered_body["id"] == source_id
    assert recovered_body["status"] == "EXTRACTED"
    assert recovered_body["error_code"] is None
    assert recovered_body["error_message"] is None
    assert recovered_body["chunks"]
    assert recover_calls == ["https://internal.example/admin"]

    async def timeout_fetch(url: NormalizedSourceURL, settings: Settings) -> FetchedDocument:
        raise FetchError(
            SourceStatus.FAILED,
            "timeout",
            "The website took too long to respond.",
        )

    monkeypatch.setattr(source_ingestion, "fetch_source", timeout_fetch)
    timed_out = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(token),
        json={"url": "https://example.com/slow"},
    )
    assert timed_out.status_code == 201
    assert timed_out.json()["status"] == "FAILED"
    assert timed_out.json()["error_code"] == "timeout"
    assert timed_out.json()["error_message"] == "The website took too long to respond."
    assert "Traceback" not in timed_out.text

    async with sources.session_factory() as db:
        rows = (await db.scalars(select(Source).where(Source.user_id == user_id))).all()
        recovered_row = await db.scalar(select(Source).where(Source.id == UUID(source_id)))
    assert len(rows) == 2
    assert recovered_row is not None
    assert recovered_row.status is SourceStatus.EXTRACTED


async def test_empty_html_and_pdf_page_references_are_persisted(
    sources: SourceContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _user_id, token = await sources.register()

    async def empty_fetch(url: NormalizedSourceURL, settings: Settings) -> FetchedDocument:
        return FetchedDocument(
            requested_url=str(url.normalized),
            final_url=str(url.normalized),
            content_type="text/html",
            charset="utf-8",
            body=b"<html><head><title>Empty</title></head><body><div id='app'></div></body></html>",
        )

    monkeypatch.setattr(source_ingestion, "fetch_source", empty_fetch)
    empty = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(token),
        json={"url": "https://example.com/empty"},
    )
    assert empty.status_code == 201
    assert empty.json()["status"] == "FAILED"
    assert empty.json()["error_code"] == "empty_extraction"
    assert empty.json()["chunks"] == []

    pdf_bytes = build_pdf(["First page claim about the dam.", "Second page evidence."])
    pdf_url = "https://example.com/report.pdf"

    async def pdf_fetch(url: NormalizedSourceURL, settings: Settings) -> FetchedDocument:
        return FetchedDocument(
            requested_url=str(url.normalized),
            final_url=pdf_url,
            content_type="application/pdf",
            charset=None,
            body=pdf_bytes,
        )

    monkeypatch.setattr(source_ingestion, "fetch_source", pdf_fetch)
    pdf_response = await sources.client.post(
        "/api/v1/sources",
        headers=sources.bearer(token),
        json={"url": pdf_url},
    )
    assert pdf_response.status_code == 201, pdf_response.text
    pdf_body = pdf_response.json()
    assert pdf_body["status"] == "EXTRACTED"
    assert pdf_body["content_type"] == "application/pdf"
    assert pdf_body["page_count"] == 2
    assert pdf_body["chunks"]
    for chunk in pdf_body["chunks"]:
        assert chunk["page_start"] == 1
        assert chunk["page_end"] == 2
        assert pdf_body["extracted_text"][chunk["char_start"] : chunk["char_end"]] == chunk["text"]
