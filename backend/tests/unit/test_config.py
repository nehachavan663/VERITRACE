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


@pytest.mark.parametrize("secret", ["", "too-short", "x" * 31])
def test_jwt_secret_must_be_at_least_32_characters(secret: str) -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_secret_key=secret)


def test_jwt_secret_whitespace_is_trimmed() -> None:
    settings = Settings(jwt_secret_key="  " + "s" * 32 + "  ")
    assert settings.jwt_secret_key.get_secret_value() == "s" * 32


def test_jwt_secret_is_not_in_repr() -> None:
    secret = "super-secret-test-key-0123456789abcdef0123456789"
    settings = Settings(jwt_secret_key=secret)
    assert secret not in repr(settings)
    assert secret not in str(settings)


def test_invalid_jwt_algorithm_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_algorithm="none")


def test_token_lifetimes_have_safe_bounds() -> None:
    with pytest.raises(ValidationError):
        Settings(access_token_expire_minutes=1)
    with pytest.raises(ValidationError):
        Settings(guest_session_expire_minutes=0)


def test_source_fetch_limits_have_safe_bounds() -> None:
    with pytest.raises(ValidationError):
        Settings(source_max_response_bytes=100)
    with pytest.raises(ValidationError):
        Settings(source_max_redirects=100)
    with pytest.raises(ValidationError):
        Settings(source_chunk_size_chars=100)
    with pytest.raises(ValidationError):
        Settings(source_fetch_total_timeout_seconds=0)


def test_chunk_overlap_must_be_smaller_than_chunk_size() -> None:
    with pytest.raises(ValidationError, match="SOURCE_CHUNK_OVERLAP_CHARS"):
        Settings(source_chunk_size_chars=500, source_chunk_overlap_chars=500)


def test_claim_extraction_settings_defaults_and_bounds() -> None:
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "gemini"
    assert settings.llm_model == "gemini-3.5-flash-lite"
    assert settings.gemini_api_key is None
    assert settings.llm_timeout_seconds == 30.0
    assert settings.claim_max_answer_chars == 20_000
    assert settings.claim_max_claims == 100

    with pytest.raises(ValidationError):
        Settings(llm_timeout_seconds=0)
    with pytest.raises(ValidationError):
        Settings(claim_max_answer_chars=50)
    with pytest.raises(ValidationError):
        Settings(claim_max_claims=0)


def test_gemini_api_key_is_trimmed_hidden_and_blank_becomes_none() -> None:
    settings = Settings(gemini_api_key="  secret-gemini-key-123  ")
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "secret-gemini-key-123"
    assert "secret-gemini-key-123" not in repr(settings)
    assert "secret-gemini-key-123" not in str(settings)

    blank = Settings(gemini_api_key="   ")
    assert blank.gemini_api_key is None


@pytest.mark.parametrize("model", ["", "  ", "bad model", "bad/model", "bad;model"])
def test_llm_model_validation_rejects_unsafe_names(model: str) -> None:
    with pytest.raises(ValidationError):
        Settings(llm_model=model)


def test_llm_model_is_trimmed() -> None:
    settings = Settings(llm_model="  gemini-2.5-flash  ")
    assert settings.llm_model == "gemini-2.5-flash"
