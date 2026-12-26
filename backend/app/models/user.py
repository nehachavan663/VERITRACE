"""User account model, including anonymous guest identities."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Uuid, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.answer import Answer
    from app.models.source import Source
    from app.models.user_session import UserSession


class User(Base):
    """A registered account or an anonymous guest workspace identity.

    Guests have no email or password. Registered users always have both.
    The database check constraint keeps that invariant even if application
    code changes later.
    """

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "email IS NULL OR email = lower(email)",
            name="email_lowercase",
        ),
        CheckConstraint(
            "(is_guest AND email IS NULL AND password_hash IS NULL) OR "
            "(NOT is_guest AND email IS NOT NULL AND password_hash IS NOT NULL)",
            name="account_type_fields",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_guest: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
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

    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    sources: Mapped[list["Source"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    answers: Mapped[list["Answer"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
