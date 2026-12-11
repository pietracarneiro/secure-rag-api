import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import engine
from app.modules.auth.models import User
from app.modules.documents.models import Document, DocumentChunk


@pytest.fixture
def document_id(user_credentials):
    """Cria um documento com dois chunks e devolve o id dele."""
    with Session(engine) as db:
        user = db.query(User).filter(User.email == user_credentials["email"]).one()
        document = Document(
            user_id=user.id,
            original_filename="manual.pdf",
            storage_key="documents/teste/manual.pdf",
            content_type="application/pdf",
            file_size_bytes=10,
            chunks=[
                DocumentChunk(chunk_index=0, page_number=1, content="primeiro"),
                DocumentChunk(chunk_index=1, page_number=2, content="segundo"),
            ],
        )
        db.add(document)
        db.commit()
        return document.id


def count_chunks() -> int:
    with Session(engine) as db:
        return db.scalar(select(func.count()).select_from(DocumentChunk))


def test_deleting_a_document_deletes_its_chunks(document_id):
    assert count_chunks() == 2

    # delete() vai direto ao banco: quem apaga os chunks e o ON DELETE CASCADE.
    with Session(engine) as db:
        db.execute(delete(Document).where(Document.id == document_id))
        db.commit()

    assert count_chunks() == 0


def test_chunk_position_cannot_repeat_in_a_document(document_id):
    with Session(engine) as db:
        db.add(DocumentChunk(document_id=document_id, chunk_index=0, content="outro"))

        with pytest.raises(IntegrityError):
            db.commit()
