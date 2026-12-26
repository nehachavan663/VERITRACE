"""PostgreSQL-backed tests for registration, login, guest access, and sessions."""

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.models.user_session import UserSession
from tests.integration.conftest import resolve_test_database_url

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_DB_TESTS") != "1",
        reason="Set RUN_DB_TESTS=1 and a reachable DATABASE_URL to run database tests.",
    ),
]

PASSWORD = "correct-horse-battery-staple"


@dataclass
class AuthContext:
    client: httpx2.AsyncClient
    session_factory: async_sessionmaker[AsyncSession]
    tracked_user_ids: list[UUID] = field(default_factory=list)

    @staticmethod
    def unique_email(prefix: str = "account") -> str:
        return f"{prefix}-{uuid4().hex}@auth-test.example"

    async def register(self, email: str, password: str = PASSWORD) -> httpx2.Response:
        response = await self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        await self._track(response)
        return response

    async def login(self, email: str, password: str = PASSWORD) -> httpx2.Response:
        return await self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )

    async def guest(self) -> httpx2.Response:
        response = await self.client.post("/api/v1/auth/guest")
        await self._track(response)
        return response

    async def _track(self, response: httpx2.Response) -> None:
        if response.status_code in (200, 201) and "user" in response.json():
            self.tracked_user_ids.append(UUID(response.json()["user"]["id"]))

    @staticmethod
    def bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def auth(app: FastAPI) -> AsyncIterator[AuthContext]:
    engine = create_async_engine(resolve_test_database_url(), poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = httpx2.ASGITransport(app=app)
    context = AuthContext(client=None, session_factory=session_factory)  # type: ignore[arg-type]
    try:
        async with httpx2.AsyncClient(transport=transport, base_url="http://testserver") as client:
            context.client = client
            yield context
    finally:
        app.dependency_overrides.pop(get_db, None)
        if context.tracked_user_ids:
            async with session_factory() as session:
                await session.execute(delete(User).where(User.id.in_(context.tracked_user_ids)))
                await session.commit()
        await engine.dispose()


def assert_unauthorized(response: httpx2.Response) -> None:
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"


async def test_register_creates_argon2_account_and_working_token(auth: AuthContext) -> None:
    email = auth.unique_email("register")
    response = await auth.register(email)

    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in", "user"}
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == get_settings().access_token_expire_minutes * 60
    assert body["user"]["email"] == email
    assert body["user"]["is_guest"] is False
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]

    me = await auth.client.get("/api/v1/auth/me", headers=auth.bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json() == body["user"]

    async with auth.session_factory() as db:
        user = await db.scalar(select(User).where(User.id == UUID(body["user"]["id"])))
        assert user is not None
        assert user.password_hash is not None
        assert user.password_hash.startswith("$argon2id$")
        assert PASSWORD not in user.password_hash
        sessions = (
            await db.scalars(select(UserSession).where(UserSession.user_id == user.id))
        ).all()
        assert len(sessions) == 1
        assert sessions[0].revoked_at is None
        claims = decode_access_token(body["access_token"], get_settings())
        assert claims.user_id == user.id
        assert claims.session_id == sessions[0].id


async def test_register_normalizes_email_and_rejects_case_insensitive_duplicates(
    auth: AuthContext,
) -> None:
    email = auth.unique_email("normalize")
    mixed_case = f"  {email.upper()}  "

    created = await auth.register(mixed_case)
    assert created.status_code == 201, created.text
    assert created.json()["user"]["email"] == email

    duplicate = await auth.register(email, "another-strong-password")
    assert duplicate.status_code == 409
    assert duplicate.json() == {
        "error": {
            "code": "conflict",
            "message": "An account with this email already exists.",
            "details": None,
        }
    }


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"email": "not-an-email", "password": PASSWORD}, "body.email"),
        ({"email": "valid@example.com", "password": "short"}, "body.password"),
        ({"email": "valid@example.com", "password": " " * 12}, "body.password"),
        ({"email": "valid@example.com", "password": "x" * 129}, "body.password"),
        ({"email": "valid@example.com"}, "body.password"),
        ({"password": PASSWORD}, "body.email"),
    ],
)
async def test_register_validation_errors_use_consistent_envelope(
    auth: AuthContext,
    payload: dict[str, str],
    field: str,
) -> None:
    response = await auth.client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Request validation failed."
    assert any(str(detail["field"]) == field for detail in body["error"]["details"])


