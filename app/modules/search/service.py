"""Busca por similaridade nos chunks de um usuario."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.documents.models import Document, DocumentChunk, DocumentStatus


def search_chunks(
    db: Session,
    user_id: uuid.UUID,
    query_vector: list[float],
    top_k: int,
    min_similarity: float,
):
    """Devolve os chunks do usuario mais parecidos com a pergunta, do mais perto ao mais longe.

    O filtro por usuario fica dentro da propria consulta SQL: chunks de outras
    pessoas nunca saem do banco. Cada linha tem document_id, original_filename,
    page_number, chunk_index, content e similarity (1 e igual, 0 e nada a ver).
    """
    distance = DocumentChunk.embedding.cosine_distance(query_vector)

    query = (
        select(
            DocumentChunk.document_id,
            Document.original_filename,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            (1 - distance).label("similarity"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            Document.user_id == user_id,
            Document.status == DocumentStatus.READY.value,
            DocumentChunk.embedding.is_not(None),
            distance <= 1 - min_similarity,
        )
        .order_by(distance)
        .limit(top_k)
    )
    return db.execute(query).all()
