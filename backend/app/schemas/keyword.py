from datetime import datetime

from pydantic import BaseModel, Field

from app.db.models.keyword import KeywordSource


class KeywordResponse(BaseModel):
    id: int
    document_id: int
    keyword: str
    score: float | None
    source: KeywordSource
    ner_label: str | None
    extracted_at: datetime

    model_config = {"from_attributes": True}


class KeywordExtractionRequest(BaseModel):
    document_id: int
    top_n: int = Field(default=15, ge=1, le=50)


class KeywordExtractionResponse(BaseModel):
    document_id: int
    keywords: list[KeywordResponse]
    entities: list[KeywordResponse]
    topics: list[KeywordResponse]
    total: int


class KeywordDeleteResponse(BaseModel):
    message: str
    document_id: int
    deleted_count: int
