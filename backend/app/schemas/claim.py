"""Request and response schemas for answer claim extraction."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.answer import AnswerStatus
from app.models.claim import CitationAssociationStatus, CitationStatus


class AnswerCreateRequest(BaseModel):
    text: str = Field(
        max_length=100_000,
        examples=[
            "Apple was founded in 1976 [1]. Its headquarters are in Cupertino, California [2]."
        ],
    )

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Paste an answer to extract claims from.")
        return value


class NonVerifiableStatementResponse(BaseModel):
    text: str
    sentence_index: int
    char_start: int
    char_end: int
    reason: str


class ClaimCitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    citation_index: int
    marker: str
    marker_type: str
    reference_key: str | None
    source_url: str | None
    source_id: UUID | None
    association_status: CitationAssociationStatus
    ambiguity_reason: str | None


class ClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    claim_index: int
    text: str
    sentence_index: int
    char_start: int
    char_end: int
    citation_status: CitationStatus
    citations: list[ClaimCitationResponse]


class ClaimDetailResponse(ClaimResponse):
    answer_id: UUID


class AnswerSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    text_preview: str
    status: AnswerStatus
    claim_count: int
    provider: str | None
    model: str | None
    error_code: str | None
    error_message: str | None
    extracted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AnswerDetailResponse(AnswerSummaryResponse):
    original_text: str
    non_verifiable_statements: list[NonVerifiableStatementResponse]
    claims: list[ClaimResponse]


class AnswerListResponse(BaseModel):
    items: list[AnswerSummaryResponse]
    total: int
    limit: int
    offset: int
