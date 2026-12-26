"""Liveness and readiness endpoints.

``/health`` confirms the process is running; ``/health/ready`` also verifies
PostgreSQL connectivity so deployments can decide whether to send traffic.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.db.session import check_database_connection
from app.schemas.health import HealthResponse, ReadinessChecks, ReadinessResponse

router = APIRouter(prefix="/health", tags=["health"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


async def database_ready() -> bool:
    """Dependency wrapper so tests can override the readiness probe."""
    return await check_database_connection()


DatabaseReadyDep = Annotated[bool, Depends(database_ready)]


@router.get(
    "",
    response_model=HealthResponse,
    summary="Liveness check",
)
async def health(settings: SettingsDep) -> HealthResponse:
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness check (includes PostgreSQL)",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "The API is running but a dependency is unavailable.",
        }
    },
)
async def readiness(
    response: Response,
    settings: SettingsDep,
    db_ok: DatabaseReadyDep,
) -> ReadinessResponse:
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            service=settings.app_name,
            checks=ReadinessChecks(database="unavailable"),
        )
    return ReadinessResponse(
        status="ready",
        service=settings.app_name,
        checks=ReadinessChecks(database="ok"),
    )
