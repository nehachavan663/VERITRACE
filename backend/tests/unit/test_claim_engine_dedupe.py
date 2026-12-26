from app.services import claim_engine
from app.services.citation_mapping import parse_answer_citations
from app.services.claim_engine import (
    ClaimExtractionPlan,
    _build_plan,
    _ModelClaim,
    _ModelExtraction,
    _ModelNonVerifiable,
)


def _plan(
    text: str,
    claims: list[dict[str, object]],
    non_verifiable: list[dict[str, object]] | None = None,
) -> ClaimExtractionPlan:
    parsed = parse_answer_citations(text)
    extraction = _ModelExtraction(
        claims=[_ModelClaim(**c) for c in claims],
        non_verifiable=[_ModelNonVerifiable(**n) for n in (non_verifiable or [])],
    )
    return _build_plan(parsed, extraction, max_claims=100)


def test_dedupe_removes_clear_redundant_subset_same_sentence() -> None:
    text = "Paris is the official capital and most populous city of France."
    plan = _plan(
        text,
        claims=[
            {"sentence_index": 0, "text": "Paris is the capital of France."},
            {
                "sentence_index": 0,
                "text": "Paris is the official capital and most populous city of France.",
            },
        ],
    )
    assert [c.text for c in plan.claims] == [
        "Paris is the official capital and most populous city of France."
    ]


def test_dedupe_keeps_temporal_fact_claim() -> None:
    text = (
        "Paris is the official capital and most populous city of France, and has held "
        "this status for most of the past 1,500 years."
    )
    plan = _plan(
        text,
        claims=[
            {
                "sentence_index": 0,
                "text": "Paris is the official capital and most populous city of France.",
            },
            {
                "sentence_index": 0,
                "text": (
                    "Paris has held the status of official capital and most populous city "
                    "of France for most of the past 1,500 years."
                ),
            },
        ],
    )
    assert len(plan.claims) == 2
    assert any("1,500 years" in c.text for c in plan.claims)


def test_dedupe_keeps_different_entities() -> None:
    text = "Paris is in France and Berlin is in Germany."
    plan = _plan(
        text,
        claims=[
            {"sentence_index": 0, "text": "Paris is in France."},
            {"sentence_index": 0, "text": "Berlin is in Germany."},
        ],
    )
    assert len(plan.claims) == 2


def test_dedupe_keeps_different_numbers() -> None:
    text = "France has 13 regions and 101 departments."
    plan = _plan(
        text,
        claims=[
            {"sentence_index": 0, "text": "France has 13 regions."},
            {"sentence_index": 0, "text": "France has 101 departments."},
        ],
    )
    assert len(plan.claims) == 2


def test_dedupe_does_not_cross_sentence_boundaries() -> None:
    text = "Paris is the capital of France. Paris is the capital of France."
    plan = _plan(
        text,
        claims=[
            {"sentence_index": 0, "text": "Paris is the capital of France."},
            {"sentence_index": 1, "text": "Paris is the capital of France."},
        ],
    )
    assert len(plan.claims) == 2
    assert [c.sentence_index for c in plan.claims] == [0, 1]


def test_exact_duplicate_behavior_unchanged() -> None:
    text = "Paris is the capital of France."
    try:
        _plan(
            text,
            claims=[
                {"sentence_index": 0, "text": "Paris is the capital of France."},
                {"sentence_index": 0, "text": "Paris is the capital of France."},
            ],
        )
    except claim_engine.ClaimExtractionError as exc:
        assert exc.code == "invalid_model_output"
    else:
        raise AssertionError("Expected duplicate claim to be rejected")


def test_dedupe_does_not_make_ungrounded_claim_pass() -> None:
    # Dedup only runs on already-validated claims; ungrounded claims must still fail.
    text = "Paris is the capital of France."
    try:
        _plan(
            text,
            claims=[
                {"sentence_index": 0, "text": "Paris is the capital of Germany."},
            ],
        )
    except claim_engine.ClaimExtractionError as exc:
        assert exc.code == "invalid_model_output"
    else:
        raise AssertionError("Expected ungrounded claim to be rejected")
