"""Research mode endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies import ClaimProviderDep, CurrentUserDep, DbSessionDep, SettingsDep
from app.core.logging import get_logger
from app.models.research import ResearchSession
from app.models.verification import VerificationSession
from app.providers import create_search_provider
from app.schemas.research import (
    ResearchCreateRequest,
    ResearchDetailResponse,
    ResearchListResponse,
    ResearchSummaryResponse,
)
from app.schemas.verification import (
    ClaimVerificationResponse,
    EvidencePassageResponse,
    VerificationDetailResponse,
)
from app.services import research_engine

router = APIRouter(prefix="/research", tags=["research"])
logger = get_logger(__name__)


def _verification_detail(session: VerificationSession | None) -> VerificationDetailResponse | None:
    if session is None:
        return None
    answer = session.answer
    return VerificationDetailResponse(
        id=session.id,
        answer_id=session.answer_id,
        status=session.status,
        claim_count=session.claim_count,
        supported_count=session.supported_count,
        contradicted_count=session.contradicted_count,
        unsupported_count=session.unsupported_count,
        insufficient_count=session.insufficient_count,
        error_code=session.error_code,
        error_message=session.error_message,
        created_at=session.created_at,
        updated_at=session.updated_at,
        completed_at=session.completed_at,
        answer_preview=answer.text_preview if answer else None,
        original_text=answer.original_text if answer else "",
        claim_verifications=[
            ClaimVerificationResponse(
                id=cv.id,
                claim_id=cv.claim_id,
                claim_index=cv.claim_index,
                claim_text=cv.claim.text,
                verdict=cv.verdict,
                confidence=cv.confidence,
                explanation=cv.explanation,
                citation_summary=cv.citation_summary,
                evidence_passages=[
                    EvidencePassageResponse.model_validate(ep) for ep in cv.evidence_passages
                ],
            )
            for cv in session.claim_verifications
        ],
    )


def _summary(session: ResearchSession) -> ResearchSummaryResponse:
    return ResearchSummaryResponse(
        id=session.id,
        question=session.question,
        status=session.status,
        draft_answer=session.draft_answer,
        source_urls=session.source_urls or [],
        verification_session_id=session.verification_session_id,
        error_code=session.error_code,
        error_message=session.error_message,
        created_at=session.created_at,
        updated_at=session.updated_at,
        completed_at=session.completed_at,
    )


def _detail(session: ResearchSession) -> ResearchDetailResponse:
    return ResearchDetailResponse(
        **_summary(session).model_dump(),
        search_results=session.search_results or [],
        verification=_verification_detail(session.verification_session),
    )


@router.post("", response_model=ResearchDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_research(
    payload: ResearchCreateRequest,
    current_user: CurrentUserDep,
    db: DbSessionDep,
    settings: SettingsDep,
    provider: ClaimProviderDep,
) -> ResearchDetailResponse:
    search_provider = create_search_provider(settings)
    session = await research_engine.submit_research(
        db,
        settings,
        provider,
        search_provider,
        current_user,
        question=payload.question,
    )
    logger.info(
        "research.created",
        session_id=str(session.id),
        user_id=str(current_user.id),
        status=session.status.value,
    )
    # Reload with full verification detail.
    loaded = await research_engine.get_owned_research_session(db, current_user.id, session.id)
    return _detail(loaded or session)


@router.get("", response_model=ResearchListResponse)
async def list_research(
    current_user: CurrentUserDep,
    db: DbSessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ResearchListResponse:
    rows, total = await research_engine.list_research_sessions(
        db, current_user.id, limit=limit, offset=offset
    )
    return ResearchListResponse(
        items=[_summary(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get("/{session_id}", response_model=ResearchDetailResponse)
async def get_research(
    session_id: UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> ResearchDetailResponse:
    session = await research_engine.get_owned_research_session(db, current_user.id, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Research session not found."
        )
    return _detail(session)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_research(
    session_id: UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> None:
    deleted = await research_engine.delete_owned_research_session(db, current_user.id, session_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Research session not found."
        )
