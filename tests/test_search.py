import math

import pytest
from sqlalchemy.orm import Session

from app.core.database import engine
from app.modules.auth.models import User
from app.modules.documents import embeddings
from app.modules.documents.embeddings import EMBEDDING_DIMENSIONS, EmbeddingError
from app.modules.documents.models import Document, DocumentChunk, DocumentStatus

QUERY = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)


def vec(similarity: float) -> list[float]:
    """Vetor cuja similaridade com QUERY e exatamente `similarity`."""
    return [similarity, math.sqrt(1 - similarity**2)] + [0.0] * (EMBEDDING_DIMENSIONS - 2)


@pytest.fixture(autouse=True)
def question_vector(client, monkeypatch):
    """Toda pergunta vira QUERY. Guarda os textos recebidos para os testes conferirem.

    Depende de `client` para rodar depois dele: o `client` instala um Ollama falso
    padrao, e este precisa vir por cima.
    """
    received = []

    def _embed(texts):
        received.extend(texts)
        return [QUERY for _ in texts]

    monkeypatch.setattr(embeddings, "embed_texts", _embed)
    return received


def register_and_login(client, email):
    """Cadastra um usuario e devolve (id, cabecalho Authorization)."""
    credentials = {"email": email, "password": "senha-segura-123"}
    assert client.post("/auth/register", json=credentials).status_code == 201
    login = client.post("/auth/login", data={"username": email, "password": credentials["password"]})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    with Session(engine) as db:
        return db.query(User).filter(User.email == email).one().id, headers


def add_document(user_id, chunks):
    """Cria um documento pronto. `chunks` e uma lista de (texto, similaridade)."""
    with Session(engine) as db:
        db.add(
            Document(
                user_id=user_id,
                original_filename="cartilha.pdf",
                storage_key=f"documents/teste/{user_id}.pdf",
                content_type="application/pdf",
                file_size_bytes=10,
                status=DocumentStatus.READY.value,
                chunks=[
                    DocumentChunk(chunk_index=i, page_number=i + 1, content=text, embedding=vec(sim))
                    for i, (text, sim) in enumerate(chunks)
                ],
            )
        )
        db.commit()


def ask(client, headers, **body):
    return client.post("/search", headers=headers, json={"question": "pergunta", **body})


def test_requires_login(client):
    assert client.post("/search", json={"question": "pergunta"}).status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"question": ""},
        {"question": "   "},
        {"question": "x" * 501},
        {"question": "ok", "top_k": 0},
        {"question": "ok", "top_k": 11},
    ],
)
def test_invalid_input_returns_422(client, auth_headers, body):
    assert client.post("/search", headers=auth_headers, json=body).status_code == 422


def test_user_only_finds_their_own_chunks(client):
    ana_id, ana = register_and_login(client, "ana@example.com")
    bruno_id, bruno = register_and_login(client, "bruno@example.com")
    add_document(ana_id, [("da ana", 0.7)])
    add_document(bruno_id, [("do bruno", 0.99)])  # o mais parecido de todos

    assert [r["content"] for r in ask(client, ana).json()] == ["da ana"]
    assert [r["content"] for r in ask(client, bruno).json()] == ["do bruno"]


def test_user_id_sent_in_the_body_is_ignored(client):
    ana_id, ana = register_and_login(client, "ana@example.com")
    bruno_id, _ = register_and_login(client, "bruno@example.com")
    add_document(ana_id, [("da ana", 0.7)])
    add_document(bruno_id, [("do bruno", 0.99)])

    response = ask(client, ana, user_id=str(bruno_id))

    assert response.status_code == 200
    assert [r["content"] for r in response.json()] == ["da ana"]


def test_response_has_the_expected_fields_and_no_vector(client, question_vector):
    ana_id, ana = register_and_login(client, "ana@example.com")
    add_document(ana_id, [("mais perto", 0.9), ("medio", 0.8), ("longe", 0.7)])

    response = client.post("/search", headers=ana, json={"question": "  Como me proteger?  ", "top_k": 2})

    assert response.status_code == 200
    assert question_vector == ["Como me proteger?"]  # sem os espacos das pontas
    results = response.json()
    assert [r["content"] for r in results] == ["mais perto", "medio"]
    assert set(results[0]) == {
        "document_id", "original_filename", "page_number", "chunk_index", "content", "similarity",
    }
    assert results[0]["original_filename"] == "cartilha.pdf"
    assert results[0]["page_number"] == 1
    assert results[0]["similarity"] == pytest.approx(0.9)


def test_question_unrelated_to_documents_returns_empty_list(client):
    ana_id, ana = register_and_login(client, "ana@example.com")
    add_document(ana_id, [("assunto diferente", 0.3)])  # abaixo do corte de 0.55

    response = ask(client, ana)

    assert response.status_code == 200
    assert response.json() == []


def test_ollama_down_returns_503_without_details(client, auth_headers, monkeypatch):
    def ollama_down(texts):
        raise EmbeddingError("Nao foi possivel conectar ao Ollama em localhost:11434.")

    monkeypatch.setattr(embeddings, "embed_texts", ollama_down)

    response = ask(client, auth_headers)

    assert response.status_code == 503
    assert "Ollama" not in response.text
    assert "11434" not in response.text
