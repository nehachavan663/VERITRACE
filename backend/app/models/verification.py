"""Verification sessions, claim verdicts, and evidence passages."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import false

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.answer import Answer
    from app.models.claim import Claim
    from app.models.source import Source
    from app.models.user import User


class VerificationStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class VerificationVerdict(StrEnum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class EvidenceStance(StrEnum):
    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"
    NEUTRAL = "NEUTRAL"


class VerificationSession(Base):
    """A user-owned verification run over an extracted answer's claims."""

    __tablename__ = "verification_sessions"
    __table_args__ = (
        CheckConstraint("claim_count >= 0", name="verification_claim_count_non_negative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    answer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("answers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[VerificationStatus] = mapped_column(
        SAEnum(
            VerificationStatus,
            name="verification_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda values: [value.value for value in values],
        ),
        nullable=False,
        default=VerificationStatus.PENDING,
        server_default=VerificationStatus.PENDING.value,
        index=True,
    )
    claim_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    supported_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    contradicted_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    unsupported_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    insufficient_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship()
    answer: Mapped["Answer"] = relationship()
    claim_verifications: Mapped[list["ClaimVerification"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ClaimVerification.claim_index",
    )


class ClaimVerification(Base):
    """Verdict and explanation for one claim within a verification session."""

    __tablename__ = "claim_verifications"
    __table_args__ = (
        CheckConstraint("claim_index >= 0", name="verification_claim_index_non_negative"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name="verification_confidence_range"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("verification_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_index: Mapped[int] = mapped_column(Integer, nullable=False)
    verdict: Mapped[VerificationVerdict] = mapped_column(
        SAEnum(
            VerificationVerdict,
            name="verification_verdict",
            native_enum=False,
            create_constraint=True,
            length=32,
            values_callable=lambda values: [value.value for value in values],
        ),
        nullable=False,
    )
    confidence: Mapped[float] = mapped_column(nullable=False, default=0.0, server_default="0")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    citation_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    session: Mapped["VerificationSession"] = relationship(back_populates="claim_verifications")
    claim: Mapped["Claim"] = relationship()
    evidence_passages: Mapped[list["EvidencePassage"]] = relationship(
        back_populates="claim_verification",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EvidencePassage.evidence_index",
    )


class EvidencePassage(Base):
    """A source passage considered when verifying a claim."""

    __tablename__ = "evidence_passages"
    __table_args__ = (CheckConstraint("evidence_index >= 0", name="evidence_index_non_negative"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_verification_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claim_verifications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    evidence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    source_title: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    passage_text: Mapped[str] = mapped_column(Text, nullable=False)
    quote_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stance: Mapped[EvidenceStance] = mapped_column(
        SAEnum(
            EvidenceStance,
            name="evidence_stance",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda values: [value.value for value in values],
        ),
        nullable=False,
        default=EvidenceStance.NEUTRAL,
        server_default=EvidenceStance.NEUTRAL.value,
    )
    quote_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    claim_verification: Mapped["ClaimVerification"] = relationship(
        back_populates="evidence_passages"
    )
    source: Mapped["Source | None"] = relationship()
