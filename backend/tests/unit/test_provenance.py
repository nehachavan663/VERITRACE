from uuid import uuid4

from app.models.verification import EvidenceStance
from app.schemas.verification import EvidencePassageResponse
from app.services.provenance import detect_evidence_provenance


def test_detects_according_to_attribution() -> None:
    prov = detect_evidence_provenance(
        passage_text="According to Britannica, Paris is the capital of France.",
        quote_text="Paris is the capital of France.",
    )
    assert prov.type == "quoted_source_mentioned"
    assert prov.mentioned_source_name == "Britannica"


def test_detects_as_reported_by_attribution() -> None:
    prov = detect_evidence_provenance(
        passage_text="As reported by Reuters, markets rose on Friday.",
        quote_text=None,
    )
    assert prov.type == "quoted_source_mentioned"
    assert prov.mentioned_source_name == "Reuters"


def test_ordinary_subject_describes_is_not_attribution() -> None:
    prov = detect_evidence_provenance(
        passage_text="Paris describes a beautiful city in spring.",
        quote_text=None,
    )
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_ordinary_subject_reports_is_not_attribution() -> None:
    prov = detect_evidence_provenance(
        passage_text="France reports higher tourism numbers.",
        quote_text=None,
    )
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_ordinary_mention_is_not_attribution() -> None:
    prov = detect_evidence_provenance(
        passage_text="Britannica is an encyclopedia.",
        quote_text=None,
    )
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_ambiguous_attribution_like_wording_returns_safe_default() -> None:
    prov = detect_evidence_provenance(
        passage_text="Britannica describes Paris as the capital of France.",
        quote_text=None,
    )
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_no_attribution_returns_page_evidence() -> None:
    prov = detect_evidence_provenance(
        passage_text="Paris is the capital of France.",
        quote_text="Paris is the capital of France.",
    )
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_does_not_guess_from_missing_text() -> None:
    prov = detect_evidence_provenance(passage_text=None, quote_text=None)
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_empty_passage_text_returns_safe_default() -> None:
    prov = detect_evidence_provenance(passage_text="", quote_text="   ")
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_url_containing_britannica_does_not_generate_attribution() -> None:
    # Detector only sees passage/quote text; URL is not an input.
    prov = detect_evidence_provenance(
        passage_text="Paris is the capital of France.",
        quote_text="Paris is the capital of France.",
    )
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_title_containing_britannica_does_not_generate_attribution() -> None:
    # Detector only sees passage/quote text; title is not an input.
    prov = detect_evidence_provenance(
        passage_text="Paris is the capital and largest city of France.",
        quote_text=None,
    )
    assert prov.type == "page_evidence"
    assert prov.mentioned_source_name is None


def test_evidence_response_includes_computed_provenance_and_preserves_fields() -> None:
    ep = EvidencePassageResponse.model_validate(
        {
            "id": uuid4(),
            "source_id": uuid4(),
            "evidence_index": 0,
            "source_url": "https://example.com/page",
            "source_title": "Example Page",
            "passage_text": "According to Britannica, Paris is the capital of France.",
            "quote_text": "Paris is the capital of France.",
            "char_start": 10,
            "char_end": 40,
            "page_start": 1,
            "page_end": 1,
            "stance": EvidenceStance.SUPPORTS,
            "quote_verified": True,
        }
    )
    assert ep.source_url == "https://example.com/page"
    assert ep.quote_text == "Paris is the capital of France."
    assert ep.char_start == 10
    assert ep.page_end == 1
    assert ep.provenance is not None
    assert ep.provenance.type == "quoted_source_mentioned"
    assert ep.provenance.mentioned_source_name == "Britannica"


def test_evidence_response_defaults_to_page_evidence_without_attribution() -> None:
    ep = EvidencePassageResponse.model_validate(
        {
            "id": uuid4(),
            "source_id": None,
            "evidence_index": 1,
            "source_url": "https://example.com/other",
            "source_title": "Britannica says hi",  # title should not trigger attribution
            "passage_text": "Paris is the capital of France.",
            "quote_text": None,
            "char_start": None,
            "char_end": None,
            "page_start": None,
            "page_end": None,
            "stance": EvidenceStance.NEUTRAL,
            "quote_verified": False,
        }
    )
    assert ep.provenance is not None
    assert ep.provenance.type == "page_evidence"
    assert ep.provenance.mentioned_source_name is None
