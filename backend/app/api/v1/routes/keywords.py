import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.exceptions import ForbiddenError, NotFoundError, UnprocessableError
from app.db.models.document import Document, DocumentStatus
from app.db.models.keyword import Keyword, KeywordSource
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.keyword import (
    KeywordDeleteResponse,
    KeywordExtractionRequest,
    KeywordExtractionResponse,
    KeywordResponse,
)
from app.services.keyword_extractor import KeywordExtractor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/keywords", tags=["Keywords"])


# ---------------------------------------------------------------------------
# POST /extract
# ---------------------------------------------------------------------------

@router.post(
    "/extract",
    response_model=KeywordExtractionResponse,
    status_code=201,
    summary="Extract keywords, entities and topics from a document",
)
def extract_keywords(
    payload: KeywordExtractionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KeywordExtractionResponse:
    # Ownership + readiness
    doc: Document | None = db.get(Document, payload.document_id)
    if doc is None:
        raise NotFoundError("Document", payload.document_id)
    if doc.user_id != current_user.id:
        raise ForbiddenError()
    if doc.status != DocumentStatus.DONE or not doc.original_text:
        raise UnprocessableError(
            "Document text unavailable. Re-upload or wait for processing."
        )

    # Run extraction
    try:
        result = KeywordExtractor.extract(doc.original_text, top_n=payload.top_n)
    except RuntimeError as exc:
        logger.error("Keyword extraction failed doc_id=%s: %s", payload.document_id, exc)
        raise UnprocessableError("Keyword extraction failed. Please try again.")

    # Wipe previous extraction for this document before inserting fresh results
    db.query(Keyword).filter(Keyword.document_id == payload.document_id).delete()

    rows: list[Keyword] = []
    for item in result.all_items:
        rows.append(
            Keyword(
                document_id=payload.document_id,
                keyword=item.text,
                score=item.score,
                source=KeywordSource(item.source),
                ner_label=item.ner_label,
            )
        )

    db.add_all(rows)
    db.commit()

    # Refresh to get IDs and timestamps
    for row in rows:
        db.refresh(row)

    # Partition for structured response
    keywords = [r for r in rows if r.source == KeywordSource.KEYWORD]
    entities = [r for r in rows if r.source == KeywordSource.ENTITY]
    topics = [r for r in rows if r.source == KeywordSource.TOPIC]

    logger.info(
        "Extracted doc_id=%s kw=%d ent=%d topics=%d",
        payload.document_id, len(keywords), len(entities), len(topics),
    )
    return KeywordExtractionResponse(
        document_id=payload.document_id,
        keywords=keywords,
        entities=entities,
        topics=topics,
        total=len(rows),
    )


# ---------------------------------------------------------------------------
# GET /document/{doc_id}
# ---------------------------------------------------------------------------

@router.get(
    "/document/{doc_id}",
    response_model=KeywordExtractionResponse,
    summary="Get all stored keywords for a document",
)
def get_keywords(
    doc_id: int,
    source: KeywordSource | None = Query(default=None, description="Filter by source type"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KeywordExtractionResponse:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise NotFoundError("Document", doc_id)
    if doc.user_id != current_user.id:
        raise ForbiddenError()

    query = db.query(Keyword).filter(Keyword.document_id == doc_id)
    if source:
        query = query.filter(Keyword.source == source)

    all_rows = query.order_by(Keyword.score.desc()).all()

    keywords = [r for r in all_rows if r.source == KeywordSource.KEYWORD]
    entities = [r for r in all_rows if r.source == KeywordSource.ENTITY]
    topics   = [r for r in all_rows if r.source == KeywordSource.TOPIC]

    return KeywordExtractionResponse(
        document_id=doc_id,
        keywords=keywords,
        entities=entities,
        topics=topics,
        total=len(all_rows),
    )


# ---------------------------------------------------------------------------
# DELETE /document/{doc_id}
# ---------------------------------------------------------------------------

@router.delete(
    "/document/{doc_id}",
    response_model=KeywordDeleteResponse,
    summary="Delete all keywords for a document",
)
def delete_keywords(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KeywordDeleteResponse:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise NotFoundError("Document", doc_id)
    if doc.user_id != current_user.id:
        raise ForbiddenError()

    deleted = (
        db.query(Keyword)
        .filter(Keyword.document_id == doc_id)
        .delete()
    )
    db.commit()
    logger.info("Deleted %d keywords for doc_id=%s", deleted, doc_id)
    return KeywordDeleteResponse(
        message="Keywords deleted",
        document_id=doc_id,
        deleted_count=deleted,
    )
