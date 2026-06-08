from datetime import datetime

from pydantic import BaseModel, Field

from app.db.models.document import DocumentStatus, FileType


class DocumentUploadResponse(BaseModel):
    id: int
    file_name: str
    original_name: str
    file_type: FileType
    file_size_bytes: int | None
    word_count: int | None
    status: DocumentStatus
    upload_date: datetime

    model_config = {"from_attributes": True}


class DocumentListItem(BaseModel):
    id: int
    file_name: str
    original_name: str
    file_type: FileType
    file_size_bytes: int | None
    word_count: int | None
    status: DocumentStatus
    upload_date: datetime

    model_config = {"from_attributes": True}


class DocumentDetail(DocumentListItem):
    """Includes extracted text — only returned on single-document fetch."""
    original_text: str | None


class DocumentListResponse(BaseModel):
    items: list[DocumentListItem]
    total: int
    page: int
    page_size: int
    pages: int


class DocumentDeleteResponse(BaseModel):
    message: str
    id: int
