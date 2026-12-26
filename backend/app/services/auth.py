"""Authentication service: accounts, guest identities, and revocable sessions."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.models.user_session import UserSession


class EmailAlreadyRegisteredError(Exception):
    """Raised when registration targets an email that already has an account."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials do not match an account."""


@dataclass(frozen=True, slots=True)
class AuthResult:
    """A newly issued session plus the serializable auth response fields."""

    user: User
    access_token: str
    expires_in: int


async def _issue_session(db: AsyncSession, user: User, settings: Settings) -> AuthResult:
    now = datetime.now(UTC).replace(microsecond=0)
    lifetime_minutes = (
        settings.guest_session_expire_minutes
        if user.is_guest
        else settings.access_token_expire_minutes
    )
    expires_at = now + timedelta(minutes=lifetime_minutes)

    session = UserSession(user_id=user.id, expires_at=expires_at)
    db.add(session)
    await db.flush()

    access_token = create_access_token(
        user_id=user.id,
        session_id=session.id,
        expires_at=expires_at,
        settings=settings,
    )
    await db.commit()
    await db.refresh(user)

    return AuthResult(
        user=user,
        access_token=access_token,
        expires_in=int((expires_at - now).total_seconds()),
    )


async def register_user(
    db: AsyncSession,
    settings: Settings,
    *,
    email: str,
    password: str,
) -> AuthResult:
    existing_user_id = await db.scalar(select(User.id).where(User.email == email))
    if existing_user_id is not None:
        raise EmailAlreadyRegisteredError

    password_hash = await run_in_threadpool(hash_password, password)
    user = User(email=email, password_hash=password_hash, is_guest=False)
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise EmailAlreadyRegisteredError from exc

    return await _issue_session(db, user, settings)


async def authenticate_user(
    db: AsyncSession,
    settings: Settings,
    *,
    email: str,
    password: str,
) -> AuthResult:
    user = await db.scalar(select(User).where(User.email == email, User.is_guest.is_(False)))
    if user is None or user.password_hash is None:
        # Burn comparable CPU time so unknown emails are not trivially enumerable.
        await run_in_threadpool(verify_password, password, DUMMY_PASSWORD_HASH)
        raise InvalidCredentialsError

    password_matches = await run_in_threadpool(verify_password, password, user.password_hash)
    if not password_matches:
        raise InvalidCredentialsError

    return await _issue_session(db, user, settings)


async def create_guest_session(db: AsyncSession, settings: Settings) -> AuthResult:
    user = User(email=None, password_hash=None, is_guest=True)
    db.add(user)
    await db.flush()
    return await _issue_session(db, user, settings)


async def revoke_session(db: AsyncSession, session: UserSession) -> None:
    """Revoke a session so its access token can no longer authenticate."""
    if session.revoked_at is not None:
        return
    # Use PostgreSQL's clock so revoked_at is never behind the server-generated
    # created_at, even if the application host's clock drifts.
    now = func.now()
    await db.execute(
        update(UserSession)
        .where(UserSession.id == session.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now, updated_at=now)
    )
    await db.commit()
