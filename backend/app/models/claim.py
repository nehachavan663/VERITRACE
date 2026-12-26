"""Extracted atomic claims and their original citation associations."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.answer import Answer


class CitationStatus(StrEnum):
    """How strongly an extracted claim is tied to citation markers."""

    NONE = "NONE"
    EXPLICIT = "EXPLICIT"
    AMBIGUOUS = "AMBIGUOUS"


class CitationAssociationStatus(StrEnum):
    """Whether a citation's attachment to its claim is explicit or ambiguous."""

    EXPLICIT = "EXPLICIT"
    AMBIGUOUS = "AMBIGUOUS"


class Claim(Base):
    """One atomic factual claim extracted from a submitted answer.

    ``sentence_index`` and ``char_start``/``char_end`` point into the parent
    answer's original text. Claims are ordered by ``claim_index``.
    """

    __tablename__ = "claims"
    __table_args__ = (
        UniqueConstraint("answer_id", "claim_index", name="answer_claim_index"),
        CheckConstraint("claim_index >= 0", name="claim_index_non_negative"),
        CheckConstraint("sentence_index >= 0", name="sentence_index_non_negative"),
        CheckConstraint("char_start >= 0", name="char_start_non_negative"),
        CheckConstraint("char_end > char_start", name="char_end_after_start"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    answer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("answers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    sentence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    citation_status: Mapped[CitationStatus] = mapped_column(
        SAEnum(
            CitationStatus,
            name="citation_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda values: [value.value for value in values],
        ),
        nullable=False,
        default=CitationStatus.NONE,
        server_default=CitationStatus.NONE.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    answer: Mapped["Answer"] = relationship(back_populates="claims")
    citations: Mapped[list["ClaimCitation"]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ClaimCitation.citation_index",
    )


class ClaimCitation(Base):
    """A citation marker or source URL associated with one claim.

    Bracketed markers preserve their original raw form and reference key. When
    the answer supplies a matching reference URL, it is stored here and linked
    to an existing owned source row if one already matches after normalization.
    """

    __tablename__ = "claim_citations"
    __table_args__ = (
        UniqueConstraint("claim_id", "citation_index", name="claim_citation_index"),
        CheckConstraint("citation_index >= 0", name="citation_index_non_negative"),
        CheckConstraint("length(marker) > 0", name="marker_present"),
        CheckConstraint("marker_type IN ('bracketed', 'url')", name="marker_type_valid"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    citation_index: Mapped[int] = mapped_column(Integer, nullable=False)
    marker: Mapped[str] = mapped_column(String(2048), nullable=False)
    marker_type: Mapped[str] = mapped_column(String(16), nullable=False)
    reference_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    source_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    association_status: Mapped[CitationAssociationStatus] = mapped_column(
        SAEnum(
            CitationAssociationStatus,
            name="citation_association_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda values: [value.value for value in values],
        ),
        nullable=False,
    )
    ambiguity_reason: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    claim: Mapped["Claim"] = relationship(back_populates="citations")
