"""Baseline revision.

Phase 0 defines no domain tables yet. This empty revision establishes the
migration history so Phase 1 can build on a known head.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-26

"""

from collections.abc import Sequence

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply the migration (no schema changes in Phase 0)."""
    pass


def downgrade() -> None:
    """Revert the migration (no schema changes in Phase 0)."""
    pass
