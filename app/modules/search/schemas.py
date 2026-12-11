from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SearchRequest(BaseModel):
    # Tira espacos das pontas: uma pergunta so com espacos vira "" e e recusada.
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=4, ge=1, le=10)


class SearchResultResponse(BaseModel):
    document_id: UUID
    original_filename: str
    page_number: int | None  # .txt nao tem paginas
    chunk_index: int
    content: str
    similarity: float

    model_config = ConfigDict(from_attributes=True)
