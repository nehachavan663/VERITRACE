"""Citation verification endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies import ClaimProviderDep, CurrentUserDep, DbSessionDep, SettingsDep
from app.core.logging import get_logger
from app.models.verification import VerificationSession
from app.schemas.verification import (
    ClaimVerificationResponse,
    EvidencePassageResponse,
    VerificationCreateRequest,
    VerificationDetailResponse,
    VerificationListResponse,
    VerificationSummaryResponse,
)
from app.services import verification_engine
from app.services.verification_engine import VerificationInputError

router = APIRouter(prefix="/verifications", tags=["verifications"])
logger = get_logger(__name__)


def _to_detail(session: VerificationSession) -> VerificationDetailResponse:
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


def _to_summary(session: VerificationSession) -> VerificationSummaryResponse:
    answer = session.answer
    return VerificationSummaryResponse(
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
    )


@router.post(
    "",
    response_model=VerificationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit an answer and citations for verification",
)
async def create_verification(
    payload: VerificationCreateRequest,
    current_user: CurrentUserDep,
    db: DbSessionDep,
    settings: SettingsDep,
    provider: ClaimProviderDep,
) -> VerificationDetailResponse:
    try:
        session = await verification_engine.submit_verification(
            db,
            settings,
            provider,
            provider,
            current_user,
            original_text=payload.text,
            citation_urls=payload.citation_urls,
        )
    except VerificationInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    logger.info(
        "verification.created",
        session_id=str(session.id),
        user_id=str(current_user.id),
        status=session.status.value,
        claim_count=session.claim_count,
    )
    return _to_detail(session)


@router.get("", response_model=VerificationListResponse, summary="List verification history")
async def list_verifications(
    current_user: CurrentUserDep,
    db: DbSessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> VerificationListResponse:
    rows, total = await verification_engine.list_verifications(
        db, current_user.id, limit=limit, offset=offset
    )
    return VerificationListResponse(
        items=[_to_summary(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{session_id}",
    response_model=VerificationDetailResponse,
    summary="Get verification results",
)
async def get_verification(
    session_id: UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> VerificationDetailResponse:
    session = await verification_engine.get_owned_verification(db, current_user.id, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification not found.")
    return _to_detail(session)


@router.get(
    "/{session_id}/claims/{claim_verification_id}",
    response_model=ClaimVerificationResponse,
    summary="Get individual claim evidence",
)
async def get_claim_verification(
    session_id: UUID,
    claim_verification_id: UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> ClaimVerificationResponse:
    cv = await verification_engine.get_owned_claim_verification(
        db, current_user.id, session_id, claim_verification_id
    )
    if cv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Claim verification not found."
        )
    return ClaimVerificationResponse(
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


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_verification(
    session_id: UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> None:
    deleted = await verification_engine.delete_owned_verification(db, current_user.id, session_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification not found.")
