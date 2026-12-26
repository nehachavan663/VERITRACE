"""Tests for the Alembic revision chain."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def load_script_directory() -> ScriptDirectory:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    return ScriptDirectory.from_config(config)


def test_migration_history_has_a_single_head() -> None:
    script = load_script_directory()
    assert script.get_heads() == ["0006_research"]


def test_auth_migration_revises_the_baseline() -> None:
    script = load_script_directory()
    revision = script.get_revision("0002_auth")

    assert revision is not None
    assert revision.down_revision == "0001_baseline"
    assert Path(revision.path).name == "20261226_0002_auth.py"


def test_sources_migration_revises_auth() -> None:
    script = load_script_directory()
    revision = script.get_revision("0003_sources")

    assert revision is not None
    assert revision.down_revision == "0002_auth"
    assert Path(revision.path).name == "20261226_0003_sources.py"


def test_claims_migration_revises_sources() -> None:
    script = load_script_directory()
    revision = script.get_revision("0004_claims")

    assert revision is not None
    assert revision.down_revision == "0003_sources"
    assert Path(revision.path).name == "20261226_0004_claims.py"


def test_verification_migration_revises_claims() -> None:
    script = load_script_directory()
    revision = script.get_revision("0005_verification")

    assert revision is not None
    assert revision.down_revision == "0004_claims"
    assert Path(revision.path).name == "20261226_0005_verification.py"


def test_research_migration_revises_verification() -> None:
    script = load_script_directory()
    revision = script.get_revision("0006_research")

    assert revision is not None
    assert revision.down_revision == "0005_verification"
    assert Path(revision.path).name == "20261226_0006_research.py"
