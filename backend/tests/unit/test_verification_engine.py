from __future__ import annotations

import pytest

from app.core.config import Settings
from app.models.claim import CitationStatus, Claim
from app.models.source import Source, SourceStatus
from app.models.source_chunk import SourceChunk
from app.providers.base import ProviderTimeoutError
from app.services.verification_engine import EvidenceCandidate, _evaluate_claim, _quote_is_verified


class FakeProvider:
    def __init__(self, payload: str):
        self.payload = payload

    async def generate_structured(self, **kwargs):  # type: ignore[no-untyped-def]
        return self.payload


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret_key="test-secret-key-with-at-least-32-characters",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
    )


def _claim() -> Claim:
    return Claim(
        claim_index=0,
        text="The Eiffel Tower is in Paris.",
        sentence_index=0,
        char_start=0,
        char_end=30,
        citation_status=CitationStatus.EXPLICIT,
    )


def _candidate(text: str) -> EvidenceCandidate:
    source = Source(
        original_url="https://example.com",
        normalized_url="https://example.com",
        domain="example.com",
        status=SourceStatus.EXTRACTED,
    )
    chunk = SourceChunk(chunk_index=0, text=text, char_start=0, char_end=len(text))
    return EvidenceCandidate(
        source=source,
        chunk=chunk,
        passage_text=text,
        source_url="https://example.com",
        source_title="Example",
    )


@pytest.mark.asyncio
async def test_missing_citation_is_unsupported() -> None:
    verdict, _, explanation, _ = await _evaluate_claim(
        provider=None,
        settings=_settings(),
        claim=_claim(),
        candidates=[],
        inaccessible=[],
        has_readable_source=False,
        has_citations=False,
    )
    assert verdict.value == "UNSUPPORTED"
    assert "No citation" in explanation


@pytest.mark.asyncio
async def test_inaccessible_source_is_insufficient() -> None:
    source = Source(
        original_url="https://example.com",
        normalized_url="https://example.com",
        domain="example.com",
        status=SourceStatus.FAILED,
        error_message="timeout",
    )
    verdict, _, _, _ = await _evaluate_claim(
        provider=None,
        settings=_settings(),
        claim=_claim(),
        candidates=[],
        inaccessible=[source],
        has_readable_source=False,
        has_citations=True,
    )
    assert verdict.value == "INSUFFICIENT_EVIDENCE"


@pytest.mark.asyncio
async def test_supported_requires_verified_quote() -> None:
    provider = FakeProvider(
        '{"verdict":"SUPPORTED","confidence":0.9,"explanation":"ok",'
        '"evidence":[{"passage_index":0,"stance":"SUPPORTS",'
        '"quote_text":"The Eiffel Tower is in Paris"}]}'
    )
    verdict, _, _, evidence = await _evaluate_claim(
        provider=provider,
        settings=_settings(),
        claim=_claim(),
        candidates=[_candidate("The Eiffel Tower is in Paris and opened in 1889.")],
        inaccessible=[],
        has_readable_source=True,
        has_citations=True,
    )
    assert verdict.value == "SUPPORTED"
    assert evidence[0]["quote_text"] == "The Eiffel Tower is in Paris"


@pytest.mark.asyncio
async def test_invented_quote_is_rejected() -> None:
    provider = FakeProvider(
        '{"verdict":"SUPPORTED","confidence":0.9,"explanation":"ok",'
        '"evidence":[{"passage_index":0,"stance":"SUPPORTS",'
        '"quote_text":"This quote does not exist."}]}'
    )
    verdict, _, explanation, _ = await _evaluate_claim(
        provider=provider,
        settings=_settings(),
        claim=_claim(),
        candidates=[_candidate("The Eiffel Tower is in Paris and opened in 1889.")],
        inaccessible=[],
        has_readable_source=True,
        has_citations=True,
    )
    assert verdict.value == "INSUFFICIENT_EVIDENCE"
    assert "verifiable quote" in explanation.lower()


@pytest.mark.asyncio
async def test_contradicted_verdict() -> None:
    provider = FakeProvider(
        '{"verdict":"CONTRADICTED","confidence":0.8,"explanation":"Source says London.",'
        '"evidence":[{"passage_index":0,"stance":"CONTRADICTS",'
        '"quote_text":"The Eiffel Tower is in London."}]}'
    )
    verdict, _, _, _ = await _evaluate_claim(
        provider=provider,
        settings=_settings(),
        claim=_claim(),
        candidates=[_candidate("The Eiffel Tower is in London.")],
        inaccessible=[],
        has_readable_source=True,
        has_citations=True,
    )
    assert verdict.value == "CONTRADICTED"


def test_quote_verification_normalizes_whitespace() -> None:
    assert _quote_is_verified("Eiffel Tower   is in Paris", "The Eiffel Tower is in Paris.")


@pytest.mark.asyncio
async def test_readable_source_unsupported_verdict() -> None:
    provider = FakeProvider(
        '{"verdict":"UNSUPPORTED","confidence":0.7,'
        '"explanation":"Source does not mention this.",'
        '"evidence":[{"passage_index":0,"stance":"NEUTRAL",'
        '"quote_text":"Apple makes phones and computers."}]}'
    )
    verdict, _, explanation, evidence = await _evaluate_claim(
        provider=provider,
        settings=_settings(),
        claim=_claim(),
        candidates=[_candidate("Apple makes phones and computers.")],
        inaccessible=[],
        has_readable_source=True,
        has_citations=True,
    )
    assert verdict.value == "UNSUPPORTED"
    assert "mention" in explanation.lower() or explanation
    assert evidence[0]["quote_text"] == "Apple makes phones and computers."


@pytest.mark.asyncio
async def test_provider_failure_returns_insufficient_evidence() -> None:
    class TimeoutProvider:
        async def generate_structured(self, **kwargs):  # type: ignore[no-untyped-def]
            raise ProviderTimeoutError()

    verdict, _, explanation, _ = await _evaluate_claim(
        provider=TimeoutProvider(),
        settings=_settings(),
        claim=_claim(),
        candidates=[_candidate("The Eiffel Tower is in Paris.")],
        inaccessible=[],
        has_readable_source=True,
        has_citations=True,
    )
    assert verdict.value == "INSUFFICIENT_EVIDENCE"
    assert "timed out" in explanation.lower() or "could not" in explanation.lower()
