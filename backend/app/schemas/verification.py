"""Request/response schemas for citation verification."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.verification import EvidenceStance, VerificationStatus, VerificationVerdict
from app.services.provenance import detect_evidence_provenance
from app.services.source_url import SourceURLValidationError, normalize_source_url


class VerificationCreateRequest(BaseModel):
    text: str = Field(min_length=1)
    citation_urls: list[str] = Field(default_factory=list)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Paste an answer to verify.")
        return value

    @field_validator("citation_urls")
    @classmethod
    def validate_urls(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            value = raw.strip()
            if not value:
                continue
            try:
                normalized = normalize_source_url(value).normalized
            except SourceURLValidationError as exc:
                raise ValueError(str(exc)) from exc
            if normalized not in seen:
                seen.add(normalized)
                cleaned.append(value)
        return cleaned


class EvidenceProvenanceResponse(BaseModel):
    type: str
    mentioned_source_name: str | None = None
    note: str | None = None


class EvidencePassageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_id: UUID | None
    evidence_index: int
    source_url: str
    source_title: str | None
    passage_text: str
    quote_text: str | None
    char_start: int | None
    char_end: int | None
    page_start: int | None
    page_end: int | None
    stance: EvidenceStance
    quote_verified: bool
    provenance: EvidenceProvenanceResponse | None = None

    @model_validator(mode="before")
    @classmethod
    def _fill_provenance(cls, value: Any) -> Any:
        if isinstance(value, dict):
            if value.get("provenance") is None:
                prov = detect_evidence_provenance(
                    passage_text=value.get("passage_text"),
                    quote_text=value.get("quote_text"),
                )
                value = {
                    **value,
                    "provenance": {
                        "type": prov.type,
                        "mentioned_source_name": prov.mentioned_source_name,
                        "note": prov.note,
                    },
                }
            return value
        # ORM object / attribute object
        if not hasattr(value, "__dict__") and not hasattr(value, "passage_text"):
            return value
        if getattr(value, "provenance", None) is not None:
            return value
        prov = detect_evidence_provenance(
            passage_text=getattr(value, "passage_text", None),
            quote_text=getattr(value, "quote_text", None),
        )
        # Return a dict so Pydantic can validate uniformly.
        return {
            "id": value.id,
            "source_id": getattr(value, "source_id", None),
            "evidence_index": value.evidence_index,
            "source_url": value.source_url,
            "source_title": getattr(value, "source_title", None),
            "passage_text": value.passage_text,
            "quote_text": getattr(value, "quote_text", None),
            "char_start": getattr(value, "char_start", None),
            "char_end": getattr(value, "char_end", None),
            "page_start": getattr(value, "page_start", None),
            "page_end": getattr(value, "page_end", None),
            "stance": value.stance,
            "quote_verified": value.quote_verified,
            "provenance": {
                "type": prov.type,
                "mentioned_source_name": prov.mentioned_source_name,
                "note": prov.note,
            },
        }


class ClaimVerificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    claim_id: UUID
    claim_index: int
    claim_text: str
    verdict: VerificationVerdict
    confidence: float
    explanation: str
    citation_summary: dict[str, Any]
    evidence_passages: list[EvidencePassageResponse]


class VerificationSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    answer_id: UUID
    status: VerificationStatus
    claim_count: int
    supported_count: int
    contradicted_count: int
    unsupported_count: int
    insufficient_count: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    answer_preview: str | None = None


class VerificationDetailResponse(VerificationSummaryResponse):
    original_text: str
    claim_verifications: list[ClaimVerificationResponse]


class VerificationListResponse(BaseModel):
    items: list[VerificationSummaryResponse]
    total: int
    limit: int
    offset: int
