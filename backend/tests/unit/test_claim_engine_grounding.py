from app.services.claim_engine import SYSTEM_INSTRUCTION, _is_grounded


def test_grounding_accepts_simple_inflection_change() -> None:
    source = (
        "It is also the most populous city in the country, serving as the political "
        "heart of France."
    )
    claim = "It serves as the political heart of France."
    assert _is_grounded(claim, source) is True


def test_grounding_accepts_other_safe_inflections() -> None:
    assert _is_grounded("Paris served as the capital.", "Paris serving as the capital.") is True
    assert _is_grounded("The towers stand tall.", "The tower stands tall.") is True


def test_grounding_rejects_genuinely_new_word() -> None:
    source = "Paris is the capital of France."
    claim = "Paris is the invented capital of France."
    assert _is_grounded(claim, source) is False


def test_grounding_rejects_unrelated_new_fact() -> None:
    source = "It serves as the political heart of France."
    claim = "It serves as the political heart of Germany."
    assert _is_grounded(claim, source) is False


def test_grounding_still_requires_numbers_to_match() -> None:
    source = "France has 13 regions."
    assert _is_grounded("France has 13 regions.", source) is True
    assert _is_grounded("France has 14 regions.", source) is False


def test_system_instruction_requires_exact_wording() -> None:
    lower = " ".join(SYSTEM_INSTRUCTION.lower().split())
    assert "exact wording" in lower
    assert "verb forms" in lower
    assert "do not introduce synonyms" in lower
    assert "directly grounded" in lower
