from datetime import datetime

from pydantic import BaseModel, Field

from app.db.models.summary import SummaryType


class GenerateSummaryRequest(BaseModel):
    document_id: int
    summary_type: SummaryType = SummaryType.MEDIUM


class SummaryResponse(BaseModel):
    id: int
    document_id: int
    summary_type: SummaryType
    summary_text: str
    model_used: str | None
    processing_time_ms: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class SummaryWithDocumentResponse(SummaryResponse):
    """Summary enriched with parent document metadata — used in history views."""
    document_name: str
    document_file_type: str


class SummaryListResponse(BaseModel):
    items: list[SummaryResponse]
    total: int
    page: int
    page_size: int
    pages: int


class SummaryHistoryResponse(BaseModel):
    """Paginated history list with document context included on each item."""
    items: list[SummaryWithDocumentResponse]
    total: int
    page: int
    page_size: int
    pages: int


class SummarySearchResponse(BaseModel):
    items: list[SummaryWithDocumentResponse]
    total: int
    query: str


class SummaryStatsResponse(BaseModel):
    total_summaries: int
    by_type: dict[str, int]
    total_documents_summarised: int
    avg_processing_time_ms: float | None


class SummaryDeleteResponse(BaseModel):
    message: str
    id: int


class BulkDeleteRequest(BaseModel):
    summary_ids: list[int] = Field(min_length=1, max_length=100)


class BulkDeleteResponse(BaseModel):
    message: str
    deleted_count: int
    not_found: list[int]
