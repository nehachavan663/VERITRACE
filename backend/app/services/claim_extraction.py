"""Claim extraction orchestration: validation, provider call, and persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.core.logging import get_logger
from app.models.answer import Answer, AnswerStatus
from app.models.claim import Claim, ClaimCitation
from app.models.source import Source
from app.models.user import User
from app.providers.base import StructuredLLMProvider
from app.services.claim_engine import ClaimExtractionError, ClaimExtractionPlan, extract_claim_plan
from app.services.source_url import SourceURLValidationError, normalize_source_url

logger = get_logger(__name__)


class AnswerInputError(ValueError):
    """Raised when a submitted answer violates configured input limits."""


async def _load_answer(db: AsyncSession, answer_id: UUID) -> Answer:
    answer = await db.scalar(
        select(Answer)
        .options(selectinload(Answer.claims).selectinload(Claim.citations))
        .where(Answer.id == answer_id)
        .execution_options(populate_existing=True)
    )
    if answer is None:  # pragma: no cover - the row was just committed
        raise RuntimeError("Answer disappeared after persistence.")
    return answer


async def _persist_failure(
    db: AsyncSession,
    answer: Answer,
    *,
    code: str,
    message: str,
) -> Answer:
    await db.execute(delete(Claim).where(Claim.answer_id == answer.id))
    answer.status = AnswerStatus.FAILED
    answer.error_code = code
    answer.error_message = message[:500]
    answer.claim_count = 0
    answer.non_verifiable_statements = []
    answer.extracted_at = None
    await db.commit()
    return await _load_answer(db, answer.id)


async def _resolve_source_links(
    db: AsyncSession,
    user_id: UUID,
    plan: ClaimExtractionPlan,
) -> tuple[dict[str, str], dict[str, UUID]]:
    """Map citation URLs to normalized URLs and existing owned source rows."""
    normalized_by_url: dict[str, str] = {}
    for claim in plan.claims:
        for citation in claim.citations:
            if not citation.source_url or citation.source_url in normalized_by_url:
                continue
            try:
                normalized_by_url[citation.source_url] = normalize_source_url(
                    citation.source_url
                ).normalized
            except SourceURLValidationError:
                continue
    if not normalized_by_url:
        return normalized_by_url, {}
    normalized_urls = set(normalized_by_url.values())
    rows = (
        await db.execute(
            select(Source.normalized_url, Source.id).where(
                Source.user_id == user_id,
                Source.normalized_url.in_(normalized_urls),
            )
        )
    ).all()
    source_by_normalized = {normalized: source_id for normalized, source_id in rows}
    return normalized_by_url, source_by_normalized


async def submit_answer(
    db: AsyncSession,
    settings: Settings,
    provider: StructuredLLMProvider | None,
    user: User,
    original_text: str,
) -> Answer:
    """Persist a submitted answer, run one extraction call, and save claims.

    Provider, timeout, malformed-output, and incomplete-result failures are
    persisted as ``FAILED`` answers with safe error details. They are never
    represented as successful extractions.
    """
    if not original_text.strip():
        raise AnswerInputError("Paste an answer to extract claims from.")
    if len(original_text) > settings.claim_max_answer_chars:
        raise AnswerInputError(
            f"Answer must be at most {settings.claim_max_answer_chars:,} characters."
        )

    answer = Answer(
        user_id=user.id,
        original_text=original_text,
        status=AnswerStatus.PENDING,
    )
    db.add(answer)
    await db.commit()
    await db.refresh(answer)

    answer.status = AnswerStatus.EXTRACTING
    answer.provider = settings.llm_provider
    answer.model = settings.llm_model
    await db.commit()

    try:
        plan = await extract_claim_plan(provider, settings, original_text)
    except ClaimExtractionError as exc:
        failed = await _persist_failure(
            db,
            answer,
            code=exc.code,
            message=exc.message,
        )
        logger.info(
            "claim_extraction.finished",
            answer_id=str(failed.id),
            user_id=str(user.id),
            status=failed.status.value,
            error_code=failed.error_code,
        )
        return failed
    except Exception:
        logger.exception(
            "claim_extraction.unexpected_error",
            answer_id=str(answer.id),
            user_id=str(user.id),
        )
        failed = await _persist_failure(
            db,
            answer,
            code="extraction_failed",
            message="Claim extraction could not be completed because of an unexpected error.",
        )
        logger.info(
            "claim_extraction.finished",
            answer_id=str(failed.id),
            user_id=str(user.id),
            status=failed.status.value,
            error_code=failed.error_code,
        )
        return failed

    try:
        normalized_by_url, source_by_normalized = await _resolve_source_links(db, user.id, plan)
        for claim_index, draft in enumerate(plan.claims):
            claim = Claim(
                answer_id=answer.id,
                claim_index=claim_index,
                text=draft.text,
                sentence_index=draft.sentence_index,
                char_start=draft.char_start,
                char_end=draft.char_end,
                citation_status=draft.citation_status,
            )
            for citation_index, citation_draft in enumerate(draft.citations):
                normalized = (
                    normalized_by_url.get(citation_draft.source_url)
                    if citation_draft.source_url
                    else None
                )
                source_id = source_by_normalized.get(normalized) if normalized else None
                claim.citations.append(
                    ClaimCitation(
                        citation_index=citation_index,
                        marker=citation_draft.marker,
                        marker_type=citation_draft.marker_type,
                        reference_key=citation_draft.reference_key,
                        source_url=citation_draft.source_url,
                        source_id=source_id,
                        association_status=citation_draft.association_status,
                        ambiguity_reason=citation_draft.ambiguity_reason,
                    )
                )
            db.add(claim)

        answer.status = AnswerStatus.EXTRACTED
        answer.claim_count = len(plan.claims)
        answer.non_verifiable_statements = [
            {
                "text": draft.text,
                "sentence_index": draft.sentence_index,
                "char_start": draft.char_start,
                "char_end": draft.char_end,
                "reason": draft.reason,
            }
            for draft in plan.non_verifiable
        ]
        answer.error_code = None
        answer.error_message = None
        answer.extracted_at = datetime.now(UTC)
        answer.updated_at = datetime.now(UTC)
        await db.commit()
        finished = await _load_answer(db, answer.id)
    except Exception:
        await db.rollback()
        logger.exception(
            "claim_extraction.persistence_error",
            answer_id=str(answer.id),
            user_id=str(user.id),
        )
        raise

    logger.info(
        "claim_extraction.finished",
        answer_id=str(finished.id),
        user_id=str(user.id),
        status=finished.status.value,
        claim_count=finished.claim_count,
        non_verifiable_count=len(finished.non_verifiable_statements),
        provider=finished.provider,
        model=finished.model,
    )
    return finished


async def list_answers(
    db: AsyncSession,
    user_id: UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Answer], int]:
    total = await db.scalar(
        select(func.count()).select_from(Answer).where(Answer.user_id == user_id)
    )
    rows = (
        await db.scalars(
            select(Answer)
            .where(Answer.user_id == user_id)
            .order_by(Answer.created_at.desc(), Answer.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return list(rows), int(total or 0)


async def get_owned_answer(
    db: AsyncSession,
    user_id: UUID,
    answer_id: UUID,
) -> Answer | None:
    return await db.scalar(
        select(Answer)
        .options(selectinload(Answer.claims).selectinload(Claim.citations))
        .where(Answer.id == answer_id, Answer.user_id == user_id)
    )


async def get_owned_claim(
    db: AsyncSession,
    user_id: UUID,
    answer_id: UUID,
    claim_id: UUID,
) -> Claim | None:
    return await db.scalar(
        select(Claim)
        .join(Answer, Claim.answer_id == Answer.id)
        .options(selectinload(Claim.citations))
        .where(
            Claim.id == claim_id,
            Claim.answer_id == answer_id,
            Answer.user_id == user_id,
        )
    )
