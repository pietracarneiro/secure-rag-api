import math

import pytest
from sqlalchemy.orm import Session

from app.core.database import engine
from app.modules.auth.models import User
from app.modules.documents.embeddings import EMBEDDING_DIMENSIONS
from app.modules.documents.models import Document, DocumentChunk, DocumentStatus
from app.modules.search.service import search_chunks

# A pergunta aponta para um lado; um chunk com vetor vec(c) tem similaridade c com ela.
QUERY = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)


def vec(similarity: float) -> list[float]:
    return [similarity, math.sqrt(1 - similarity**2)] + [0.0] * (EMBEDDING_DIMENSIONS - 2)


@pytest.fixture
def make_user(client):
    """Devolve uma funcao que cadastra um usuario e devolve o id dele."""

    def _make(email: str):
        response = client.post("/auth/register", json={"email": email, "password": "senha-segura-123"})
        assert response.status_code == 201
        with Session(engine) as db:
            return db.query(User).filter(User.email == email).one().id

    return _make


def add_document(user_id, chunks, status=DocumentStatus.READY.value):
    """Cria um documento. `chunks` e uma lista de (texto, vetor ou None)."""
    with Session(engine) as db:
        db.add(
            Document(
                user_id=user_id,
                original_filename="manual.pdf",
                storage_key=f"documents/teste/{user_id}-{status}-{len(chunks)}.pdf",
                content_type="application/pdf",
                file_size_bytes=10,
                status=status,
                chunks=[
                    DocumentChunk(chunk_index=i, page_number=1, content=text, embedding=vector)
                    for i, (text, vector) in enumerate(chunks)
                ],
            )
        )
        db.commit()


def search(user_id, top_k=10, min_similarity=0.0):
    with Session(engine) as db:
        return search_chunks(db, user_id, QUERY, top_k, min_similarity)


def test_returns_most_similar_first_and_respects_top_k(make_user):
    ana = make_user("ana@example.com")
    add_document(ana, [("medio", vec(0.8)), ("perto", vec(0.9)), ("longe", vec(0.7))])

    results = search(ana, top_k=2)

    assert [r.content for r in results] == ["perto", "medio"]
    assert results[0].similarity == pytest.approx(0.9)
    assert results[0].original_filename == "manual.pdf"


def test_never_returns_chunks_from_another_user(make_user):
    ana = make_user("ana@example.com")
    bruno = make_user("bruno@example.com")
    add_document(ana, [("da ana", vec(0.7))])
    # O chunk do Bruno e o MAIS parecido com a pergunta de todos.
    add_document(bruno, [("do bruno", vec(0.99))])

    assert [r.content for r in search(ana)] == ["da ana"]
    assert [r.content for r in search(bruno)] == ["do bruno"]


def test_ignores_chunks_without_embedding(make_user):
    ana = make_user("ana@example.com")
    add_document(ana, [("sem vetor", None), ("com vetor", vec(0.8))])

    assert [r.content for r in search(ana)] == ["com vetor"]


@pytest.mark.parametrize("status", ["pending", "processing", "failed"])
def test_ignores_documents_that_are_not_ready(make_user, status):
    ana = make_user("ana@example.com")
    add_document(ana, [("nao pronto", vec(0.9))], status=status)

    assert search(ana) == []


def test_min_similarity_removes_weak_matches(make_user):
    ana = make_user("ana@example.com")
    add_document(ana, [("forte", vec(0.9)), ("fraco", vec(0.4))])

    assert [r.content for r in search(ana, min_similarity=0.55)] == ["forte"]
