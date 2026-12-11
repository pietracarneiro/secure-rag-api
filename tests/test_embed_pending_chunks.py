import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.modules.auth.models import User
from app.modules.documents import embeddings
from app.modules.documents.embeddings import EMBEDDING_DIMENSIONS, EmbeddingError, embed_pending_chunks
from app.modules.documents.models import Document, DocumentChunk


def make_vector(first_value: float) -> list[float]:
    return [first_value] + [0.0] * (EMBEDDING_DIMENSIONS - 1)


@pytest.fixture
def make_chunks(user_credentials):
    """Devolve uma funcao que cria um documento com chunks 'c0', 'c1'... sem embedding."""

    def _make(amount: int) -> None:
        with Session(engine) as db:
            user = db.query(User).filter(User.email == user_credentials["email"]).one()
            db.add(
                Document(
                    user_id=user.id,
                    original_filename="manual.pdf",
                    storage_key="documents/teste/manual.pdf",
                    content_type="application/pdf",
                    file_size_bytes=10,
                    chunks=[DocumentChunk(chunk_index=i, content=f"c{i}") for i in range(amount)],
                )
            )
            db.commit()

    return _make


@pytest.fixture
def fake_embed(monkeypatch):
    """Troca o Ollama por uma funcao que anota cada lote recebido."""
    batches = []

    def _embed(texts):
        batches.append(list(texts))
        # O primeiro numero do vetor e o indice do chunk ("c3" -> 3.0).
        return [make_vector(float(text[1:])) for text in texts]

    monkeypatch.setattr(embeddings, "embed_texts", _embed)
    return batches


def count_without_embedding() -> int:
    with Session(engine) as db:
        return db.scalar(
            select(func.count()).select_from(DocumentChunk).where(DocumentChunk.embedding.is_(None))
        )


def test_fills_every_pending_chunk_in_batches(make_chunks, fake_embed):
    make_chunks(5)

    with Session(engine) as db:
        done = embed_pending_chunks(db, batch_size=2)

    assert done == 5
    assert fake_embed == [["c0", "c1"], ["c2", "c3"], ["c4"]]
    assert count_without_embedding() == 0
    with Session(engine) as db:
        chunks = db.scalars(select(DocumentChunk).order_by(DocumentChunk.chunk_index)).all()
    assert [chunk.embedding[0] for chunk in chunks] == [0.0, 1.0, 2.0, 3.0, 4.0]


def test_running_twice_does_nothing_the_second_time(make_chunks, fake_embed):
    make_chunks(3)
    with Session(engine) as db:
        embed_pending_chunks(db)
    calls_after_first_run = len(fake_embed)

    with Session(engine) as db:
        done = embed_pending_chunks(db)

    assert done == 0
    assert len(fake_embed) == calls_after_first_run


def test_does_not_overwrite_an_existing_embedding(make_chunks, fake_embed):
    make_chunks(2)
    with Session(engine) as db:
        db.scalars(select(DocumentChunk).where(DocumentChunk.chunk_index == 0)).one().embedding = make_vector(99.0)
        db.commit()

    with Session(engine) as db:
        done = embed_pending_chunks(db)

    assert done == 1
    assert fake_embed == [["c1"]]
    with Session(engine) as db:
        first = db.scalars(select(DocumentChunk).where(DocumentChunk.chunk_index == 0)).one()
    assert first.embedding[0] == pytest.approx(99.0)


def test_failure_keeps_the_batches_already_saved(make_chunks, monkeypatch):
    make_chunks(4)
    calls = []

    def flaky_embed(texts):
        calls.append(texts)
        if len(calls) == 2:
            raise EmbeddingError("Ollama caiu")
        return [make_vector(1.0) for _ in texts]

    monkeypatch.setattr(embeddings, "embed_texts", flaky_embed)

    with Session(engine) as db:
        with pytest.raises(EmbeddingError):
            embed_pending_chunks(db, batch_size=2)

    assert count_without_embedding() == 2  # o primeiro lote ficou salvo


def test_document_id_limits_the_work_to_that_document(make_chunks, fake_embed):
    make_chunks(2)
    with Session(engine) as db:
        other = db.scalars(select(Document)).one()
        user_id = other.user_id
        second = Document(
            user_id=user_id,
            original_filename="outro.pdf",
            storage_key="documents/teste/outro.pdf",
            content_type="application/pdf",
            file_size_bytes=10,
            chunks=[DocumentChunk(chunk_index=0, content="c7")],
        )
        db.add(second)
        db.commit()
        second_id = second.id

    with Session(engine) as db:
        done = embed_pending_chunks(db, document_id=second_id)

    assert done == 1
    assert fake_embed == [["c7"]]
    assert count_without_embedding() == 2  # os chunks do outro documento seguem pendentes
