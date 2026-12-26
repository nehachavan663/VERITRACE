"""Application configuration, loaded from environment variables and ``.env``."""

import re
from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "production"]


class Settings(BaseSettings):
    """Runtime settings for the VERITRACE API.

    Every value can be overridden with an environment variable of the same name.
    Values in ``backend/.env`` are used as defaults for local development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "VERITRACE API"
    app_version: str = "0.1.0"
    environment: Environment = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # Database
    database_url: str = "postgresql+asyncpg://veritrace:veritrace@localhost:5432/veritrace"
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout: int = Field(default=10, ge=1, le=60)
    db_connect_timeout: int = Field(default=5, ge=1, le=30)

    # Authentication — provide secrets through environment variables, never source control.
    jwt_secret_key: SecretStr
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=720, ge=5, le=43_200)
    guest_session_expire_minutes: int = Field(default=10_080, ge=5, le=129_600)

    # Source ingestion (Phase 2). Outbound fetches are SSRF-guarded and bounded.
    source_fetch_connect_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    source_fetch_read_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    source_fetch_total_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    source_max_response_bytes: int = Field(default=5_000_000, ge=1_024, le=50_000_000)
    source_max_redirects: int = Field(default=5, ge=0, le=10)
    source_chunk_size_chars: int = Field(default=1_200, ge=200, le=10_000)
    source_chunk_overlap_chars: int = Field(default=150, ge=0, le=2_000)
    source_max_pdf_pages: int = Field(default=100, ge=1, le=1_000)

    # Claim extraction (Phase 3). Gemini Flash is the approved default provider.
    llm_provider: Literal["gemini"] = "gemini"
    gemini_api_key: SecretStr | None = None
    llm_model: str = "gemini-3.5-flash-lite"
    llm_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    claim_max_answer_chars: int = Field(default=20_000, ge=100, le=100_000)
    claim_max_claims: int = Field(default=100, ge=1, le=500)

    # Benchmark retrieval (Phase 4). Tavily is the approved default search provider.
    search_provider: Literal["tavily"] = "tavily"
    tavily_api_key: SecretStr | None = None
    tavily_api_base_url: str = "https://api.tavily.com"
    tavily_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    benchmark_default_timeout_seconds: float = Field(default=20.0, gt=0, le=60)
    benchmark_large_source_timeout_seconds: float = Field(default=60.0, gt=0, le=120)
    benchmark_find_max_bytes: int = Field(default=65_536, ge=1_024, le=262_144)
    benchmark_inspect_max_bytes: int = Field(default=65_536, ge=1_024, le=262_144)
    benchmark_open_max_bytes: int = Field(default=262_144, ge=1_024, le=1_048_576)
    benchmark_max_find_results: int = Field(default=10, ge=1, le=10)
    benchmark_max_inspect_slices: int = Field(default=200, ge=1, le=200)
    benchmark_max_slice_content_chars: int = Field(default=8_000, ge=200, le=100_000)
    benchmark_account_allowed_domains: str = ".sites.hack.produck.dev"

    # CORS: comma-separated list of allowed browser origins.
    cors_origins: str = "http://localhost:5173,http://localhost:4173"

    @model_validator(mode="after")
    def validate_chunk_settings(self) -> "Settings":
        if self.source_chunk_overlap_chars >= self.source_chunk_size_chars:
            raise ValueError(
                "SOURCE_CHUNK_OVERLAP_CHARS must be smaller than SOURCE_CHUNK_SIZE_CHARS"
            )
        return self

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Accept common PostgreSQL URL forms and select the asyncpg driver.

        Managed providers (Neon, Render) often hand out libpq-style URLs with
        ``sslmode`` and ``channel_binding`` query parameters. asyncpg expects
        ``ssl`` and does not implement channel binding, so those parameters are
        translated here. TLS itself is still required when ``sslmode=require``
        was present.
        """
        url = value.strip()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+asyncpg://" + url[len(prefix) :]
                break
        if not url.startswith("postgresql+asyncpg://"):
            raise ValueError(
                "DATABASE_URL must start with postgresql+asyncpg://, postgresql://, or postgres://"
            )

        parts = urlsplit(url)
        if not parts.query:
            return url

        query: list[tuple[str, str]] = []
        has_explicit_ssl = any(key == "ssl" for key, _ in parse_qsl(parts.query))
        for key, val in parse_qsl(parts.query, keep_blank_values=True):
            if key == "channel_binding":
                continue
            if key == "sslmode":
                if not has_explicit_ssl:
                    query.append(("ssl", val))
                continue
            query.append((key, val))

        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
        )

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value().strip()
        if len(secret) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long")
        return SecretStr(secret)

    @field_validator("gemini_api_key", mode="before")
    @classmethod
    def normalize_gemini_api_key(cls, value: object) -> SecretStr | None:
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        raw = raw.strip()
        if not raw:
            return None
        return SecretStr(raw)

    @field_validator("llm_model")
    @classmethod
    def validate_llm_model(cls, value: str) -> str:
        model = value.strip()
        if not model or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", model):
            raise ValueError(
                "LLM_MODEL must contain only letters, numbers, dots, dashes, or underscores"
            )
        return model

    @field_validator("tavily_api_key", mode="before")
    @classmethod
    def normalize_tavily_api_key(cls, value: object) -> SecretStr | None:
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        raw = raw.strip()
        if not raw:
            return None
        return SecretStr(raw)

    @field_validator("tavily_api_base_url")
    @classmethod
    def validate_tavily_api_base_url(cls, value: str) -> str:
        url = value.strip().rstrip("/")
        if not url.lower().startswith("https://"):
            raise ValueError("TAVILY_API_BASE_URL must use https://")
        return url

    @field_validator("benchmark_account_allowed_domains")
    @classmethod
    def normalize_benchmark_account_domains(cls, value: str) -> str:
        return value.strip()

    @field_validator("cors_origins")
    @classmethod
    def normalize_cors_origins(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origins_list(self) -> list[str]:
        """Return configured origins as a clean list, without trailing slashes."""
        return [
            origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()
        ]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
