"""Submitted answers and their claim-extraction state."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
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

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.user import User


class AnswerStatus(StrEnum):
    """Lifecycle and outcome of claim extraction for a submitted answer."""

    PENDING = "PENDING"
    EXTRACTING = "EXTRACTING"
    EXTRACTED = "EXTRACTED"
    FAILED = "FAILED"


class Answer(Base):
    """A user-submitted AI answer with ordered extracted claims.

    The original answer text is preserved verbatim so every claim can point back
    to a sentence index and character span. Extraction failures are stored as
    explicit statuses and safe messages rather than being presented as success.
    """

    __tablename__ = "answers"
    __table_args__ = (
        CheckConstraint("length(original_text) > 0", name="original_text_present"),
        CheckConstraint("claim_count >= 0", name="claim_count_non_negative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[AnswerStatus] = mapped_column(
        SAEnum(
            AnswerStatus,
            name="answer_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda values: [value.value for value in values],
        ),
        nullable=False,
        default=AnswerStatus.PENDING,
        server_default=AnswerStatus.PENDING.value,
        index=True,
    )
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    claim_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    non_verifiable_statements: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped["User"] = relationship(back_populates="answers")
    claims: Mapped[list["Claim"]] = relationship(
        back_populates="answer",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Claim.claim_index",
    )

    @property
    def text_preview(self) -> str:
        """A compact, single-line preview safe for history lists."""
        collapsed = " ".join(self.original_text.split())
        if len(collapsed) <= 180:
            return collapsed
        return f"{collapsed[:177].rstrip()}…"
