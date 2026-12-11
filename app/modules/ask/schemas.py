from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    # O numero de trechos nao vem do cliente: o servidor decide, pelo orcamento.
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=500)


class SourceResponse(BaseModel):
    number: int  # o mesmo [n] que aparece no texto da resposta
    document_id: UUID
    original_filename: str
    page_number: int | None  # .txt nao tem paginas


class AskResponse(BaseModel):
    answer: str
    sources: list[SourceResponse]
