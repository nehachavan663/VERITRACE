"""Request and response schemas for source ingestion endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.source import SourceStatus
from app.services.source_url import SourceURLValidationError, normalize_source_url


class SourceCreateRequest(BaseModel):
    url: str = Field(max_length=2048, examples=["https://example.com/article"])

    @field_validator("url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Enter a URL to fetch.")
        try:
            normalize_source_url(trimmed)
        except SourceURLValidationError as exc:
            raise ValueError(str(exc)) from exc
        return trimmed


class SourceChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    chunk_index: int
    text: str
    char_start: int
    char_end: int
    page_start: int | None
    page_end: int | None


class SourceSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    original_url: str
    normalized_url: str
    final_url: str | None
    domain: str
    status: SourceStatus
    content_type: str | None
    title: str | None
    author: str | None
    published_date: str | None
    language: str | None
    canonical_url: str | None
    site_name: str | None
    page_count: int | None
    error_code: str | None
    error_message: str | None
    fetched_at: datetime | None
    extracted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SourceDetailResponse(SourceSummaryResponse):
    extracted_text: str | None
    content_hash: str | None
    chunks: list[SourceChunkResponse]


class SourceListResponse(BaseModel):
    items: list[SourceSummaryResponse]
    total: int
    limit: int
    offset: int
