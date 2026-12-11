"""Processa um documento enviado: extrai o texto, corta e salva os chunks."""

import logging
import uuid
from pathlib import Path

from app.core.config import settings
from app.core.database import SessionLocal
from app.modules.documents.chunking import chunk_pages
from app.modules.documents.embeddings import EmbeddingError, embed_pending_chunks
from app.modules.documents.extraction import ExtractionError, extract_pages
from app.modules.documents.models import Document, DocumentChunk, DocumentStatus

logger = logging.getLogger(__name__)


def process_document(document_id: uuid.UUID) -> None:
    """Roda em segundo plano, por isso abre a propria sessao do banco."""
    with SessionLocal() as db:
        document = db.get(Document, document_id)
        if document is None:
            return

        document.status = DocumentStatus.PROCESSING.value
        db.commit()

        try:
            path = Path(settings.storage_dir) / document.storage_key
            document.chunks = [
                DocumentChunk(
                    chunk_index=chunk.index,
                    page_number=chunk.page_number,
                    content=chunk.content,
                )
                for chunk in chunk_pages(extract_pages(path))
            ]
            document.status = DocumentStatus.READY.value
            db.commit()  # chunks e status "ready" sao salvos juntos, ou nada e salvo
        except ExtractionError as error:
            _mark_as_failed(db, document, str(error))
        except Exception:
            logger.exception("Failed to process document %s", document_id)
            _mark_as_failed(db, document, "Erro inesperado ao processar o documento.")
            return

        _embed_chunks(db, document_id)


def _embed_chunks(db, document_id: uuid.UUID) -> None:
    """Gera os embeddings sem derrubar o documento: se falhar, ele segue "ready".

    Os chunks sem vetor continuam com embedding nulo e podem ser refeitos depois.
    """
    try:
        embed_pending_chunks(db, document_id=document_id)
    except EmbeddingError as error:
        db.rollback()
        logger.warning("Embeddings pendentes para o documento %s: %s", document_id, error)
    except Exception:
        db.rollback()
        logger.exception("Falha inesperada ao gerar embeddings do documento %s", document_id)


def _mark_as_failed(db, document: Document, message: str) -> None:
    db.rollback()  # descarta o que ficou pela metade
    document.status = DocumentStatus.FAILED.value
    document.error_message = message
    db.commit()
