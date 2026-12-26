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
    assert script.get_heads() == ["0002_auth"]


def test_auth_migration_revises_the_baseline() -> None:
    script = load_script_directory()
    revision = script.get_revision("0002_auth")

    assert revision is not None
    assert revision.down_revision == "0001_baseline"
    assert Path(revision.path).name == "20261226_0002_auth.py"
