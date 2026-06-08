import logging
import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.exceptions import ForbiddenError, NotFoundError, UnprocessableError
from app.db.models.document import Document, DocumentStatus
from app.db.models.summary import Summary, SummaryType
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.summary import (
    BulkDeleteRequest,
    BulkDeleteResponse,
    GenerateSummaryRequest,
    SummaryDeleteResponse,
    SummaryHistoryResponse,
    SummaryListResponse,
    SummaryResponse,
    SummarySearchResponse,
    SummaryStatsResponse,
    SummaryWithDocumentResponse,
)
from app.services import summarizer

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/summaries", tags=["Summaries"])


# ---------------------------------------------------------------------------
# Shared query helper
# ---------------------------------------------------------------------------

def _user_summaries_query(db: Session, user: User):
    """Base query — joins Summary → Document, scoped to the current user."""
    return (
        db.query(Summary)
        .join(Document, Summary.document_id == Document.id)
        .filter(Document.user_id == user.id)
    )


def _enrich(summary: Summary) -> SummaryWithDocumentResponse:
    """Attach document metadata onto a SummaryResponse."""
    return SummaryWithDocumentResponse(
        id=summary.id,
        document_id=summary.document_id,
        summary_type=summary.summary_type,
        summary_text=summary.summary_text,
        model_used=summary.model_used,
        processing_time_ms=summary.processing_time_ms,
        created_at=summary.created_at,
        document_name=summary.document.original_name,
        document_file_type=summary.document.file_type.value,
    )


# ---------------------------------------------------------------------------
# POST /generate
# ---------------------------------------------------------------------------

