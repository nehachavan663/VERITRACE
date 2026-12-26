"""Add verification sessions, claim verdicts, and evidence passages.

Revision ID: 0005_verification
Revises: 0004_claims
Create Date: 2026-12-26

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_verification"
down_revision: str | None = "0004_claims"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VERIFICATION_STATUSES = ("PENDING", "RUNNING", "COMPLETED", "FAILED")
_VERDICTS = ("SUPPORTED", "CONTRADICTED", "UNSUPPORTED", "INSUFFICIENT_EVIDENCE")
_STANCES = ("SUPPORTS", "CONTRADICTS", "NEUTRAL")


def upgrade() -> None:
    op.create_table(
        "verification_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("answer_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(*_VERIFICATION_STATUSES, name="verification_status", native_enum=False, length=16),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("claim_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("supported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("contradicted_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unsupported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("insufficient_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("claim_count >= 0", name="verification_claim_count_non_negative"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["answer_id"], ["answers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_verification_sessions_user_id"), "verification_sessions", ["user_id"])
    op.create_index(op.f("ix_verification_sessions_answer_id"), "verification_sessions", ["answer_id"])
    op.create_index(op.f("ix_verification_sessions_status"), "verification_sessions", ["status"])

    op.create_table(
        "claim_verifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("claim_index", sa.Integer(), nullable=False),
        sa.Column(
            "verdict",
            sa.Enum(*_VERDICTS, name="verification_verdict", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("citation_summary", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("claim_index >= 0", name="verification_claim_index_non_negative"),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="verification_confidence_range"),
        sa.ForeignKeyConstraint(["session_id"], ["verification_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_claim_verifications_session_id"), "claim_verifications", ["session_id"])
    op.create_index(op.f("ix_claim_verifications_claim_id"), "claim_verifications", ["claim_id"])

    op.create_table(
        "evidence_passages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_verification_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("evidence_index", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=False),
        sa.Column("source_title", sa.String(length=1000), nullable=True),
        sa.Column("passage_text", sa.Text(), nullable=False),
        sa.Column("quote_text", sa.Text(), nullable=True),
        sa.Column("char_start", sa.Integer(), nullable=True),
        sa.Column("char_end", sa.Integer(), nullable=True),
        sa.Column("page_start", sa.Integer(), nullable=True),
        sa.Column("page_end", sa.Integer(), nullable=True),
        sa.Column(
            "stance",
            sa.Enum(*_STANCES, name="evidence_stance", native_enum=False, length=16),
            nullable=False,
            server_default="NEUTRAL",
        ),
        sa.Column("quote_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("evidence_index >= 0", name="evidence_index_non_negative"),
        sa.ForeignKeyConstraint(["claim_verification_id"], ["claim_verifications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_evidence_passages_claim_verification_id"), "evidence_passages", ["claim_verification_id"])
    op.create_index(op.f("ix_evidence_passages_source_id"), "evidence_passages", ["source_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_evidence_passages_source_id"), table_name="evidence_passages")
    op.drop_index(op.f("ix_evidence_passages_claim_verification_id"), table_name="evidence_passages")
    op.drop_table("evidence_passages")
    op.drop_index(op.f("ix_claim_verifications_claim_id"), table_name="claim_verifications")
    op.drop_index(op.f("ix_claim_verifications_session_id"), table_name="claim_verifications")
    op.drop_table("claim_verifications")
    op.drop_index(op.f("ix_verification_sessions_status"), table_name="verification_sessions")
    op.drop_index(op.f("ix_verification_sessions_answer_id"), table_name="verification_sessions")
    op.drop_index(op.f("ix_verification_sessions_user_id"), table_name="verification_sessions")
    op.drop_table("verification_sessions")
