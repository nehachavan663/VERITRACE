"""Integration test that requires a live PostgreSQL instance."""

import os

import pytest
from fastapi.testclient import TestClient

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_DB_TESTS") != "1",
        reason="Set RUN_DB_TESTS=1 and a reachable DATABASE_URL to run database tests.",
    ),
]


def test_readiness_confirms_live_postgres_connection(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200, response.text
    assert response.json() == {
        "status": "ready",
        "service": "VERITRACE API",
        "checks": {"database": "ok"},
    }
