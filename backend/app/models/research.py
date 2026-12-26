"""Research sessions: question -> sources -> draft -> verification."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.verification import VerificationSession


class ResearchStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ResearchSession(Base):
    """A user-owned research run: search, draft, then verify claims."""

    __tablename__ = "research_sessions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ResearchStatus] = mapped_column(
        SAEnum(
            ResearchStatus,
            name="research_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda values: [value.value for value in values],
        ),
        nullable=False,
        default=ResearchStatus.PENDING,
        server_default=ResearchStatus.PENDING.value,
        index=True,
    )
    draft_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    search_results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    source_urls: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    verification_session_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("verification_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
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
    verification_session: Mapped["VerificationSession | None"] = relationship()

    @property
    def question_preview(self) -> str:
        collapsed = " ".join(self.question.split())
        if len(collapsed) <= 180:
            return collapsed
        return f"{collapsed[:177].rstrip()}…"
