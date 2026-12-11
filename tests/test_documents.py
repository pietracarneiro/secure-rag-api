import io
import uuid

from pypdf import PdfWriter
from sqlalchemy.orm import Session

from app.core.database import engine
from app.modules.documents import processing
from app.modules.documents.models import Document


def upload(client, headers, filename, data, content_type):
    response = client.post(
        "/documents",
        headers=headers,
        files={"file": (filename, data, content_type)},
    )
    assert response.status_code == 201
    return response.json()


def load_document(document_id):
    """Le do banco o status, o erro e o conteudo dos chunks."""
    with Session(engine) as db:
        document = db.get(Document, uuid.UUID(document_id))
        contents = [chunk.content for chunk in document.chunks]
        return document.status, document.error_message, contents


def test_upload_responds_pending_and_ends_ready(client, auth_headers):
    body = upload(
        client, auth_headers, "doc.txt", "Ação e prazo.".encode(), "text/plain"
    )

    assert body["status"] == "pending"  # a resposta sai antes do processamento
    assert load_document(body["id"]) == ("ready", None, ["Ação e prazo."])


def test_pdf_without_text_ends_failed_with_message(client, auth_headers):
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)

    body = upload(
        client, auth_headers, "scan.pdf", buffer.getvalue(), "application/pdf"
    )

    status, error, contents = load_document(body["id"])
    assert (status, contents) == ("failed", [])
    assert "texto extraível" in error


def test_unexpected_error_ends_failed_without_leaking_details(
    client, auth_headers, monkeypatch
):
    def explode(pages):
        raise RuntimeError("detalhe interno")

    monkeypatch.setattr(processing, "chunk_pages", explode)

    body = upload(client, auth_headers, "doc.txt", b"texto", "text/plain")

    status, error, contents = load_document(body["id"])
    assert (status, contents) == ("failed", [])
    assert error == "Erro inesperado ao processar o documento."
