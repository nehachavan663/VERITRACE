"""Password hashing and signed access-token helpers."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import Settings

# Argon2id with pwdlib's recommended parameters. Hashing is intentionally
# expensive; never log plaintext passwords or generated hashes.
_password_hasher = PasswordHash((Argon2Hasher(),))
# Verified against when an account does not exist, so failed logins take a
# similar amount of time regardless of whether the email is registered.
DUMMY_PASSWORD_HASH = _password_hasher.hash("veritrace-timing-equalization-only")

_TOKEN_ISSUER = "veritrace-api"
_TOKEN_AUDIENCE = "veritrace-web"


class TokenError(Exception):
    """Raised when an access token is malformed, expired, or invalid."""


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    """Validated claims extracted from a VERITRACE access token."""

    user_id: UUID
    session_id: UUID
    expires_at: datetime


def hash_password(password: str) -> str:
    """Return an Argon2id hash for a user-supplied password."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password, password_hash)
    except (PwdlibError, ValueError):
        return False


def create_access_token(
    *,
    user_id: UUID,
    session_id: UUID,
    expires_at: datetime,
    settings: Settings,
) -> str:
    """Sign a short-lived JWT bound to a persisted session."""
    now = datetime.now(UTC)
    payload: dict[str, str | int] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "type": "access",
        "iss": _TOKEN_ISSUER,
        "aud": _TOKEN_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str, settings: Settings) -> AccessTokenClaims:
    """Verify a JWT signature/expiry and return its typed claims."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=_TOKEN_ISSUER,
            audience=_TOKEN_AUDIENCE,
            options={"require": ["sub", "sid", "type", "iss", "aud", "iat", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError("Invalid or expired access token.") from exc

    if payload.get("type") != "access":
        raise TokenError("Invalid token type.")

    try:
        user_id = UUID(str(payload["sub"]))
        session_id = UUID(str(payload["sid"]))
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise TokenError("Malformed access token.") from exc

    return AccessTokenClaims(user_id=user_id, session_id=session_id, expires_at=expires_at)
