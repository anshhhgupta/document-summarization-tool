import logging
import math

from fastapi import APIRouter, Depends, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.models.document import Document, DocumentStatus, FileType
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.document import (
    DocumentDeleteResponse,
    DocumentDetail,
    DocumentListResponse,
    DocumentUploadResponse,
)
from app.services import file_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["Documents"])


# ---------------------------------------------------------------------------
# POST /upload
# ---------------------------------------------------------------------------

@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=201,
    summary="Upload a PDF, DOCX, or TXT file",
)
def upload_document(
    file: UploadFile,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    # 1. Validate type + size, read bytes
    ext, raw = file_service.validate_and_read(file)

    # 2. Persist to disk with a secure, uuid-prefixed filename
    stored_name, full_path = file_service.save_file(raw, file.filename or "upload", ext)

    # 3. Extract text — returns structured ExtractionResult
    try:
        result = file_service.extract_text(raw, ext)
        text = result.text
        wc = result.word_count
        status = DocumentStatus.DONE
        if result.warnings:
            logger.warning("Extraction warnings for %s: %s", stored_name, result.warnings)
    except Exception as exc:
        logger.warning("Text extraction failed for %s: %s", stored_name, exc)
        text = None
        wc = None
        status = DocumentStatus.FAILED

    # 4. Persist metadata
    doc = Document(
        user_id=current_user.id,
        file_name=stored_name,
        original_name=file.filename or stored_name,
        file_type=FileType(ext),
        file_path=full_path,
        file_size_bytes=len(raw),
        original_text=text,
        word_count=wc,
        status=status,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    logger.info(
        "Upload complete — doc_id=%s user_id=%s file=%s status=%s",
        doc.id, current_user.id, stored_name, status,
    )
    return doc


# ---------------------------------------------------------------------------
# GET /  (paginated list)
# ---------------------------------------------------------------------------

@router.get(
    "/",
    response_model=DocumentListResponse,
    summary="List all documents for the current user",
)
def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    file_type: FileType | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    query = db.query(Document).filter(Document.user_id == current_user.id)

    if file_type:
        query = query.filter(Document.file_type == file_type)

    total = query.count()
    items = (
        query.order_by(Document.upload_date.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return DocumentListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


# ---------------------------------------------------------------------------
# GET /{doc_id}
# ---------------------------------------------------------------------------

@router.get(
    "/{doc_id}",
    response_model=DocumentDetail,
    summary="Get a single document with extracted text",
)
def get_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise NotFoundError("Document", doc_id)
    if doc.user_id != current_user.id:
        raise ForbiddenError()
    return doc


# ---------------------------------------------------------------------------
# DELETE /{doc_id}
# ---------------------------------------------------------------------------

@router.delete(
    "/{doc_id}",
    response_model=DocumentDeleteResponse,
    summary="Delete a document and its file from disk",
)
def delete_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDeleteResponse:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise NotFoundError("Document", doc_id)
    if doc.user_id != current_user.id:
        raise ForbiddenError()

    file_service.delete_file(doc.file_path)
    db.delete(doc)
    db.commit()

    logger.info("Deleted doc_id=%s user_id=%s", doc_id, current_user.id)
    return DocumentDeleteResponse(message="Document deleted", id=doc_id)
