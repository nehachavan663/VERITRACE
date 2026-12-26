"""Source ingestion orchestration: persistence, fetching, extraction, chunking."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.logging import get_logger
from app.models.source import Source, SourceStatus
from app.models.source_chunk import SourceChunk
from app.models.user import User
from app.services.extractor import ExtractedDocument, ExtractionError, extract_document
from app.services.fetcher import FetchedDocument, FetchError, fetch_source
from app.services.source_url import normalize_source_url, url_domain

logger = get_logger(__name__)

_RETRYABLE_STATUSES = {
    SourceStatus.FAILED,
    SourceStatus.UNSUPPORTED,
    SourceStatus.BLOCKED,
}
_COMPLETED_STATUSES = {
    SourceStatus.EXTRACTED,
    SourceStatus.PARTIALLY_EXTRACTED,
}


async def _load_source(db: AsyncSession, source_id: UUID) -> Source:
    source = await db.scalar(
        select(Source)
        .options(selectinload(Source.chunks))
        .where(Source.id == source_id)
        .execution_options(populate_existing=True)
    )
    if source is None:  # pragma: no cover - the row was just committed
        raise RuntimeError("Source disappeared after persistence.")
    return source


async def _clear_chunks(db: AsyncSession, source: Source) -> None:
    await db.execute(delete(SourceChunk).where(SourceChunk.source_id == source.id))
    db.expire(source, ["chunks"])


def _reset_source(source: Source, normalized: str) -> None:
    source.status = SourceStatus.PENDING
    source.normalized_url = normalized
    source.final_url = None
    source.content_type = None
    source.title = None
    source.author = None
    source.published_date = None
    source.language = None
    source.canonical_url = None
    source.site_name = None
    source.extracted_text = None
    source.content_hash = None
    source.page_count = None
    source.fetched_at = None
    source.extracted_at = None
    source.error_code = None
    source.error_message = None


async def _persist_extraction(
    db: AsyncSession,
    source: Source,
    document: FetchedDocument,
    extracted: ExtractedDocument,
    fetched_at: datetime,
    extracted_at: datetime,
) -> Source:
    await _clear_chunks(db, source)
    source.final_url = document.final_url
    source.domain = url_domain(document.final_url, fallback=source.domain)
    source.content_type = extracted.content_type
    source.title = extracted.title
    source.author = extracted.author
    source.published_date = extracted.published_date
    source.language = extracted.language
    source.canonical_url = extracted.canonical_url
    source.site_name = extracted.site_name
    source.extracted_text = extracted.text
    source.content_hash = extracted.content_hash
    source.page_count = extracted.page_count
    source.status = extracted.status
    source.error_code = extracted.error_code
    source.error_message = extracted.error_message
    source.fetched_at = fetched_at
    source.extracted_at = extracted_at

    for index, chunk in enumerate(extracted.chunks):
        db.add(
            SourceChunk(
                source_id=source.id,
                chunk_index=index,
                text=chunk.text,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
            )
        )
    await db.commit()
    return await _load_source(db, source.id)


async def _persist_failure(
    db: AsyncSession,
    source: Source,
    *,
    status: SourceStatus,
    code: str,
    message: str,
    final_url: str | None = None,
    fetched_at: datetime | None = None,
    content_type: str | None = None,
) -> Source:
    await _clear_chunks(db, source)
    source.status = status
    source.error_code = code
    source.error_message = message[:500]
    source.extracted_text = None
    source.content_hash = None
    source.page_count = None
    source.extracted_at = None
    if final_url is not None:
        source.final_url = final_url
        source.domain = url_domain(final_url, fallback=source.domain)
    if fetched_at is not None:
        source.fetched_at = fetched_at
    if content_type is not None:
        source.content_type = content_type
    await db.commit()
    return await _load_source(db, source.id)


async def submit_source(
    db: AsyncSession,
    settings: Settings,
    user: User,
    raw_url: str,
) -> tuple[Source, bool]:
    """Create or retry a source and synchronously ingest it.

    Returns ``(source, created)``. Submitting an already extracted URL returns
    the existing row without another fetch. A previously failed, unsupported,
    or blocked URL is retried in place, preserving ownership and deduplication.
    """
    normalized = normalize_source_url(raw_url)

    existing = await db.scalar(
        select(Source)
        .options(selectinload(Source.chunks))
        .where(Source.user_id == user.id, Source.normalized_url == normalized.normalized)
    )
    created = False
    if existing is not None:
        if existing.status not in _RETRYABLE_STATUSES:
            return existing, False
        await _clear_chunks(db, existing)
        _reset_source(existing, normalized.normalized)
        existing.original_url = normalized.original
        existing.domain = normalized.domain
        await db.commit()
        source = existing
    else:
        source = Source(
            user_id=user.id,
            original_url=normalized.original,
            normalized_url=normalized.normalized,
            domain=normalized.domain,
            status=SourceStatus.PENDING,
        )
        db.add(source)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            concurrent = await db.scalar(
                select(Source)
                .options(selectinload(Source.chunks))
                .where(
                    Source.user_id == user.id,
                    Source.normalized_url == normalized.normalized,
                )
            )
            if concurrent is None:  # pragma: no cover - defensive
                raise
            return concurrent, False
        created = True
        await db.refresh(source)

    source.status = SourceStatus.FETCHING
    await db.commit()

    try:
        document = await fetch_source(normalized, settings)
    except FetchError as exc:
        failed = await _persist_failure(
            db,
            source,
            status=exc.status,
            code=exc.code,
            message=exc.message,
            final_url=exc.final_url,
        )
        logger.info(
            "source.ingestion_finished",
            source_id=str(failed.id),
            user_id=str(user.id),
            status=failed.status.value,
            error_code=failed.error_code,
            domain=failed.domain,
        )
        return failed, created
    except Exception:
        logger.exception(
            "source.fetch_unexpected_error",
            source_id=str(source.id),
            user_id=str(user.id),
        )
        failed = await _persist_failure(
            db,
            source,
            status=SourceStatus.FAILED,
            code="fetch_failed",
            message="The website could not be fetched because of an unexpected error.",
        )
        return failed, created

    fetched_at = datetime.now(UTC)
    source.final_url = document.final_url
    source.content_type = document.content_type or None
    source.fetched_at = fetched_at

    try:
        extracted = await run_in_threadpool(extract_document, document, settings)
    except ExtractionError as exc:
        failed = await _persist_failure(
            db,
            source,
            status=exc.status,
            code=exc.code,
            message=exc.message,
            final_url=document.final_url,
            fetched_at=fetched_at,
            content_type=document.content_type or None,
        )
    except Exception:
        logger.exception(
            "source.extraction_unexpected_error",
            source_id=str(source.id),
            user_id=str(user.id),
            error_type="unexpected",
        )
        failed = await _persist_failure(
            db,
            source,
            status=SourceStatus.FAILED,
            code="extraction_failed",
            message="The source could not be processed because of an unexpected error.",
            final_url=document.final_url,
            fetched_at=fetched_at,
            content_type=document.content_type or None,
        )
    else:
        try:
            finished = await _persist_extraction(
                db,
                source,
                document,
                extracted,
                fetched_at,
                datetime.now(UTC),
            )
        except Exception:
            await db.rollback()
            logger.exception(
                "source.persistence_unexpected_error",
                source_id=str(source.id),
                user_id=str(user.id),
            )
            raise
        logger.info(
            "source.ingestion_finished",
            source_id=str(finished.id),
            user_id=str(user.id),
            status=finished.status.value,
            chunk_count=len(extracted.chunks),
            domain=finished.domain,
        )
        return finished, created

    logger.info(
        "source.ingestion_finished",
        source_id=str(failed.id),
        user_id=str(user.id),
        status=failed.status.value,
        error_code=failed.error_code,
        domain=failed.domain,
    )
    return failed, created


async def list_sources(
    db: AsyncSession,
    user_id: UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Source], int]:
    total = await db.scalar(
        select(func.count()).select_from(Source).where(Source.user_id == user_id)
    )
    rows = (
        await db.scalars(
            select(Source)
            .where(Source.user_id == user_id)
            .order_by(Source.created_at.desc(), Source.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return list(rows), int(total or 0)


async def get_owned_source(
    db: AsyncSession,
    user_id: UUID,
    source_id: UUID,
) -> Source | None:
    return await db.scalar(
        select(Source)
        .options(selectinload(Source.chunks))
        .where(Source.id == source_id, Source.user_id == user_id)
    )
