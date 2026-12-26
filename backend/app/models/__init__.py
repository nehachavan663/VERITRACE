"""SQLAlchemy ORM models.

Import model modules here so Alembic discovers every table through
``Base.metadata``. Later phases add verification-domain models alongside users.
"""

from app.models.answer import Answer, AnswerStatus
from app.models.claim import (
    CitationAssociationStatus,
    CitationStatus,
    Claim,
    ClaimCitation,
)
from app.models.source import Source
from app.models.source_chunk import SourceChunk
from app.models.user import User
from app.models.user_session import UserSession

__all__ = [
    "Answer",
    "AnswerStatus",
    "CitationAssociationStatus",
    "CitationStatus",
    "Claim",
    "ClaimCitation",
    "Source",
    "SourceChunk",
    "User",
    "UserSession",
]
