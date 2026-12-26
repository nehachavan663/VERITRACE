"""Conservative provenance hints derived from stored evidence text only.

This module never guesses publisher identity from domains and never treats
source reputation as factual support. It only surfaces explicit attribution
phrases present in extracted passage/quote text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_ATTRIBUTION_PATTERNS = [
    # "According to Britannica" (unambiguous attribution preposition)
    re.compile(
        r"\b[Aa]ccording to\s+(?P<name>[A-Z][A-Za-z0-9&.\-]*(?:\s+[A-Z][A-Za-z0-9&.\-]*){0,5})"
    ),
    # "as reported by Reuters" / "as stated by ..." (unambiguous passive attribution)
    re.compile(
        r"\b[Aa]s\s+(?:reported|stated|described|noted|explained)\s+by\s+"
        r"(?P<name>[A-Z][A-Za-z0-9&.\-]*(?:\s+[A-Z][A-Za-z0-9&.\-]*){0,5})"
    ),
]

# Common false-positive leading words in capitalized spans.
_BAD_NAME_TOKENS = {
    "The",
    "This",
    "That",
    "These",
    "Those",
    "It",
    "Its",
    "In",
    "On",
    "At",
    "For",
    "And",
    "But",
    "A",
    "An",
    "As",
    "By",
    "He",
    "She",
    "They",
    "We",
    "I",
    "However",
    "According",
}


@dataclass(frozen=True, slots=True)
class EvidenceProvenance:
    type: str  # "page_evidence" | "quoted_source_mentioned"
    mentioned_source_name: str | None = None
    note: str | None = None


def _clean_name(raw: str) -> str | None:
    name = " ".join(raw.strip(" \t\n\r\"'()[]{}.,;:").split())
    if not name:
        return None
    parts = name.split()
    # Drop trailing generic words accidentally captured.
    while parts and parts[-1].lower() in {"the", "a", "an", "that", "this"}:
        parts.pop()
    if not parts:
        return None
    if parts[0] in _BAD_NAME_TOKENS and len(parts) == 1:
        return None
    # Avoid absurdly long captures.
    if len(parts) > 6:
        parts = parts[:6]
    cleaned = " ".join(parts).strip(".,;:")
    if len(cleaned) < 2:
        return None
    # Require at least one capitalized token.
    if not any(p[:1].isupper() for p in parts):
        return None
    return cleaned


def detect_evidence_provenance(
    *, passage_text: str | None, quote_text: str | None
) -> EvidenceProvenance:
    """Return a conservative provenance hint based only on explicit text signals."""
    text = "\n".join(part for part in (quote_text, passage_text) if part)
    if not text.strip():
        return EvidenceProvenance(type="page_evidence")

    for pattern in _ATTRIBUTION_PATTERNS:
        for match in pattern.finditer(text):
            name = _clean_name(match.group("name"))
            if not name:
                continue
            # Avoid labeling when the "name" is just the start of a normal sentence word.
            if name in _BAD_NAME_TOKENS:
                continue
            return EvidenceProvenance(
                type="quoted_source_mentioned",
                mentioned_source_name=name,
                note="Page text attributes this statement to the named source.",
            )

    return EvidenceProvenance(type="page_evidence")
