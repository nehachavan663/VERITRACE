"""Unit tests for password hashing and signed access tokens."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.core.config import Settings
from app.core.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def make_settings(secret: str = "unit-test-secret-0123456789abcdef0123456789abcdef") -> Settings:
    return Settings(jwt_secret_key=secret)


def test_hash_password_uses_argon2id_and_random_salts() -> None:
    first = hash_password("correct horse battery staple")
    second = hash_password("correct horse battery staple")

    assert first.startswith("$argon2id$")
    assert second.startswith("$argon2id$")
    assert first != second
    assert "correct horse battery staple" not in first


def test_verify_password_accepts_correct_and_rejects_wrong_passwords() -> None:
    password_hash = hash_password("correct horse battery staple")

    assert verify_password("correct horse battery staple", password_hash) is True
    assert verify_password("wrong password", password_hash) is False


def test_verify_password_rejects_malformed_hashes() -> None:
    assert verify_password("anything", "not-an-argon2-hash") is False


def test_access_token_round_trip_returns_typed_claims() -> None:
    settings = make_settings()
    user_id = uuid4()
    session_id = uuid4()
    expires_at = datetime.now(UTC).replace(microsecond=0) + timedelta(minutes=30)

    token = create_access_token(
        user_id=user_id,
        session_id=session_id,
        expires_at=expires_at,
        settings=settings,
    )
    claims = decode_access_token(token, settings)

    assert claims.user_id == user_id
    assert claims.session_id == session_id
    assert claims.expires_at == expires_at


def test_access_token_rejects_tampering() -> None:
    settings = make_settings()
    token = create_access_token(
        user_id=uuid4(),
        session_id=uuid4(),
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
        settings=settings,
    )
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[:-1]}{'A' if signature[-1] != 'A' else 'B'}"

    with pytest.raises(TokenError):
        decode_access_token(tampered, settings)


def test_access_token_rejects_wrong_secret() -> None:
    token = create_access_token(
        user_id=uuid4(),
        session_id=uuid4(),
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
        settings=make_settings("first-unit-test-secret-0123456789abcdef0123456789"),
    )

    with pytest.raises(TokenError):
        decode_access_token(
            token,
            make_settings("second-unit-test-secret-0123456789abcdef0123456789"),
        )


def test_access_token_rejects_expired_tokens() -> None:
    settings = make_settings()
    token = create_access_token(
        user_id=uuid4(),
        session_id=uuid4(),
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
        settings=settings,
    )

    with pytest.raises(TokenError):
        decode_access_token(token, settings)


def test_access_token_rejects_non_access_token_types() -> None:
    settings = make_settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "sid": str(uuid4()),
            "type": "refresh",
            "iss": "veritrace-api",
            "aud": "veritrace-web",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(TokenError):
        decode_access_token(token, settings)


def test_access_token_rejects_wrong_issuer_and_audience() -> None:
    settings = make_settings()
    now = datetime.now(UTC)
    base_claims = {
        "sub": str(uuid4()),
        "sid": str(uuid4()),
        "type": "access",
        "iss": "veritrace-api",
        "aud": "veritrace-web",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=15)).timestamp()),
    }
    secret = settings.jwt_secret_key.get_secret_value()

    wrong_issuer = jwt.encode(
        {**base_claims, "iss": "some-other-service"},
        secret,
        algorithm=settings.jwt_algorithm,
    )
    wrong_audience = jwt.encode(
        {**base_claims, "aud": "some-other-client"},
        secret,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(TokenError):
        decode_access_token(wrong_issuer, settings)
    with pytest.raises(TokenError):
        decode_access_token(wrong_audience, settings)
