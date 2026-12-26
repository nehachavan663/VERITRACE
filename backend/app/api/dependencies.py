"""Shared FastAPI dependencies, including authenticated-session resolution."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.security import TokenError, decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.models.user_session import UserSession
from app.providers import StructuredLLMProvider, create_llm_provider

bearer_scheme = HTTPBearer(
    auto_error=False,
    description="VERITRACE JWT access token returned by register, login, or guest.",
)

DbSessionDep = Annotated[AsyncSession, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_claim_provider(settings: SettingsDep) -> StructuredLLMProvider | None:
    """Return the configured LLM provider, or ``None`` if no key is set."""
    return create_llm_provider(settings)


ClaimProviderDep = Annotated[StructuredLLMProvider | None, Depends(get_claim_provider)]


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_session(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSessionDep,
    settings: SettingsDep,
) -> UserSession:
    """Resolve and validate the active server-side session behind a bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Not authenticated.")

    try:
        claims = decode_access_token(credentials.credentials, settings)
    except TokenError as exc:
        raise _unauthorized("Invalid or expired access token.") from exc

    session = await db.scalar(
        select(UserSession)
        .options(selectinload(UserSession.user))
        .where(UserSession.id == claims.session_id)
    )
    now = datetime.now(UTC)
    if (
        session is None
        or session.user_id != claims.user_id
        or session.revoked_at is not None
        or session.expires_at <= now
        or claims.expires_at <= now
    ):
        raise _unauthorized("Invalid or expired access token.")

    return session


CurrentSessionDep = Annotated[UserSession, Depends(get_current_session)]


async def get_current_user(session: CurrentSessionDep) -> User:
    """Return the authenticated user (registered account or guest)."""
    return session.user


CurrentUserDep = Annotated[User, Depends(get_current_user)]
