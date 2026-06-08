from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import DateTime, Enum as SAEnum, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class KeywordSource(str, Enum):
    KEYWORD = "keyword"   # TF-IDF / noun-chunk statistical keyword
    ENTITY = "entity"     # spaCy named entity (NER)
    TOPIC = "topic"       # noun-chunk topic term


class Keyword(Base):
    __tablename__ = "keywords"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    keyword: Mapped[str] = mapped_column(String(200), nullable=False)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Source of this entry: keyword | entity | topic
    source: Mapped[KeywordSource] = mapped_column(
        SAEnum(KeywordSource, values_callable=lambda e: [i.value for i in e]),
        nullable=False,
        default=KeywordSource.KEYWORD,
    )
    # spaCy NER label (PERSON, ORG, GPE, …) — only set when source=entity
    ner_label: Mapped[str | None] = mapped_column(String(50), nullable=True)
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # relationships
    document: Mapped["Document"] = relationship("Document", back_populates="keywords")  # noqa: F821

    __table_args__ = (
        Index("ix_keywords_document_id", "document_id"),
        Index("ix_keywords_keyword", "keyword"),
    )

    def __repr__(self) -> str:
        return f"<Keyword id={self.id} keyword={self.keyword!r} doc_id={self.document_id}>"
