"""Schema checks for Phase 3 answer/claim extraction tables."""

import os

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.integration.conftest import resolve_test_database_url

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_DB_TESTS") != "1",
        reason="Set RUN_DB_TESTS=1 and a reachable DATABASE_URL to run database tests.",
    ),
]


async def test_claim_tables_constraints_indexes_and_revision_exist_in_postgres() -> None:
    engine = create_async_engine(resolve_test_database_url(), poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            tables = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            assert {
                "users",
                "user_sessions",
                "sources",
                "source_chunks",
                "answers",
                "claims",
                "claim_citations",
            } <= set(tables)

            answer_columns = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_columns("answers")}
            )
            claim_columns = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_columns("claims")}
            )
            citation_columns = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_columns("claim_citations")}
            )
            answer_checks = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_check_constraints("answers")}
            )
            claim_checks = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_check_constraints("claims")}
            )
            citation_checks = await connection.run_sync(
                lambda sync: {
                    c["name"] for c in inspect(sync).get_check_constraints("claim_citations")
                }
            )
            claim_uniques = await connection.run_sync(
                lambda sync: {
                    tuple(u["column_names"]) for u in inspect(sync).get_unique_constraints("claims")
                }
            )
            citation_uniques = await connection.run_sync(
                lambda sync: {
                    tuple(u["column_names"])
                    for u in inspect(sync).get_unique_constraints("claim_citations")
                }
            )
            answer_fks = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("answers")
            )
            claim_fks = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("claims")
            )
            citation_fks = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("claim_citations")
            )
            answer_indexes = await connection.run_sync(
                lambda sync: {i["name"] for i in inspect(sync).get_indexes("answers")}
            )
            claim_indexes = await connection.run_sync(
                lambda sync: {i["name"] for i in inspect(sync).get_indexes("claims")}
            )
            citation_indexes = await connection.run_sync(
                lambda sync: {i["name"] for i in inspect(sync).get_indexes("claim_citations")}
            )
            revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))

        assert {
            "id",
            "user_id",
            "original_text",
            "status",
            "provider",
            "model",
            "claim_count",
            "non_verifiable_statements",
            "error_code",
            "error_message",
            "extracted_at",
            "created_at",
            "updated_at",
        } <= answer_columns
        assert {
            "id",
            "answer_id",
            "claim_index",
            "text",
            "sentence_index",
            "char_start",
            "char_end",
            "citation_status",
            "created_at",
        } <= claim_columns
        assert {
            "id",
            "claim_id",
            "citation_index",
            "marker",
            "marker_type",
            "reference_key",
            "source_url",
            "source_id",
            "association_status",
            "ambiguity_reason",
            "created_at",
        } <= citation_columns
        assert {
            "ck_answers_claim_count_non_negative",
            "ck_answers_original_text_present",
        } <= answer_checks
        assert {
            "ck_claims_char_end_after_start",
            "ck_claims_char_start_non_negative",
            "ck_claims_claim_index_non_negative",
            "ck_claims_sentence_index_non_negative",
        } <= claim_checks
        assert {
            "ck_claim_citations_citation_index_non_negative",
            "ck_claim_citations_marker_present",
            "ck_claim_citations_marker_type_valid",
        } <= citation_checks
        assert ("answer_id", "claim_index") in claim_uniques
        assert ("claim_id", "citation_index") in citation_uniques
        assert any(
            fk["constrained_columns"] == ["user_id"]
            and fk["referred_table"] == "users"
            and fk["options"].get("ondelete") == "CASCADE"
            for fk in answer_fks
        )
        assert any(
            fk["constrained_columns"] == ["answer_id"]
            and fk["referred_table"] == "answers"
            and fk["options"].get("ondelete") == "CASCADE"
            for fk in claim_fks
        )
        assert any(
            fk["constrained_columns"] == ["claim_id"]
            and fk["referred_table"] == "claims"
            and fk["options"].get("ondelete") == "CASCADE"
            for fk in citation_fks
        )
        assert any(
            fk["constrained_columns"] == ["source_id"]
            and fk["referred_table"] == "sources"
            and fk["options"].get("ondelete") == "SET NULL"
            for fk in citation_fks
        )
        assert {"ix_answers_user_id", "ix_answers_status"} <= answer_indexes
        assert "ix_claims_answer_id" in claim_indexes
        assert {
            "ix_claim_citations_claim_id",
            "ix_claim_citations_source_id",
        } <= citation_indexes
        assert revision == "0006_research"
    finally:
        await engine.dispose()
