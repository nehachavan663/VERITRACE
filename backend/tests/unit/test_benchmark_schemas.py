from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.benchmark import (
    FindRequest,
    FindResult,
    InspectRequest,
    OpenRequest,
    OpenResponse,
)


def test_find_request_accepts_contract_and_optional_fields() -> None:
    req = FindRequest.model_validate(
        {
            "contract": "agent-search/1",
            "query": "Pine Harbor ferry",
            "role": None,
            "freshness": None,
            "source": {"search_url": "https://example.test/search"},
            "account": {
                "username": "u",
                "password": "p",
                "login_url": "https://example.test/login",
                "cookie": "c=1",
            },
        }
    )
    assert req.contract == "agent-search/1"
    assert req.source is not None
    assert req.source.search_url == "https://example.test/search"


def test_find_request_rejects_bad_contract() -> None:
    with pytest.raises(ValidationError):
        FindRequest.model_validate(
            {"contract": "wrong", "query": "q", "role": None, "freshness": None}
        )


def test_find_result_validates_date_trust_why() -> None:
    ok = FindResult(url="https://example.com", title="t", date="2026-12-26", trust=0.5, why="x")
    assert ok.date == "2026-12-26"
    with pytest.raises(ValidationError):
        FindResult(url="https://example.com", title="t", date="26-12-2026", trust=0.5, why="x")
    with pytest.raises(ValidationError):
        FindResult(url="https://example.com", title="t", date=None, trust=1.5, why="x")
    with pytest.raises(ValidationError):
        FindResult(url="https://example.com", title="t", date=None, trust=0.5, why="x" * 301)


def test_inspect_and_open_require_fields() -> None:
    InspectRequest.model_validate(
        {"contract": "agent-search/1", "url": "https://e.com", "query": "q"}
    )
    OpenRequest.model_validate(
        {"contract": "agent-search/1", "url": "https://e.com", "slice_id": "s1"}
    )
    with pytest.raises(ValidationError):
        OpenRequest.model_validate(
            {"contract": "agent-search/1", "url": "https://e.com", "slice_id": ""}
        )


def test_open_response_date_validation() -> None:
    OpenResponse.model_validate(
        {"slice_id": "s1", "kind": "section", "content": "hi", "date": None, "warnings": []}
    )
    with pytest.raises(ValidationError):
        OpenResponse.model_validate(
            {"slice_id": "s1", "kind": "section", "content": "hi", "date": "bad", "warnings": []}
        )
