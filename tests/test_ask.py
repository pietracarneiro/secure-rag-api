import pytest

from app.modules.ask import generation
from app.modules.ask.generation import GenerationError
from app.modules.ask.router import NOT_FOUND_ANSWER
from app.modules.documents import embeddings
from app.modules.documents.embeddings import EmbeddingError

from tests.test_search import QUERY, add_document, register_and_login


@pytest.fixture(autouse=True)
def question_vector(client, monkeypatch):
    # Depende de `client` para rodar depois do Ollama falso padrao dele.
    monkeypatch.setattr(embeddings, "embed_texts", lambda texts: [QUERY for _ in texts])


@pytest.fixture
def model(client, monkeypatch):
    """Modelo falso. `calls` guarda os prompts recebidos; `reply` e a resposta."""
    state = {"calls": [], "reply": "Resposta [1]."}

    def _generate(system, user):
        state["calls"].append((system, user))
        return state["reply"]

    monkeypatch.setattr(generation, "generate_answer", _generate)
    return state


def ask(client, headers, question="pergunta"):
    return client.post("/ask", headers=headers, json={"question": question})


def test_requires_login(client):
    assert client.post("/ask", json={"question": "oi"}).status_code == 401


@pytest.mark.parametrize("body", [{"question": ""}, {"question": "   "}, {"question": "x" * 501}, {}])
def test_invalid_input_returns_422(client, auth_headers, body):
    assert client.post("/ask", headers=auth_headers, json=body).status_code == 422


def test_empty_search_does_not_call_the_model(client, monkeypatch):
    def boom(system, user):
        raise AssertionError("o modelo nao deveria ser chamado")

    monkeypatch.setattr(generation, "generate_answer", boom)
    _, headers = register_and_login(client, "ana@example.com")  # sem documentos

    response = ask(client, headers)

    assert response.status_code == 200
    assert response.json() == {"answer": NOT_FOUND_ANSWER, "sources": []}


def test_answers_with_sources_and_no_vector(client, model):
    user_id, headers = register_and_login(client, "ana@example.com")
    add_document(user_id, [("texto sobre senhas", 0.9), ("texto sobre backup", 0.8)])

    response = ask(client, headers)

    assert response.status_code == 200
    data = response.json()
    assert data["answer"] == "Resposta [1]."
    assert [s["number"] for s in data["sources"]] == [1, 2]
    assert data["sources"][0]["original_filename"] == "cartilha.pdf"
    assert data["sources"][0]["page_number"] == 1
    assert set(data["sources"][0]) == {"number", "document_id", "original_filename", "page_number"}
    assert "embedding" not in response.text
    system, user = model["calls"][0]
    assert "[1] texto sobre senhas" in user and "Pergunta: pergunta" in user


def test_prompt_only_contains_chunks_of_the_logged_user(client, model):
    ana_id, ana = register_and_login(client, "ana@example.com")
    bruno_id, bruno = register_and_login(client, "bruno@example.com")
    add_document(ana_id, [("SEGREDO-DA-ANA", 0.95)])
    add_document(bruno_id, [("conteudo do bruno", 0.9)])

    response = ask(client, bruno)

    assert response.status_code == 200
    prompt = model["calls"][0][1]
    assert "conteudo do bruno" in prompt
    assert "SEGREDO-DA-ANA" not in prompt
    assert len(response.json()["sources"]) == 1


def test_invalid_markers_are_removed(client, model):
    user_id, headers = register_and_login(client, "ana@example.com")
    add_document(user_id, [("texto", 0.9)])
    model["reply"] = "Troque a senha [1] e use 2FA [7]."

    answer = ask(client, headers).json()["answer"]

    assert answer == "Troque a senha [1] e use 2FA."


def test_answer_with_only_invalid_markers_becomes_not_found(client, model):
    user_id, headers = register_and_login(client, "ana@example.com")
    add_document(user_id, [("texto", 0.9)])
    model["reply"] = "[3]"

    assert ask(client, headers).json()["answer"] == NOT_FOUND_ANSWER


def test_context_budget_limits_sources(client, model, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "generation_context_chars", 50)
    user_id, headers = register_and_login(client, "ana@example.com")
    add_document(user_id, [("a" * 40, 0.9), ("b" * 40, 0.8)])

    sources = ask(client, headers).json()["sources"]

    assert [s["number"] for s in sources] == [1]
    assert "b" * 40 not in model["calls"][0][1]


def test_search_failure_returns_generic_503(client, monkeypatch):
    def fail(texts):
        raise EmbeddingError("detalhe interno do ollama")

    monkeypatch.setattr(embeddings, "embed_texts", fail)
    _, headers = register_and_login(client, "ana@example.com")

    response = ask(client, headers)

    assert response.status_code == 503
    assert "interno" not in response.text


def test_generation_failure_returns_generic_503(client, monkeypatch):
    def fail(system, user):
        raise GenerationError("detalhe interno do modelo")

    monkeypatch.setattr(generation, "generate_answer", fail)
    user_id, headers = register_and_login(client, "ana@example.com")
    add_document(user_id, [("texto", 0.9)])

    response = ask(client, headers)

    assert response.status_code == 503
    assert "interno" not in response.text
