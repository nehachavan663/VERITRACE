"""Add research sessions.

Revision ID: 0006_research
Revises: 0005_verification
Create Date: 2026-12-26

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_research"
down_revision: str | None = "0005_verification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RESEARCH_STATUSES = ("PENDING", "RUNNING", "COMPLETED", "FAILED")


def upgrade() -> None:
    op.create_table(
        "research_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(*_RESEARCH_STATUSES, name="research_status", native_enum=False, length=16),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("draft_answer", sa.Text(), nullable=True),
        sa.Column("search_results", sa.JSON(), nullable=False),
        sa.Column("source_urls", sa.JSON(), nullable=False),
        sa.Column("verification_session_id", sa.Uuid(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["verification_session_id"], ["verification_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_research_sessions_user_id"), "research_sessions", ["user_id"])
    op.create_index(op.f("ix_research_sessions_status"), "research_sessions", ["status"])
    op.create_index(op.f("ix_research_sessions_verification_session_id"), "research_sessions", ["verification_session_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_research_sessions_verification_session_id"), table_name="research_sessions")
    op.drop_index(op.f("ix_research_sessions_status"), table_name="research_sessions")
    op.drop_index(op.f("ix_research_sessions_user_id"), table_name="research_sessions")
    op.drop_table("research_sessions")
