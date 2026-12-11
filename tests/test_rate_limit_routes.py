import pytest

from app.core.config import settings
from app.modules.ask import generation
from tests.test_ask import model, question_vector  # noqa: F401  (fixtures)
from tests.test_search import add_document, register_and_login


def post(client, path, headers):
    return client.post(path, headers=headers, json={"question": "pergunta"})


def test_search_is_blocked_after_the_limit(client, auth_headers):
    for _ in range(settings.search_rate_limit_per_minute):
        assert post(client, "/search", auth_headers).status_code == 200

    response = post(client, "/search", auth_headers)

    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 60


def test_ask_is_blocked_after_the_limit(client, auth_headers, model):
    for _ in range(settings.ask_rate_limit_per_minute):
        assert post(client, "/ask", auth_headers).status_code == 200

    response = post(client, "/ask", auth_headers)

    assert response.status_code == 429
    assert "Retry-After" in response.headers


def test_blocked_ask_does_not_call_the_model(client, monkeypatch):
    user_id, headers = register_and_login(client, "ana@example.com")
    add_document(user_id, [("texto", 0.9)])
    calls = []
    monkeypatch.setattr(generation, "generate_answer", lambda s, u: calls.append(1) or "ok [1]")

    for _ in range(settings.ask_rate_limit_per_minute + 3):
        post(client, "/ask", headers)

    assert len(calls) == settings.ask_rate_limit_per_minute


def test_limit_is_per_user_not_shared(client, model):
    _, ana = register_and_login(client, "ana@example.com")
    _, bruno = register_and_login(client, "bruno@example.com")
    for _ in range(settings.ask_rate_limit_per_minute + 1):
        post(client, "/ask", ana)

    assert post(client, "/ask", ana).status_code == 429
    assert post(client, "/ask", bruno).status_code == 200


def test_search_and_ask_have_separate_counters(client, auth_headers, model):
    for _ in range(settings.ask_rate_limit_per_minute + 1):
        post(client, "/ask", auth_headers)

    assert post(client, "/ask", auth_headers).status_code == 429
    assert post(client, "/search", auth_headers).status_code == 200


@pytest.mark.parametrize("path", ["/search", "/ask"])
def test_requests_without_token_get_401_and_spend_no_quota(client, auth_headers, model, path):
    for _ in range(50):
        assert client.post(path, json={"question": "oi"}).status_code == 401

    assert post(client, path, auth_headers).status_code == 200
