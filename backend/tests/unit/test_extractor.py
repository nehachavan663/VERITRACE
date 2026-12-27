"""Unit tests for HTML/PDF extraction, metadata, statuses, and chunking."""

from __future__ import annotations

import base64

import pytest

from app.core.config import Settings
from app.models.source import SourceStatus
from app.services.extractor import ExtractionError, extract_document
from app.services.fetcher import FetchedDocument
from tests.helpers import build_pdf

ARTICLE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Bridge Safety Report | Example News</title>
  <meta name="author" content="Ada Lovelace">
  <meta property="article:published_time" content="2024-05-01T10:00:00Z">
  <link rel="canonical" href="https://example.com/canonical-report">
</head>
<body>
  <nav>Home About Subscribe</nav>
  <div class="cookie-banner">Accept all cookies</div>
  <main>
    <article>
      <h1>Bridge Safety Report</h1>
      <p>The north bridge passed its 2024 structural inspection with no critical defects.</p>
      <p>Engineers recorded a maximum load deflection of 14 millimetres under test conditions.</p>
    </article>
  </main>
  <aside>Related: celebrity news</aside>
  <footer>Copyright Example News</footer>
</body>
</html>
"""


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "jwt_secret_key": "extractor-test-secret-0123456789abcdef0123456789abcdef",
        "source_chunk_size_chars": 200,
        "source_chunk_overlap_chars": 30,
        "source_max_pdf_pages": 10,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def document(
    body: bytes,
    *,
    content_type: str = "text/html",
    charset: str | None = "utf-8",
    final_url: str = "https://example.com/report",
) -> FetchedDocument:
    return FetchedDocument(
        requested_url="https://example.com/report",
        final_url=final_url,
        content_type=content_type,
        charset=charset,
        body=body,
    )


def test_extracts_main_html_content_and_metadata_without_boilerplate() -> None:
    extracted = extract_document(document(ARTICLE_HTML.encode()), make_settings())

    assert extracted.status is SourceStatus.EXTRACTED
    assert extracted.content_type == "text/html"
    assert extracted.title == "Bridge Safety Report"
    assert extracted.author == "Ada Lovelace"
    assert extracted.published_date is not None
    assert extracted.published_date.startswith("2024-05-01")
    assert extracted.language == "en"
    assert extracted.canonical_url == "https://example.com/canonical-report"
    assert extracted.site_name == "example.com"
    assert "structural inspection" in extracted.text
    assert "14 millimetres" in extracted.text
    assert "Accept all cookies" not in extracted.text
    assert "Home About Subscribe" not in extracted.text
    assert "Copyright Example News" not in extracted.text
    assert len(extracted.content_hash) == 64
    assert extracted.chunks
    for chunk in extracted.chunks:
        assert extracted.text[chunk.char_start : chunk.char_end] == chunk.text
        assert chunk.page_start is None


def test_handles_malformed_html_and_declared_windows_1252_encoding() -> None:
    body = (
        "<html><head><meta charset='windows-1252'><title>Caf\xe9 note</title></head>"
        "<body><article><p>Caf\xe9 owners reported a decisive 4.2 percent rise.</p>"
        "</article></body></html>"
    ).encode("windows-1252")

    extracted = extract_document(
        document(body, charset=None),
        make_settings(),
    )

    assert extracted.status is SourceStatus.EXTRACTED
    assert "Café" in extracted.text
    assert "4.2 percent" in extracted.text


def test_falls_back_to_utf8_replacement_for_invalid_bytes() -> None:
    body = (
        b"<html><head><title>Bad bytes</title></head><body><p>"
        + b"\xff" * 3
        + (b" readable claim remains.</p></body></html>")
    )
    extracted = extract_document(document(body, charset="not-a-charset"), make_settings())

    assert extracted.status is SourceStatus.EXTRACTED
    assert "readable claim remains." in extracted.text


def test_html_with_no_readable_content_fails_as_empty_extraction() -> None:
    body = b"<html><head><title>App</title></head><body><div id='root'></div></body></html>"

    with pytest.raises(ExtractionError) as caught:
        extract_document(document(body), make_settings())

    assert caught.value.status is SourceStatus.FAILED
    assert caught.value.code == "empty_extraction"


def test_unsupported_content_type_returns_unsupported_status() -> None:
    with pytest.raises(ExtractionError) as caught:
        extract_document(
            document(b"\x89PNG\r\n", content_type="image/png", charset=None),
            make_settings(),
        )

    assert caught.value.status is SourceStatus.UNSUPPORTED
    assert caught.value.code == "unsupported_content_type"
    assert "image/png" in caught.value.message


def test_pdf_extraction_preserves_pages_metadata_and_chunk_references() -> None:
    first_page = (
        "The first page states that the dam holds 120 million litres of water. "
        "It also records the annual inspection date and the responsible agency. "
    ) * 3
    second_page = (
        "The second page confirms the annual inspection passed and lists the follow-up actions. "
        "It records that all safety valves were tested under full pressure. "
    ) * 3
    pdf = build_pdf(
        [first_page, second_page],
        title="Dam Inspection",
        author="Grace Hopper",
    )

    extracted = extract_document(
        document(pdf, content_type="application/pdf", charset=None),
        make_settings(source_chunk_size_chars=200, source_chunk_overlap_chars=20),
    )

    assert extracted.status is SourceStatus.EXTRACTED
    assert extracted.content_type == "application/pdf"
    assert extracted.title == "Dam Inspection"
    assert extracted.author == "Grace Hopper"
    assert extracted.page_count == 2
    assert "120 million litres" in extracted.text
    assert "annual inspection passed" in extracted.text
    assert extracted.chunks
    assert any(chunk.page_start == 1 for chunk in extracted.chunks)
    assert any(chunk.page_start == 2 for chunk in extracted.chunks)
    assert all(chunk.page_start in {1, 2} for chunk in extracted.chunks)
    assert all(chunk.page_end is not None for chunk in extracted.chunks)
    for chunk in extracted.chunks:
        assert extracted.text[chunk.char_start : chunk.char_end] == chunk.text


def test_pdf_detected_by_magic_bytes_when_content_type_is_octet_stream() -> None:
    pdf = build_pdf(["Readable PDF claim about solar output."])

    extracted = extract_document(
        document(pdf, content_type="application/octet-stream", charset=None),
        make_settings(),
    )

    assert extracted.status is SourceStatus.EXTRACTED
    assert extracted.content_type == "application/pdf"
    assert "solar output" in extracted.text


def test_pdf_with_blank_page_is_partially_extracted_with_truthful_page_refs() -> None:
    page_one = (
        "Page one states a detailed factual claim about the reservoir capacity. "
        "It gives the measured volume and the date of the survey. "
    ) * 3
    page_three = (
        "Page three provides supporting evidence from the independent review. "
        "It confirms the same figure and describes the verification method. "
    ) * 3
    pdf = build_pdf([page_one, None, page_three])

    extracted = extract_document(
        document(pdf, content_type="application/pdf", charset=None),
        make_settings(source_chunk_size_chars=200, source_chunk_overlap_chars=20),
    )

    assert extracted.status is SourceStatus.PARTIALLY_EXTRACTED
    assert extracted.page_count == 3
    assert extracted.error_code == "partial_extraction"
    assert extracted.error_message is not None and "no extractable text" in extracted.error_message
    pages = {chunk.page_start for chunk in extracted.chunks} | {
        chunk.page_end for chunk in extracted.chunks
    }
    assert pages == {1, 3}


def test_scanned_pdf_returns_ocr_not_supported_instead_of_fake_text() -> None:
    pdf = build_pdf([None, None])

    with pytest.raises(ExtractionError) as caught:
        extract_document(
            document(pdf, content_type="application/pdf", charset=None),
            make_settings(),
        )

    assert caught.value.status is SourceStatus.UNSUPPORTED
    assert caught.value.code == "ocr_not_supported"
    assert "OCR" in caught.value.message


def test_corrupted_pdf_reports_failure() -> None:
    with pytest.raises(ExtractionError) as caught:
        extract_document(
            document(
                b"%PDF-1.7 definitely not valid",
                content_type="application/pdf",
                charset=None,
            ),
            make_settings(),
        )

    assert caught.value.status is SourceStatus.FAILED
    assert caught.value.code == "pdf_corrupted"


def test_password_protected_pdf_returns_unsupported() -> None:
    pdf = build_pdf(["Secret claim text."], password="hidden-password")

    with pytest.raises(ExtractionError) as caught:
        extract_document(
            document(pdf, content_type="application/pdf", charset=None),
            make_settings(),
        )

    assert caught.value.status is SourceStatus.UNSUPPORTED
    assert caught.value.code == "pdf_password_protected"


def test_pdf_page_limit_marks_partial_extraction() -> None:
    pdf = build_pdf(["Page one text.", "Page two text.", "Page three text."])

    extracted = extract_document(
        document(pdf, content_type="application/pdf", charset=None),
        make_settings(source_max_pdf_pages=1),
    )

    assert extracted.status is SourceStatus.PARTIALLY_EXTRACTED
    assert extracted.page_count == 3
    assert extracted.error_code == "partial_extraction"
    assert extracted.error_message is not None and "first 1 of 3" in extracted.error_message
    assert "Page one text." in extracted.text
    assert "Page two text." not in extracted.text


def test_sample_pdf_fixture_is_valid_base64_document() -> None:
    # Guard the in-memory PDF factory used across extraction and integration tests.
    pdf = build_pdf(["Fixture text"])
    assert base64.b64encode(pdf).startswith(b"JVBERi0")


def test_extracts_markdown_with_text_markdown_content_type() -> None:
    body = b"# My Title\n\nThis is a readable Markdown paragraph with enough content."

    extracted = extract_document(
        document(
            body,
            content_type="text/markdown",
            charset="utf-8",
            final_url="https://example.com/docs/page",
        ),
        make_settings(),
    )

    assert extracted.status is SourceStatus.EXTRACTED
    assert extracted.content_type == "text/markdown"
    assert extracted.title == "My Title"
    assert "readable Markdown paragraph" in extracted.text
    assert (
        extracted.content_hash
        == __import__("hashlib").sha256(extracted.text.encode("utf-8")).hexdigest()
    )
    assert extracted.chunks
    for chunk in extracted.chunks:
        assert extracted.text[chunk.char_start : chunk.char_end] == chunk.text


def test_extracts_markdown_from_octet_stream_when_url_is_md() -> None:
    body = b"# Benchmark Doc\n\nThe inspector should read this Markdown body."

    extracted = extract_document(
        document(
            body,
            content_type="application/octet-stream",
            charset=None,
            final_url="https://example.com/repo/README.md",
        ),
        make_settings(),
    )

    assert extracted.status is SourceStatus.EXTRACTED
    assert extracted.content_type == "text/markdown"
    assert extracted.title == "Benchmark Doc"
    assert "read this Markdown body" in extracted.text
    assert extracted.chunks


def test_markdown_without_h1_has_no_title_but_extracts_text() -> None:
    body = b"## Not an H1\n\nThis Markdown has no top-level H1 heading but is readable."

    extracted = extract_document(
        document(
            body,
            content_type="text/markdown",
            charset="utf-8",
            final_url="https://example.com/notes.md",
        ),
        make_settings(),
    )

    assert extracted.status is SourceStatus.EXTRACTED
    assert extracted.title is None
    assert "no top-level H1 heading" in extracted.text


def test_rejects_arbitrary_binary_octet_stream_even_with_md_like_bytes() -> None:
    body = b"\x00\x01\x02\x03\xff\xfe\x00binary-not-markdown"

    with pytest.raises(ExtractionError) as caught:
        extract_document(
            document(
                body,
                content_type="application/octet-stream",
                charset=None,
                final_url="https://example.com/file.md",
            ),
            make_settings(),
        )

    assert caught.value.status is SourceStatus.UNSUPPORTED
    assert caught.value.code == "unsupported_content_type"


def test_rejects_non_utf8_octet_stream_md() -> None:
    body = b"# Caf\xe9\n\nNot utf8 bytes."

    with pytest.raises(ExtractionError) as caught:
        extract_document(
            document(
                body,
                content_type="application/octet-stream",
                charset=None,
                final_url="https://example.com/file.md",
            ),
            make_settings(),
        )

    assert caught.value.status is SourceStatus.UNSUPPORTED
    assert caught.value.code == "unsupported_content_type"


def test_html_table_extracts_headers_rows_and_caption() -> None:
    html = b"""
    <html><head><title>Report</title></head>
    <body>
      <h1>Prices</h1>
      <table>
        <caption>Fruit prices</caption>
        <thead><tr><th>Fruit</th><th>Price</th></tr></thead>
        <tbody>
          <tr><td>Apple</td><td>$1</td></tr>
          <tr><td>Banana</td><td>$2</td></tr>
        </tbody>
      </table>
    </body></html>
    """
    extracted = extract_document(
        document(html, content_type="text/html", charset="utf-8"), make_settings()
    )
    assert extracted.status is SourceStatus.EXTRACTED
    assert "Fruit prices" in extracted.text
    assert "| Fruit | Price |" in extracted.text
    assert "| Apple | $1 |" in extracted.text
    assert "| Banana | $2 |" in extracted.text


def test_html_table_without_thead_preserves_rows() -> None:
    html = b"""
    <html><body>
      <table>
        <tr><th>Name</th><th>Score</th></tr>
        <tr><td>Alice</td><td>10</td></tr>
        <tr><td>Bob</td><td></td></tr>
      </table>
    </body></html>
    """
    extracted = extract_document(
        document(html, content_type="text/html", charset="utf-8"), make_settings()
    )
    assert "| Name | Score |" in extracted.text
    assert "| Alice | 10 |" in extracted.text
    assert "| Bob |" in extracted.text


def test_html_layout_table_not_treated_as_structured_data() -> None:
    html = b"""
    <html><body>
      <table>
        <tr>
          <td><div>Navigation menu</div></td>
          <td><div>
            Long prose paragraph for layout table detection test case only.
          </div></td>
        </tr>
      </table>
      <p>Real content.</p>
    </body></html>
    """
    extracted = extract_document(
        document(html, content_type="text/html", charset="utf-8"), make_settings()
    )
    assert "Real content" in extracted.text
    assert "Structured table data:" not in extracted.text


def test_malformed_html_table_does_not_crash() -> None:
    html = (
        b"<html><body><table><tr><th>A<th>B<tr><td>1<td>2</table><p>After table</p></body></html>"
    )
    extracted = extract_document(
        document(html, content_type="text/html", charset="utf-8"), make_settings()
    )
    assert "After table" in extracted.text


def test_html_chart_textual_descriptions_extracted() -> None:
    html = b"""
    <html><body>
      <h2>Revenue chart</h2>
      <figure>
        <svg aria-label="Revenue by quarter">
          <title>Revenue by quarter</title>
          <desc>Q1 was 10, Q2 was 20.</desc>
          <text>Q1</text><text>Q2</text>
        </svg>
        <figcaption>Quarterly revenue.</figcaption>
      </figure>
      <p>Chart shows growth.</p>
    </body></html>
    """
    extracted = extract_document(
        document(html, content_type="text/html", charset="utf-8"), make_settings()
    )
    assert "Revenue by quarter" in extracted.text
    assert "Quarterly revenue" in extracted.text or "Chart descriptions:" in extracted.text
    assert "Chart shows growth" in extracted.text
