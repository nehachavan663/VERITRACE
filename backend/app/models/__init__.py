"""SQLAlchemy ORM models.

Import model modules here so Alembic discovers every table through
``Base.metadata``. Later phases add verification-domain models alongside users.
"""

from app.models.user import User
from app.models.user_session import UserSession

__all__ = ["User", "UserSession"]
