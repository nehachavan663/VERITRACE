"""Tests for environment-driven configuration."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "postgres://user:pass@localhost:5432/db",
            "postgresql+asyncpg://user:pass@localhost:5432/db",
        ),
        (
            "postgresql://user:pass@localhost:5432/db",
            "postgresql+asyncpg://user:pass@localhost:5432/db",
        ),
        (
            "postgresql+asyncpg://user:pass@localhost:5432/db",
            "postgresql+asyncpg://user:pass@localhost:5432/db",
        ),
    ],
)
def test_database_url_is_normalized_to_asyncpg(raw: str, expected: str) -> None:
    settings = Settings(database_url=raw)
    assert settings.database_url == expected


def test_managed_provider_ssl_parameters_are_translated_to_asyncpg() -> None:
    settings = Settings(
        database_url=(
            "postgresql://user:pass@ep-example.aws.neon.tech/neondb"
            "?sslmode=require&channel_binding=require"
        )
    )
    assert settings.database_url == (
        "postgresql+asyncpg://user:pass@ep-example.aws.neon.tech/neondb?ssl=require"
    )


def test_explicit_asyncpg_ssl_parameter_wins_over_sslmode() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://user:pass@db.example.com/app?ssl=require&sslmode=disable"
    )
    assert settings.database_url == (
        "postgresql+asyncpg://user:pass@db.example.com/app?ssl=require"
    )


def test_non_postgres_database_url_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///local.db")


def test_cors_origins_are_split_and_trimmed() -> None:
    settings = Settings(cors_origins=" http://localhost:5173/ , https://app.example.com ")
    assert settings.cors_origins_list == ["http://localhost:5173", "https://app.example.com"]


def test_log_level_is_uppercased() -> None:
    settings = Settings(log_level="debug")
    assert settings.log_level == "DEBUG"
