"""Request/response schemas for research mode."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.research import ResearchStatus
from app.schemas.verification import VerificationDetailResponse


class ResearchCreateRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Enter a research question.")
        return cleaned


class ResearchSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    question: str
    status: ResearchStatus
    draft_answer: str | None = None
    source_urls: list[str]
    verification_session_id: UUID | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class ResearchDetailResponse(ResearchSummaryResponse):
    search_results: list[dict[str, Any]]
    verification: VerificationDetailResponse | None = None


class ResearchListResponse(BaseModel):
    items: list[ResearchSummaryResponse]
    total: int
    limit: int
    offset: int
