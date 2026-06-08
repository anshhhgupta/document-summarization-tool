from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class SummaryType(str, Enum):
    SHORT = "short"
    MEDIUM = "medium"
    DETAILED = "detailed"


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    summary_type: Mapped[SummaryType] = mapped_column(
        SAEnum(SummaryType, values_callable=lambda e: [i.value for i in e]),
        nullable=False,
    )
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    model_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # relationships
    document: Mapped["Document"] = relationship("Document", back_populates="summaries")  # noqa: F821

    __table_args__ = (
        Index("ix_summaries_document_id", "document_id"),
        Index("ix_summaries_type", "summary_type"),
        Index("ix_summaries_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Summary id={self.id} type={self.summary_type} doc_id={self.document_id}>"
