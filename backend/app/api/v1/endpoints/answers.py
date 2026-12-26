"""Atomic claim extraction endpoints: submit, list, detail, and claim detail."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies import (
    ClaimProviderDep,
    CurrentUserDep,
    DbSessionDep,
    SettingsDep,
)
from app.core.logging import get_logger
from app.schemas.claim import (
    AnswerCreateRequest,
    AnswerDetailResponse,
    AnswerListResponse,
    AnswerSummaryResponse,
    ClaimDetailResponse,
    ClaimResponse,
)
from app.services import claim_extraction
from app.services.claim_extraction import AnswerInputError

router = APIRouter(prefix="/answers", tags=["claims"])
logger = get_logger(__name__)


@router.post(
    "",
    response_model=AnswerDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit an AI-generated answer for atomic claim extraction",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated."},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"description": "Invalid or empty answer."},
    },
)
async def create_answer(
    payload: AnswerCreateRequest,
    current_user: CurrentUserDep,
    db: DbSessionDep,
    settings: SettingsDep,
    provider: ClaimProviderDep,
) -> AnswerDetailResponse:
    try:
        answer = await claim_extraction.submit_answer(
            db,
            settings,
            provider,
            current_user,
            payload.text,
        )
    except AnswerInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    logger.info(
        "claim_extraction.submitted",
        answer_id=str(answer.id),
        user_id=str(current_user.id),
        status=answer.status.value,
        claim_count=answer.claim_count,
    )
    return AnswerDetailResponse.model_validate(answer)


@router.get(
    "",
    response_model=AnswerListResponse,
    summary="List the current user's previous claim extractions",
    responses={status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated."}},
)
async def list_answers(
    current_user: CurrentUserDep,
    db: DbSessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> AnswerListResponse:
    rows, total = await claim_extraction.list_answers(
        db,
        current_user.id,
        limit=limit,
        offset=offset,
    )
    return AnswerListResponse(
        items=[AnswerSummaryResponse.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{answer_id}",
    response_model=AnswerDetailResponse,
    summary="Get an owned answer extraction with ordered claims and citations",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated."},
        status.HTTP_404_NOT_FOUND: {"description": "Answer not found."},
    },
)
async def get_answer(
    answer_id: UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> AnswerDetailResponse:
    answer = await claim_extraction.get_owned_answer(db, current_user.id, answer_id)
    if answer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Answer not found.",
        )
    return AnswerDetailResponse.model_validate(answer)


@router.get(
    "/{answer_id}/claims/{claim_id}",
    response_model=ClaimDetailResponse,
    summary="Get one owned claim with its citation associations",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated."},
        status.HTTP_404_NOT_FOUND: {"description": "Answer or claim not found."},
    },
)
async def get_claim(
    answer_id: UUID,
    claim_id: UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> ClaimDetailResponse:
    claim = await claim_extraction.get_owned_claim(
        db,
        current_user.id,
        answer_id,
        claim_id,
    )
    if claim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Claim not found.",
        )
    payload = ClaimResponse.model_validate(claim).model_dump()
    return ClaimDetailResponse(answer_id=claim.answer_id, **payload)
