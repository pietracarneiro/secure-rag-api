"""Cliente do Ollama: transforma textos em embeddings (vetores)."""

import uuid

import httpx2
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.documents.models import DocumentChunk

EMBEDDING_DIMENSIONS = 1024  # precisa ser igual a Vector(1024) da coluna
REQUEST_TIMEOUT_SECONDS = 120  # em CPU, um lote de chunks leva alguns segundos
BATCH_SIZE = 8  # lotes pequenos para nao sobrecarregar a CPU


class EmbeddingError(Exception):
    """Falha ao gerar embeddings. A mensagem pode ser mostrada com seguranca."""


def _create_client() -> httpx2.Client:
    # Funcao separada para os testes poderem trocar por um cliente falso.
    return httpx2.Client(
        base_url=settings.ollama_base_url,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Gera um embedding para cada texto, na mesma ordem da lista recebida."""
    if not texts:
        return []

    try:
        with _create_client() as client:
            response = client.post(
                "/api/embed",
                json={"model": settings.embedding_model, "input": texts},
            )
            response.raise_for_status()
            embeddings = response.json()["embeddings"]
    except httpx2.HTTPStatusError as error:
        raise EmbeddingError(
            f"O Ollama respondeu com erro {error.response.status_code}."
        ) from error
    except httpx2.TransportError as error:  # sem conexao, timeout etc.
        raise EmbeddingError("Nao foi possivel conectar ao Ollama.") from error
    except (ValueError, KeyError) as error:  # JSON invalido ou sem "embeddings"
        raise EmbeddingError("Resposta inesperada do Ollama.") from error

    if len(embeddings) != len(texts):
        raise EmbeddingError("O Ollama devolveu uma quantidade diferente de vetores.")
    if any(len(vector) != EMBEDDING_DIMENSIONS for vector in embeddings):
        raise EmbeddingError(
            f"Os vetores precisam ter {EMBEDDING_DIMENSIONS} dimensoes."
        )

    return embeddings


def embed_pending_chunks(
    db: Session,
    batch_size: int = BATCH_SIZE,
    document_id: uuid.UUID | None = None,
) -> int:
    """Gera o embedding dos chunks que ainda nao tem e devolve quantos foram feitos.

    Com document_id, so olha os chunks desse documento; sem ele, olha todos.

    So pega chunks com embedding nulo, entao rodar de novo e seguro: o que ja
    esta pronto nao e refeito. Cada lote e salvo logo, e se o Ollama falhar no
    meio, o que ja foi salvo continua valendo.
    """
    query = (
        select(DocumentChunk)
        .where(DocumentChunk.embedding.is_(None))
        .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        .limit(batch_size)
    )
    if document_id is not None:
        query = query.where(DocumentChunk.document_id == document_id)

    done = 0
    while True:
        chunks = db.scalars(query).all()
        if not chunks:
            return done

        vectors = embed_texts([chunk.content for chunk in chunks])
        for chunk, vector in zip(chunks, vectors):
            chunk.embedding = vector
        db.commit()
        done += len(chunks)
