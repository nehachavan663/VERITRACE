"""Unit tests for chunking, offsets, ordering, overlap, and page references."""

import pytest

from app.services.chunking import PageRange, chunk_text, normalize_extracted_text


def test_short_text_produces_one_exact_chunk() -> None:
    text = "A compact factual passage."
    chunks = chunk_text(text, chunk_size=200, overlap=20)

    assert len(chunks) == 1
    assert chunks[0].text == text
    assert chunks[0].char_start == 0
    assert chunks[0].char_end == len(text)
    assert chunks[0].page_start is None
    assert chunks[0].page_end is None


def test_chunks_are_ordered_offsets_are_exact_and_overlap() -> None:
    sentences = " ".join(
        f"Sentence {index} explains one distinct factual detail about the topic."
        for index in range(40)
    )
    chunks = chunk_text(sentences, chunk_size=220, overlap=40)

    assert len(chunks) > 3
    for index, chunk in enumerate(chunks):
        assert sentences[chunk.char_start : chunk.char_end] == chunk.text
        assert chunk.char_start < chunk.char_end
        assert chunk.text == chunk.text.strip()
        if index > 0:
            previous = chunks[index - 1]
            assert chunk.char_start > previous.char_start
            assert chunk.char_start < previous.char_end
            assert chunk.char_start <= previous.char_end
    # Chunks prefer ending on sentence punctuation rather than mid-word.
    for chunk in chunks[:-1]:
        assert chunk.text[-1] in ".!?"


def test_long_unbroken_token_hard_cuts_without_losing_text() -> None:
    text = "x" * 250
    chunks = chunk_text(text, chunk_size=100, overlap=20)

    assert chunks[0].char_start == 0
    assert chunks[-1].char_end == len(text)
    for chunk in chunks:
        assert text[chunk.char_start : chunk.char_end] == chunk.text
    assert all(chunk.char_end - chunk.char_start <= 100 for chunk in chunks)


def test_page_ranges_map_chunks_to_start_and_end_pages() -> None:
    page_one = "Page one starts with a factual sentence. " * 4
    page_two = "Page two continues the argument. " * 4
    separator = "\n\n"
    combined = page_one.strip() + separator + page_two.strip()
    first = PageRange(page_number=1, start=0, end=len(page_one.strip()))
    second_start = first.end + len(separator)
    second = PageRange(page_number=2, start=second_start, end=len(combined))

    chunks = chunk_text(
        combined,
        chunk_size=180,
        overlap=20,
        page_ranges=(first, second),
    )

    assert len(chunks) >= 2
    assert any(chunk.page_start == 1 for chunk in chunks)
    assert any(chunk.page_end == 2 for chunk in chunks)
    for chunk in chunks:
        assert combined[chunk.char_start : chunk.char_end] == chunk.text
        assert chunk.page_start is not None and chunk.page_end is not None
        assert chunk.page_start <= chunk.page_end


def test_normalize_extracted_text_tidies_whitespace() -> None:
    raw = "  Line one  \r\n\r\n\r\nLine\u00a0two\t \rThird  "

    assert normalize_extracted_text(raw) == "Line one\n\nLine two\nThird"


def test_empty_text_has_no_chunks() -> None:
    assert chunk_text("", chunk_size=100, overlap=10) == []


def test_invalid_chunk_settings_raise() -> None:
    with pytest.raises(ValueError):
        chunk_text("hello", chunk_size=100, overlap=100)
    with pytest.raises(ValueError):
        chunk_text("hello", chunk_size=0, overlap=0)