@router.post(
    "/generate",
    response_model=SummaryResponse,
    status_code=201,
    summary="Generate an AI summary for a document",
)
def generate_summary(
    payload: GenerateSummaryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Summary:
    doc: Document | None = db.get(Document, payload.document_id)
    if doc is None:
        raise NotFoundError("Document", payload.document_id)
    if doc.user_id != current_user.id:
        raise ForbiddenError()
    if doc.status != DocumentStatus.DONE or not doc.original_text:
        raise UnprocessableError(
            "Document text is not available. "
            "Re-upload the file or wait for processing to complete."
        )

    try:
        result = summarizer.summarize(doc.original_text, payload.summary_type)
    except ValueError as exc:
        raise UnprocessableError(str(exc))
    except RuntimeError as exc:
        logger.error("Summarisation error doc_id=%s: %s", payload.document_id, exc)
        raise UnprocessableError("Summarisation failed. Please try again.")

    summary = Summary(
        document_id=doc.id,
        summary_type=payload.summary_type,
        summary_text=result.summary_text,
        model_used=result.model_used,
        processing_time_ms=result.processing_time_ms,
    )
    db.add(summary)
    db.commit()
    db.refresh(summary)
    logger.info(
        "Summary created id=%s doc_id=%s type=%s time=%dms",
        summary.id, doc.id, payload.summary_type, result.processing_time_ms,
    )
    return summary


# ---------------------------------------------------------------------------
# GET /history  — enriched paginated history with document context
# ---------------------------------------------------------------------------

@router.get(
    "/history",
    response_model=SummaryHistoryResponse,
    summary="Paginated summary history with document metadata",
)
def get_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    summary_type: SummaryType | None = Query(default=None, description="Filter by summary type"),
    file_type: str | None = Query(default=None, description="Filter by document file type (pdf/docx/txt)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryHistoryResponse:
    query = _user_summaries_query(db, current_user)

    if summary_type:
        query = query.filter(Summary.summary_type == summary_type)
    if file_type:
        query = query.filter(Document.file_type == file_type)

    total = query.count()
    rows = (
        query.order_by(Summary.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return SummaryHistoryResponse(
        items=[_enrich(s) for s in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


# ---------------------------------------------------------------------------
# GET /search  — full-text search over summary_text + document filename
# ---------------------------------------------------------------------------

@router.get(
    "/search",
    response_model=SummarySearchResponse,
    summary="Search summaries by text content or document name",
)
def search_summaries(
    q: str = Query(min_length=2, max_length=200, description="Search query"),
    summary_type: SummaryType | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummarySearchResponse:
    pattern = f"%{q}%"

    query = (
        _user_summaries_query(db, current_user)
        .filter(
            Summary.summary_text.ilike(pattern)
            | Document.original_name.ilike(pattern)
        )
    )

    if summary_type:
        query = query.filter(Summary.summary_type == summary_type)

    rows = query.order_by(Summary.created_at.desc()).limit(limit).all()

    return SummarySearchResponse(
        items=[_enrich(s) for s in rows],
        total=len(rows),
        query=q,
    )


# ---------------------------------------------------------------------------
# GET /stats  — aggregate stats for dashboard
# ---------------------------------------------------------------------------

@router.get(
    "/stats",
    response_model=SummaryStatsResponse,
    summary="Aggregate summary statistics for the current user",
)
def get_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryStatsResponse:
    base = _user_summaries_query(db, current_user)

    total = base.count()

    # Count per type
    type_counts: dict[str, int] = {t.value: 0 for t in SummaryType}
    rows = (
        base.with_entities(Summary.summary_type, func.count(Summary.id))
        .group_by(Summary.summary_type)
        .all()
    )
    for stype, count in rows:
        type_counts[stype] = count

    # Distinct documents that have at least one summary
    doc_count: int = (
        base.with_entities(func.count(func.distinct(Summary.document_id)))
        .scalar() or 0
    )

    # Average processing time (exclude nulls)
    avg_ms: float | None = (
        base.with_entities(func.avg(Summary.processing_time_ms))
        .filter(Summary.processing_time_ms.isnot(None))
        .scalar()
    )

    return SummaryStatsResponse(
        total_summaries=total,
        by_type=type_counts,
        total_documents_summarised=doc_count,
        avg_processing_time_ms=round(avg_ms, 1) if avg_ms is not None else None,
    )


# ---------------------------------------------------------------------------
# GET /  — simple paginated list (no doc enrichment, kept for backwards compat)
# ---------------------------------------------------------------------------

@router.get(
    "/",
    response_model=SummaryListResponse,
    summary="List all summaries for the current user",
)
def list_summaries(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    summary_type: SummaryType | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryListResponse:
    query = _user_summaries_query(db, current_user)

    if summary_type:
        query = query.filter(Summary.summary_type == summary_type)

    total = query.count()
    items = (
        query.order_by(Summary.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return SummaryListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


# ---------------------------------------------------------------------------
# GET /document/{doc_id}  — all summaries for a specific document
# ---------------------------------------------------------------------------

@router.get(
    "/document/{doc_id}",
    response_model=list[SummaryResponse],
    summary="Get all summaries for a specific document",
)
def get_summaries_for_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Summary]:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise NotFoundError("Document", doc_id)
    if doc.user_id != current_user.id:
        raise ForbiddenError()

    return (
        db.query(Summary)
        .filter(Summary.document_id == doc_id)
        .order_by(Summary.created_at.desc())
        .all()
    )


# ---------------------------------------------------------------------------
# GET /{summary_id}  — single summary detail
# ---------------------------------------------------------------------------

@router.get(
    "/{summary_id}",
    response_model=SummaryWithDocumentResponse,
    summary="Get a single summary with document context",
)
def get_summary(
    summary_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryWithDocumentResponse:
    summary = db.get(Summary, summary_id)
    if summary is None:
        raise NotFoundError("Summary", summary_id)
    if summary.document.user_id != current_user.id:
        raise ForbiddenError()
    return _enrich(summary)


# ---------------------------------------------------------------------------
# DELETE /{summary_id}  — delete single summary
# ---------------------------------------------------------------------------

@router.delete(
    "/{summary_id}",
    response_model=SummaryDeleteResponse,
    summary="Delete a summary",
)
def delete_summary(
    summary_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryDeleteResponse:
    summary = db.get(Summary, summary_id)
    if summary is None:
        raise NotFoundError("Summary", summary_id)
    if summary.document.user_id != current_user.id:
        raise ForbiddenError()

    db.delete(summary)
    db.commit()
    logger.info("Deleted summary id=%s", summary_id)
    return SummaryDeleteResponse(message="Summary deleted", id=summary_id)


# ---------------------------------------------------------------------------
# DELETE /bulk  — delete multiple summaries in one request
# ---------------------------------------------------------------------------

@router.delete(
    "/bulk",
    response_model=BulkDeleteResponse,
    summary="Delete multiple summaries by ID list",
)
def bulk_delete_summaries(
    payload: BulkDeleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BulkDeleteResponse:
    not_found: list[int] = []
    deleted = 0

    for sid in payload.summary_ids:
        summary = db.get(Summary, sid)
        if summary is None:
            not_found.append(sid)
            continue
        # Silently skip summaries that belong to another user
        if summary.document.user_id != current_user.id:
            not_found.append(sid)
            continue
        db.delete(summary)
        deleted += 1

    db.commit()
    logger.info("Bulk delete: removed=%d not_found=%d user_id=%s", deleted, len(not_found), current_user.id)
    return BulkDeleteResponse(
        message=f"Deleted {deleted} summary/summaries",
        deleted_count=deleted,
        not_found=not_found,
    )
