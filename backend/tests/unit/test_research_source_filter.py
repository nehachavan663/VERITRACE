from app.services.research_engine import (
    _is_obvious_irrelevant_url,
    _is_obvious_test_fixture_url,
    _is_source_relevant_to_question,
)


def test_rejects_github_smoke_fixture_url() -> None:
    url = (
        "https://connollydavid.github.io/agentic-host/plan/0113-host-deep-research-ab/"
        "harness/smoke/draws/samber/attempts/house-capital-smoke-1/native/report.html"
    )
    assert _is_obvious_test_fixture_url(url) is True


def test_rejects_harness_and_fixture_paths() -> None:
    assert _is_obvious_test_fixture_url("https://example.com/harness/report.html") is True
    assert _is_obvious_test_fixture_url("https://example.com/fixture/data/page") is True
    assert _is_obvious_test_fixture_url("https://example.com/fixtures/data/page") is True


def test_keeps_normal_github_docs_url() -> None:
    assert (
        _is_obvious_test_fixture_url("https://github.com/org/repo/blob/main/docs/guide.md") is False
    )


def test_keeps_normal_news_and_reference_urls() -> None:
    assert _is_obvious_test_fixture_url("https://www.britannica.com/place/Paris") is False
    assert _is_obvious_test_fixture_url("https://en.wikipedia.org/wiki/Paris") is False
    assert (
        _is_obvious_test_fixture_url("https://irelandvoice.com/blog/what-is-the-capital-of-france/")
        is False
    )


def test_rejects_huggingface_dataset_viewer_url() -> None:
    url = "https://huggingface.co/datasets/Lelonthecodeur/source-check-dataset/viewer"
    assert _is_obvious_irrelevant_url(url) is True


def test_keeps_normal_huggingface_repo_page() -> None:
    assert _is_obvious_irrelevant_url("https://huggingface.co/google/gemma-2-2b") is False


def test_relevance_accepts_relevant_reference_content() -> None:
    assert (
        _is_source_relevant_to_question(
            "What is the capital of France?",
            title="Paris - Wikipedia",
            snippet="Paris is the capital and largest city of France.",
            extracted_text="Paris is the capital and most populous city of France.",
        )
        is True
    )


def test_relevance_accepts_relevant_news_article() -> None:
    assert (
        _is_source_relevant_to_question(
            "What is the capital of France?",
            title="France profile",
            snippet="A guide to France.",
            extracted_text="Paris is the capital city of France and its political center.",
        )
        is True
    )


def test_relevance_accepts_relevant_documentation_page() -> None:
    assert (
        _is_source_relevant_to_question(
            "How to configure FastAPI CORS?",
            title="CORS (Cross-Origin Resource Sharing) - FastAPI",
            snippet="Configure CORS in FastAPI.",
            extracted_text=(
                "You can configure CORS in your FastAPI application using CORSMiddleware."
            ),
        )
        is True
    )


def test_relevance_does_not_reject_incomplete_metadata_when_content_relevant() -> None:
    assert (
        _is_source_relevant_to_question(
            "What is the capital of France?",
            title="",
            snippet="",
            extracted_text="Paris is the capital of France, known for the Eiffel Tower.",
        )
        is True
    )


def test_relevance_rejects_irrelevant_content_even_with_misleading_title() -> None:
    assert (
        _is_source_relevant_to_question(
            "What is the capital of France?",
            title="Capital of France",
            snippet="Capital of France facts",
            extracted_text="This dataset contains benchmark rows and labels for model evaluation.",
        )
        is False
    )


def test_relevance_returns_true_when_question_has_too_little_signal() -> None:
    assert (
        _is_source_relevant_to_question(
            "What is it?",
            title="Anything",
            snippet="",
            extracted_text="Unrelated text.",
        )
        is True
    )
