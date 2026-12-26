"""PostgreSQL schema checks for Phase 2 source ingestion tables."""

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


async def test_source_tables_constraints_indexes_and_revision_exist_in_postgres() -> None:
    engine = create_async_engine(resolve_test_database_url(), poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            tables = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            assert {"users", "user_sessions", "sources", "source_chunks"} <= set(tables)

            source_columns = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_columns("sources")}
            )
            chunk_columns = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_columns("source_chunks")}
            )
            source_checks = await connection.run_sync(
                lambda sync: {c["name"] for c in inspect(sync).get_check_constraints("sources")}
            )
            chunk_checks = await connection.run_sync(
                lambda sync: {
                    c["name"] for c in inspect(sync).get_check_constraints("source_chunks")
                }
            )
            source_uniques = await connection.run_sync(
                lambda sync: {
                    tuple(u["column_names"])
                    for u in inspect(sync).get_unique_constraints("sources")
                }
            )
            chunk_uniques = await connection.run_sync(
                lambda sync: {
                    tuple(u["column_names"])
                    for u in inspect(sync).get_unique_constraints("source_chunks")
                }
            )
            source_fks = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("sources")
            )
            chunk_fks = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("source_chunks")
            )
            source_indexes = await connection.run_sync(
                lambda sync: {i["name"] for i in inspect(sync).get_indexes("sources")}
            )
            chunk_indexes = await connection.run_sync(
                lambda sync: {i["name"] for i in inspect(sync).get_indexes("source_chunks")}
            )
            revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))

        assert {
            "id",
            "user_id",
            "original_url",
            "normalized_url",
            "final_url",
            "domain",
            "status",
            "content_type",
            "title",
            "author",
            "published_date",
            "language",
            "canonical_url",
            "site_name",
            "extracted_text",
            "content_hash",
            "page_count",
            "fetched_at",
            "extracted_at",
            "error_code",
            "error_message",
            "created_at",
            "updated_at",
        } <= source_columns
        assert {
            "id",
            "source_id",
            "chunk_index",
            "text",
            "char_start",
            "char_end",
            "page_start",
            "page_end",
            "created_at",
        } <= chunk_columns
        assert {
            "ck_sources_content_hash_sha256_hex",
            "ck_sources_domain_present",
            "ck_sources_normalized_url_present",
            "ck_sources_page_count_non_negative",
        } <= source_checks
        assert {
            "ck_source_chunks_char_end_after_start",
            "ck_source_chunks_char_start_non_negative",
            "ck_source_chunks_chunk_index_non_negative",
            "ck_source_chunks_page_range_valid",
            "ck_source_chunks_page_start_positive",
        } <= chunk_checks
        assert ("user_id", "normalized_url") in source_uniques
        assert ("source_id", "chunk_index") in chunk_uniques
        assert any(
            fk["constrained_columns"] == ["user_id"]
            and fk["referred_table"] == "users"
            and fk["options"].get("ondelete") == "CASCADE"
            for fk in source_fks
        )
        assert any(
            fk["constrained_columns"] == ["source_id"]
            and fk["referred_table"] == "sources"
            and fk["options"].get("ondelete") == "CASCADE"
            for fk in chunk_fks
        )
        assert {
            "ix_sources_user_id",
            "ix_sources_domain",
            "ix_sources_status",
        } <= source_indexes
        assert "ix_source_chunks_source_id" in chunk_indexes
        assert revision == "0006_research"
    finally:
        await engine.dispose()
