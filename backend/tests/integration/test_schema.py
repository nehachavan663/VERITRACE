"""PostgreSQL schema checks for the Phase 1 authentication migration."""

import os

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.integration.conftest import resolve_test_database_url

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_DB_TESTS") != "1",
        reason="Set RUN_DB_TESTS=1 and a reachable DATABASE_URL to run database tests.",
    ),
]


async def test_auth_tables_constraints_and_indexes_exist_in_postgres() -> None:
    engine = create_async_engine(resolve_test_database_url(), poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            tables = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            assert {"users", "user_sessions"} <= set(tables)

            user_columns = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_columns("users")}
            )
            session_columns = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_columns("user_sessions")}
            )
            user_checks = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_check_constraints("users")}
            )
            session_checks = await connection.run_sync(
                lambda sync: {
                    c["name"] for c in inspect(sync).get_check_constraints("user_sessions")
                }
            )
            user_uniques = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_unique_constraints("users")}
            )
            session_fks = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("user_sessions")
            )
            session_indexes = await connection.run_sync(
                lambda sync: {i["name"] for i in inspect(sync).get_indexes("user_sessions")}
            )
            revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))

        assert {
            "id",
            "email",
            "password_hash",
            "is_guest",
            "created_at",
            "updated_at",
        } <= user_columns
        assert {
            "id",
            "user_id",
            "expires_at",
            "revoked_at",
            "created_at",
            "updated_at",
        } <= session_columns
        assert {
            "ck_users_account_type_fields",
            "ck_users_email_lowercase",
        } <= user_checks
        assert {
            "ck_user_sessions_expires_after_creation",
            "ck_user_sessions_revoked_after_creation",
        } <= session_checks
        assert "uq_users_email" in user_uniques
        assert any(
            fk["constrained_columns"] == ["user_id"]
            and fk["referred_table"] == "users"
            and fk["options"].get("ondelete") == "CASCADE"
            for fk in session_fks
        )
        assert {
            "ix_user_sessions_user_id",
            "ix_user_sessions_expires_at",
        } <= session_indexes
        assert revision == "0006_research"
    finally:
        await engine.dispose()
