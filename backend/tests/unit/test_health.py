"""Tests for liveness, readiness, error envelopes, and CORS."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints.health import database_ready


def test_root_points_to_docs_and_health(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "VERITRACE API"
    assert body["docs"] == "/docs"
    assert body["health"] == "/api/v1/health"


def test_liveness_does_not_require_database(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "VERITRACE API",
        "version": "0.1.0",
        "environment": "test",
    }


def test_readiness_returns_200_when_database_is_available(client: TestClient, app: FastAPI) -> None:
    app.dependency_overrides[database_ready] = lambda: True
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "VERITRACE API",
        "checks": {"database": "ok"},
    }


def test_readiness_returns_503_when_database_is_unavailable(
    client: TestClient, app: FastAPI
) -> None:
    app.dependency_overrides[database_ready] = lambda: False
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "service": "VERITRACE API",
        "checks": {"database": "unavailable"},
    }


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Not Found",
            "details": None,
        }
    }


def test_openapi_schema_is_served(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/health/ready" in schema["paths"]


def test_cors_preflight_allows_configured_origin(client: TestClient) -> None:
    origin = "http://localhost:5173"
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_cors_preflight_rejects_unknown_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://not-allowed.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 400
