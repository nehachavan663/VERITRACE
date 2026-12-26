"""Unit tests for deterministic sentence splitting and citation mapping."""

from __future__ import annotations

import pytest

from app.services.citation_mapping import parse_answer_citations


def test_single_sentence_with_trailing_citation_and_reference_url() -> None:
    text = "Apple was founded in 1976 [1].\n\nReferences:\n[1] https://example.com/apple-founding\n"
    parsed = parse_answer_citations(text)

    assert len(parsed.segments) == 1
    segment = parsed.segments[0]
    assert segment.sentence_index == 0
    assert segment.text == "Apple was founded in 1976 [1]."
    assert segment.model_text == "Apple was founded in 1976."
    assert text[segment.char_start : segment.char_end] == segment.text
    assert parsed.references == {"1": "https://example.com/apple-founding"}
    assert len(segment.citations) == 1
    citation = segment.citations[0]
    assert citation.marker == "[1]"
    assert citation.marker_type == "bracketed"
    assert citation.reference_key == "1"
    assert citation.source_url == "https://example.com/apple-founding"
    assert citation.is_trailing is True


def test_multiple_sentences_preserve_order_and_offsets() -> None:
    text = (
        "The bridge opened in 1998 [1]. It carries 40,000 vehicles a day [2]. "
        "Inspectors found no structural defects [3]."
    )
    parsed = parse_answer_citations(text)

    assert [segment.sentence_index for segment in parsed.segments] == [0, 1, 2]
    assert [segment.model_text for segment in parsed.segments] == [
        "The bridge opened in 1998.",
        "It carries 40,000 vehicles a day.",
        "Inspectors found no structural defects.",
    ]
    for segment in parsed.segments:
        assert text[segment.char_start : segment.char_end] == segment.text
        assert segment.citations[0].is_trailing is True


def test_citation_after_sentence_punctuation_attaches_to_preceding_sentence() -> None:
    text = "Apple was founded in 1976. [1] Its headquarters are in Cupertino. [2][3]"
    parsed = parse_answer_citations(text)

    assert [segment.model_text for segment in parsed.segments] == [
        "Apple was founded in 1976.",
        "Its headquarters are in Cupertino.",
    ]
    first, second = parsed.segments
    assert [citation.reference_key for citation in first.citations] == ["1"]
    assert [citation.reference_key for citation in second.citations] == ["2", "3"]
    assert all(citation.is_trailing for citation in first.citations + second.citations)


def test_multiple_and_range_citations_are_expanded_without_mutating_marker() -> None:
    text = "Fact one [1, 2]. Fact two [3-5]. Fact three [1; 2]."
    parsed = parse_answer_citations(text)

    assert [citation.reference_key for citation in parsed.segments[0].citations] == ["1", "2"]
    assert [citation.reference_key for citation in parsed.segments[1].citations] == [
        "3",
        "4",
        "5",
    ]
    assert [citation.reference_key for citation in parsed.segments[2].citations] == ["1", "2"]
    assert parsed.segments[0].citations[0].marker == "[1, 2]"
    assert parsed.segments[1].citations[0].marker == "[3-5]"


def test_inline_and_trailing_citation_positions_are_distinguished() -> None:
    text = "Apple was founded in 1976 [1] and is headquartered in Cupertino [2]."
    parsed = parse_answer_citations(text)

    assert len(parsed.segments) == 1
    segment = parsed.segments[0]
    assert segment.has_inline_citations is True
    assert [citation.reference_key for citation in segment.citations] == ["1", "2"]
    assert [citation.is_trailing for citation in segment.citations] == [False, True]
    assert segment.model_text == "Apple was founded in 1976 and is headquartered in Cupertino."


def test_inline_urls_are_captured_and_trimmed() -> None:
    text = (
        "The dam holds 120 million litres (see https://example.com/report). "
        "A second fact is cited here: https://example.org/source, and ends."
    )
    parsed = parse_answer_citations(text)

    assert len(parsed.segments) == 2
    first, second = parsed.segments
    assert first.citations[0].marker_type == "url"
    assert first.citations[0].marker == "https://example.com/report"
    assert first.citations[0].source_url == "https://example.com/report"
    assert first.citations[0].reference_key is None
    assert second.citations[0].marker == "https://example.org/source"
    assert second.citations[0].source_url == "https://example.org/source"
    assert "https://" not in first.model_text
    assert "https://" not in second.model_text
    # A parenthetical URL at the end is trailing; a URL followed by prose is inline.
    assert first.citations[0].is_trailing is True
    assert second.citations[0].is_trailing is False


def test_trailing_url_after_period_attaches_to_sentence() -> None:
    text = "The report found 82 percent capacity. https://example.com/report Next sentence."
    parsed = parse_answer_citations(text)

    assert [segment.model_text for segment in parsed.segments] == [
        "The report found 82 percent capacity.",
        "Next sentence.",
    ]
    assert parsed.segments[0].citations[0].source_url == "https://example.com/report"
    assert parsed.segments[0].citations[0].is_trailing is True


def test_reference_definitions_support_numbered_formats_and_are_not_claims() -> None:
    text = (
        "First fact [1]. Second fact [2].\n\n"
        "Sources:\n"
        "1. https://example.com/one\n"
        "2) https://example.com/two\n"
    )
    parsed = parse_answer_citations(text)

    assert len(parsed.segments) == 2
    assert parsed.references == {
        "1": "https://example.com/one",
        "2": "https://example.com/two",
    }
    assert parsed.segments[0].citations[0].source_url == "https://example.com/one"
    assert parsed.segments[1].citations[0].source_url == "https://example.com/two"


def test_unresolved_citation_marker_is_preserved_without_invented_url() -> None:
    parsed = parse_answer_citations("Fact with missing reference [9].")

    citation = parsed.segments[0].citations[0]
    assert citation.marker == "[9]"
    assert citation.reference_key == "9"
    assert citation.source_url is None


def test_decimal_numbers_do_not_split_sentences_but_abbreviations_are_best_effort() -> None:
    parsed = parse_answer_citations(
        "Revenue grew 3.5 percent in 2024. The next sentence explains why."
    )

    assert [segment.model_text for segment in parsed.segments] == [
        "Revenue grew 3.5 percent in 2024.",
        "The next sentence explains why.",
    ]


def test_newlines_bullets_and_non_ascii_terminators_split_sentences() -> None:
    text = "Intro line\n\n- First bullet claim.\n- Second bullet claim\u3002第三句\uff1f"
    parsed = parse_answer_citations(text)

    assert [segment.sentence_index for segment in parsed.segments] == [0, 1, 2, 3]
    assert [segment.model_text for segment in parsed.segments] == [
        "Intro line",
        "- First bullet claim.",
        "- Second bullet claim\u3002",
        "第三句\uff1f",
    ]
    for segment in parsed.segments:
        assert text[segment.char_start : segment.char_end] == segment.text


def test_standalone_url_produces_no_extractable_segments() -> None:
    parsed = parse_answer_citations("https://example.com/only-a-link")
    assert parsed.segments == ()


@pytest.mark.parametrize("text", ["", "   \n\t ", "[1]", "https://example.com/report"])
def test_empty_or_marker_only_input_produces_no_segments(text: str) -> None:
    assert parse_answer_citations(text).segments == ()


def test_five_billion_text_with_citation_and_mixed_brackets() -> None:
    text = "Apple was founded in 1976 [1][2]. It is in Cupertino [1]."
    parsed = parse_answer_citations(text)

    assert [c.reference_key for c in parsed.segments[0].citations] == ["1", "2"]
    assert [c.reference_key for c in parsed.segments[1].citations] == ["1"]
