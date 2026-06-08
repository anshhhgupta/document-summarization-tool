# Import all models here so SQLAlchemy registers them with Base.metadata
# before create_all() is called.

from app.db.models.document import Document, DocumentStatus, FileType
from app.db.models.keyword import Keyword, KeywordSource
from app.db.models.summary import Summary, SummaryType
from app.db.models.user import User

__all__ = [
    "User",
    "Document",
    "DocumentStatus",
    "FileType",
    "Summary",
    "SummaryType",
    "Keyword",
    "KeywordSource",
]
