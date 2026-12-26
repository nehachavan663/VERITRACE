"""Add submitted answers, extracted claims, and claim citations.

Revision ID: 0004_claims
Revises: 0003_sources
Create Date: 2026-12-26

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_claims"
down_revision: str | None = "0003_sources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ANSWER_STATUSES = (
    "PENDING",
    "EXTRACTING",
    "EXTRACTED",
    "FAILED",
)
_CITATION_STATUSES = (
    "NONE",
    "EXPLICIT",
    "AMBIGUOUS",
)
_ASSOCIATION_STATUSES = (
    "EXPLICIT",
    "AMBIGUOUS",
)


def upgrade() -> None:
    """Create answer extraction, claim, and citation association tables."""
    op.create_table(
        "answers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                *_ANSWER_STATUSES,
                name="answer_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            server_default="PENDING",
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=32), nullable=True),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("claim_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("non_verifiable_statements", sa.JSON(), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "claim_count >= 0",
            name=op.f("ck_answers_claim_count_non_negative"),
        ),
        sa.CheckConstraint(
            "length(original_text) > 0",
            name=op.f("ck_answers_original_text_present"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_answers_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_answers")),
    )
    op.create_index(op.f("ix_answers_status"), "answers", ["status"], unique=False)
    op.create_index(op.f("ix_answers_user_id"), "answers", ["user_id"], unique=False)

    op.create_table(
        "claims",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("answer_id", sa.Uuid(), nullable=False),
        sa.Column("claim_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("sentence_index", sa.Integer(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.Column(
            "citation_status",
            sa.Enum(
                *_CITATION_STATUSES,
                name="citation_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            server_default="NONE",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_end > char_start",
            name=op.f("ck_claims_char_end_after_start"),
        ),
        sa.CheckConstraint(
            "char_start >= 0",
            name=op.f("ck_claims_char_start_non_negative"),
        ),
        sa.CheckConstraint(
            "claim_index >= 0",
            name=op.f("ck_claims_claim_index_non_negative"),
        ),
        sa.CheckConstraint(
            "sentence_index >= 0",
            name=op.f("ck_claims_sentence_index_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["answer_id"],
            ["answers.id"],
            name=op.f("fk_claims_answer_id_answers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_claims")),
        sa.UniqueConstraint("answer_id", "claim_index", name="answer_claim_index"),
    )
    op.create_index(op.f("ix_claims_answer_id"), "claims", ["answer_id"], unique=False)

    op.create_table(
        "claim_citations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("citation_index", sa.Integer(), nullable=False),
        sa.Column("marker", sa.String(length=2048), nullable=False),
        sa.Column("marker_type", sa.String(length=16), nullable=False),
        sa.Column("reference_key", sa.String(length=64), nullable=True),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column(
            "association_status",
            sa.Enum(
                *_ASSOCIATION_STATUSES,
                name="citation_association_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("ambiguity_reason", sa.String(length=160), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "citation_index >= 0",
            name=op.f("ck_claim_citations_citation_index_non_negative"),
        ),
        sa.CheckConstraint(
            "length(marker) > 0",
            name=op.f("ck_claim_citations_marker_present"),
        ),
        sa.CheckConstraint(
            "marker_type IN ('bracketed', 'url')",
            name=op.f("ck_claim_citations_marker_type_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["claim_id"],
            ["claims.id"],
            name=op.f("fk_claim_citations_claim_id_claims"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["sources.id"],
            name=op.f("fk_claim_citations_source_id_sources"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_claim_citations")),
        sa.UniqueConstraint("claim_id", "citation_index", name="claim_citation_index"),
    )
    op.create_index(
        op.f("ix_claim_citations_claim_id"),
        "claim_citations",
        ["claim_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_claim_citations_source_id"),
        "claim_citations",
        ["source_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop claim citations, claims, and answers."""
    op.drop_index(op.f("ix_claim_citations_source_id"), table_name="claim_citations")
    op.drop_index(op.f("ix_claim_citations_claim_id"), table_name="claim_citations")
    op.drop_table("claim_citations")
    op.drop_index(op.f("ix_claims_answer_id"), table_name="claims")
    op.drop_table("claims")
    op.drop_index(op.f("ix_answers_user_id"), table_name="answers")
    op.drop_index(op.f("ix_answers_status"), table_name="answers")
    op.drop_table("answers")
