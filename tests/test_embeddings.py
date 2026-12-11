import json

import httpx2
import pytest

from app.core.config import settings
from app.modules.documents import embeddings
from app.modules.documents.embeddings import EMBEDDING_DIMENSIONS, EmbeddingError, embed_texts


def fake_ollama(monkeypatch, handler):
    """Troca o cliente real por um que responde com a funcao `handler`."""
    monkeypatch.setattr(
        embeddings,
        "_create_client",
        lambda: httpx2.Client(
            base_url="http://ollama.test",
            transport=httpx2.MockTransport(handler),
        ),
    )


def test_returns_one_vector_per_text_in_the_same_order(monkeypatch):
    received = {}

    def handler(request):
        received["path"] = request.url.path
        received["body"] = json.loads(request.content)
        # Cada vetor comeca com o tamanho do texto, para provar a ordem.
        vectors = [[float(len(t))] + [0.0] * (EMBEDDING_DIMENSIONS - 1) for t in received["body"]["input"]]
        return httpx2.Response(200, json={"embeddings": vectors})

    fake_ollama(monkeypatch, handler)

    result = embed_texts(["a", "abc"])

    assert received["path"] == "/api/embed"
    assert received["body"] == {"model": settings.embedding_model, "input": ["a", "abc"]}
    assert [vector[0] for vector in result] == [1.0, 3.0]


def test_empty_list_does_not_call_ollama(monkeypatch):
    def handler(request):
        raise AssertionError("nao deveria chamar o Ollama")

    fake_ollama(monkeypatch, handler)

    assert embed_texts([]) == []


def test_wrong_dimension_raises_clear_error(monkeypatch):
    fake_ollama(monkeypatch, lambda request: httpx2.Response(200, json={"embeddings": [[0.1, 0.2, 0.3]]}))

    with pytest.raises(EmbeddingError, match="1024"):
        embed_texts(["texto"])


def test_wrong_number_of_vectors_raises_clear_error(monkeypatch):
    vector = [0.0] * EMBEDDING_DIMENSIONS
    fake_ollama(monkeypatch, lambda request: httpx2.Response(200, json={"embeddings": [vector]}))

    with pytest.raises(EmbeddingError, match="quantidade"):
        embed_texts(["um", "dois"])


def test_http_error_raises_embedding_error_with_status(monkeypatch):
    fake_ollama(monkeypatch, lambda request: httpx2.Response(500, text="detalhe interno"))

    with pytest.raises(EmbeddingError, match="500") as info:
        embed_texts(["texto"])

    assert "detalhe interno" not in str(info.value)


def test_ollama_offline_raises_embedding_error(monkeypatch):
    def handler(request):
        raise httpx2.ConnectError("conexao recusada")

    fake_ollama(monkeypatch, handler)

    with pytest.raises(EmbeddingError, match="conectar"):
        embed_texts(["texto"])


def test_response_without_embeddings_field_raises_embedding_error(monkeypatch):
    fake_ollama(monkeypatch, lambda request: httpx2.Response(200, json={"outra": "coisa"}))

    with pytest.raises(EmbeddingError, match="inesperada"):
        embed_texts(["texto"])
