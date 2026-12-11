import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.database import engine
from app.modules.auth.models import User
from app.modules.documents.models import Document, DocumentChunk


@pytest.fixture
def chunk_id(user_credentials):
    """Cria um documento com um chunk sem embedding e devolve o id do chunk."""
    with Session(engine) as db:
        user = db.query(User).filter(User.email == user_credentials["email"]).one()
        document = Document(
            user_id=user.id,
            original_filename="manual.pdf",
            storage_key="documents/teste/manual.pdf",
            content_type="application/pdf",
            file_size_bytes=10,
            chunks=[DocumentChunk(chunk_index=0, page_number=1, content="texto")],
        )
        db.add(document)
        db.commit()
        return document.chunks[0].id


def test_vector_extension_is_installed(client):
    with Session(engine) as db:
        name = db.scalar(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))

    assert name == "vector"


def test_chunk_stores_and_returns_a_1024_dimension_vector(chunk_id):
    vector = [0.5] * 1024

    with Session(engine) as db:
        db.get(DocumentChunk, chunk_id).embedding = vector
        db.commit()

    with Session(engine) as db:
        saved = db.scalar(select(DocumentChunk.embedding).where(DocumentChunk.id == chunk_id))

    assert len(saved) == 1024
    assert saved[0] == pytest.approx(0.5)


def test_chunk_rejects_a_vector_with_another_dimension(chunk_id):
    with Session(engine) as db:
        db.get(DocumentChunk, chunk_id).embedding = [0.1, 0.2, 0.3]
        with pytest.raises(DBAPIError):
            db.commit()