async def test_login_returns_a_new_token_for_valid_credentials(auth: AuthContext) -> None:
    email = auth.unique_email("login")
    registered = await auth.register(email)
    assert registered.status_code == 201

    response = await auth.login(email, PASSWORD)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user"]["email"] == email
    assert body["access_token"] != registered.json()["access_token"]
    me = await auth.client.get("/api/v1/auth/me", headers=auth.bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["id"] == registered.json()["user"]["id"]


async def test_login_rejects_wrong_password_and_unknown_email_identically(
    auth: AuthContext,
) -> None:
    email = auth.unique_email("invalid-login")
    await auth.register(email)

    wrong_password = await auth.login(email, "definitely-not-the-password")
    unknown_email = await auth.login(auth.unique_email("missing"), PASSWORD)

    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert response.json() == {
            "error": {
                "code": "unauthorized",
                "message": "Invalid email or password.",
                "details": None,
            }
        }


async def test_login_validation_rejects_bad_input(auth: AuthContext) -> None:
    response = await auth.client.post(
        "/api/v1/auth/login",
        json={"email": "not-an-email", "password": ""},
    )

    assert response.status_code == 422
    fields = {detail["field"] for detail in response.json()["error"]["details"]}
    assert {"body.email", "body.password"} <= fields


async def test_guest_access_creates_anonymous_session(auth: AuthContext) -> None:
    response = await auth.guest()

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["user"]["is_guest"] is True
    assert body["user"]["email"] is None
    assert body["expires_in"] == get_settings().guest_session_expire_minutes * 60

    me = await auth.client.get("/api/v1/auth/me", headers=auth.bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json() == body["user"]

    async with auth.session_factory() as db:
        user = await db.scalar(select(User).where(User.id == UUID(body["user"]["id"])))
        assert user is not None
        assert user.is_guest is True
        assert user.email is None
        assert user.password_hash is None

    login_attempt = await auth.login(auth.unique_email("guest-login"))
    assert login_attempt.status_code == 401


async def test_me_rejects_missing_and_malformed_tokens(auth: AuthContext) -> None:
    missing = await auth.client.get("/api/v1/auth/me")
    malformed = await auth.client.get("/api/v1/auth/me", headers=auth.bearer("not-a-real-jwt"))
    wrong_scheme = await auth.client.get(
        "/api/v1/auth/me", headers={"Authorization": "Basic dXNlcjpwYXNz"}
    )

    assert_unauthorized(missing)
    assert_unauthorized(malformed)
    assert_unauthorized(wrong_scheme)
    assert wrong_scheme.json()["error"]["message"] == "Not authenticated."


async def test_me_rejects_token_signed_with_another_secret(auth: AuthContext) -> None:
    email = auth.unique_email("wrong-secret")
    registered = await auth.register(email)
    assert registered.status_code == 201

    claims = decode_access_token(registered.json()["access_token"], get_settings())
    other_settings = Settings(
        jwt_secret_key="completely-different-secret-0123456789abcdef0123456789"
    )
    forged = create_access_token(
        user_id=claims.user_id,
        session_id=claims.session_id,
        expires_at=claims.expires_at,
        settings=other_settings,
    )

    response = await auth.client.get("/api/v1/auth/me", headers=auth.bearer(forged))
    assert_unauthorized(response)


async def test_session_must_belong_to_the_token_subject(auth: AuthContext) -> None:
    first = await auth.register(auth.unique_email("owner-a"))
    second = await auth.register(auth.unique_email("owner-b"))
    assert first.status_code == 201
    assert second.status_code == 201
    settings = get_settings()
    first_token = decode_access_token(first.json()["access_token"], settings)
    second_token = decode_access_token(second.json()["access_token"], settings)

    forged = create_access_token(
        user_id=first_token.user_id,
        session_id=second_token.session_id,
        expires_at=first_token.expires_at,
        settings=settings,
    )
    response = await auth.client.get("/api/v1/auth/me", headers=auth.bearer(forged))

    assert_unauthorized(response)


async def test_logout_revokes_only_the_current_session(auth: AuthContext) -> None:
    email = auth.unique_email("logout")
    first = await auth.register(email)
    assert first.status_code == 201
    first_token = first.json()["access_token"]

    second = await auth.login(email, PASSWORD)
    assert second.status_code == 200
    second_token = second.json()["access_token"]

    logout = await auth.client.post("/api/v1/auth/logout", headers=auth.bearer(first_token))
    assert logout.status_code == 204
    assert logout.content == b""

    assert_unauthorized(await auth.client.get("/api/v1/auth/me", headers=auth.bearer(first_token)))
    assert_unauthorized(
        await auth.client.post("/api/v1/auth/logout", headers=auth.bearer(first_token))
    )

    still_valid = await auth.client.get("/api/v1/auth/me", headers=auth.bearer(second_token))
    assert still_valid.status_code == 200

    second_logout = await auth.client.post("/api/v1/auth/logout", headers=auth.bearer(second_token))
    assert second_logout.status_code == 204
    assert_unauthorized(await auth.client.get("/api/v1/auth/me", headers=auth.bearer(second_token)))

    async with auth.session_factory() as db:
        sessions = (
            await db.scalars(
                select(UserSession).where(UserSession.user_id == UUID(first.json()["user"]["id"]))
            )
        ).all()
        assert len(sessions) == 2
        assert all(session.revoked_at is not None for session in sessions)


async def test_logout_requires_a_bearer_token(auth: AuthContext) -> None:
    response = await auth.client.post("/api/v1/auth/logout")
    assert_unauthorized(response)


async def test_expired_server_side_session_is_rejected(auth: AuthContext) -> None:
    registered = await auth.register(auth.unique_email("expired"))
    assert registered.status_code == 201
    token = registered.json()["access_token"]
    claims = decode_access_token(token, get_settings())

    now = datetime.now(UTC)
    async with auth.session_factory() as db:
        await db.execute(
            update(UserSession)
            .where(UserSession.id == claims.session_id)
            .values(created_at=now - timedelta(hours=2), expires_at=now - timedelta(hours=1))
        )
        await db.commit()

    response = await auth.client.get("/api/v1/auth/me", headers=auth.bearer(token))
    assert_unauthorized(response)


async def test_database_constraints_enforce_account_invariants(auth: AuthContext) -> None:
    email = auth.unique_email("constraint")

    async with auth.session_factory() as db:
        db.add(User(email=email, password_hash="$argon2id$placeholder", is_guest=False))
        await db.flush()
        db.add(User(email=email, password_hash="$argon2id$other", is_guest=False))
        with pytest.raises(IntegrityError):
            await db.flush()
        await db.rollback()

    invalid_accounts = [
        User(email=email, password_hash=None, is_guest=False),
        User(email=email, password_hash="$argon2id$placeholder", is_guest=True),
        User(email=None, password_hash="$argon2id$placeholder", is_guest=False),
        User(email=email.upper(), password_hash="$argon2id$placeholder", is_guest=False),
    ]
    for invalid in invalid_accounts:
        async with auth.session_factory() as db:
            db.add(invalid)
            with pytest.raises(IntegrityError):
                await db.flush()
            await db.rollback()


async def test_session_expiry_must_be_after_creation(auth: AuthContext) -> None:
    async with auth.session_factory() as db:
        user = User(email=auth.unique_email("session-check"), password_hash="$argon2id$x")
        db.add(user)
        await db.flush()
        now = datetime.now(UTC)
        db.add(
            UserSession(
                user_id=user.id,
                created_at=now,
                expires_at=now - timedelta(seconds=1),
            )
        )
        with pytest.raises(IntegrityError):
            await db.flush()
        await db.rollback()
