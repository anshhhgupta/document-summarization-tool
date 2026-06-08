
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class FileType(str, Enum):
    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"


class DocumentStatus(str, Enum):
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)       # uuid-prefixed stored name
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)   # original upload filename
    file_type: Mapped[FileType] = mapped_column(
        SAEnum(FileType, values_callable=lambda e: [i.value for i in e]),
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)       # absolute path on disk
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    original_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[DocumentStatus] = mapped_column(
        SAEnum(DocumentStatus, values_callable=lambda e: [i.value for i in e]),
        default=DocumentStatus.PENDING,
        nullable=False,
    )
    upload_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # relationships
    user: Mapped["User"] = relationship("User", back_populates="documents")  # noqa: F821
    summaries: Mapped[list["Summary"]] = relationship(  # noqa: F821
        "Summary",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    keywords: Mapped[list["Keyword"]] = relationship(  # noqa: F821
        "Keyword",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("ix_documents_user_id", "user_id"),
        Index("ix_documents_upload_date", "upload_date"),
        Index("ix_documents_file_type", "file_type"),
    )

    def __repr__(self) -> str:
        return f"<Document id={self.id} file_name={self.file_name!r} type={self.file_type}>"
