"""Source ingestion endpoints: submit, list, and read owned sources."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.dependencies import (
    CurrentUserDep,
    DbSessionDep,
    SettingsDep,
)
from app.core.logging import get_logger
from app.schemas.source import (
    SourceCreateRequest,
    SourceDetailResponse,
    SourceListResponse,
    SourceSummaryResponse,
)
from app.services import source_ingestion
from app.services.source_url import SourceURLValidationError

router = APIRouter(prefix="/sources", tags=["sources"])
logger = get_logger(__name__)


@router.post(
    "",
    response_model=SourceDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a URL for extraction",
    responses={
        status.HTTP_200_OK: {
            "description": "The URL was already stored; the existing source is returned."
        },
        status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated."},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"description": "Invalid or unsupported URL."},
    },
)
async def create_source(
    payload: SourceCreateRequest,
    response: Response,
    current_user: CurrentUserDep,
    db: DbSessionDep,
    settings: SettingsDep,
) -> SourceDetailResponse:
    try:
        source, created = await source_ingestion.submit_source(
            db,
            settings,
            current_user,
            payload.url,
        )
    except SourceURLValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    if not created:
        response.status_code = status.HTTP_200_OK
    logger.info(
        "source.submitted",
        source_id=str(source.id),
        user_id=str(current_user.id),
        created=created,
        status=source.status.value,
    )
    return SourceDetailResponse.model_validate(source)


@router.get(
    "",
    response_model=SourceListResponse,
    summary="List the current user's submitted sources",
    responses={status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated."}},
)
async def list_sources(
    current_user: CurrentUserDep,
    db: DbSessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> SourceListResponse:
    rows, total = await source_ingestion.list_sources(
        db,
        current_user.id,
        limit=limit,
        offset=offset,
    )
    return SourceListResponse(
        items=[SourceSummaryResponse.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{source_id}",
    response_model=SourceDetailResponse,
    summary="Get an owned source with extracted text and chunks",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated."},
        status.HTTP_404_NOT_FOUND: {"description": "Source not found."},
    },
)
async def get_source(
    source_id: UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> SourceDetailResponse:
    source = await source_ingestion.get_owned_source(db, current_user.id, source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Source not found.",
        )
    return SourceDetailResponse.model_validate(source)
