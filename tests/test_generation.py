import json

import httpx2
import pytest

from app.core.config import settings
from app.modules.ask import generation
from app.modules.ask.generation import GenerationError, generate_answer


def fake_ollama(monkeypatch, handler):
    monkeypatch.setattr(
        generation,
        "_create_client",
        lambda: httpx2.Client(
            base_url="http://ollama.test",
            transport=httpx2.MockTransport(handler),
        ),
    )


def test_sends_expected_request_and_returns_stripped_answer(monkeypatch):
    received = {}

    def handler(request):
        received["path"] = request.url.path
        received["body"] = json.loads(request.content)
        return httpx2.Response(200, json={"message": {"role": "assistant", "content": "  Oi [1]  \n"}})

    fake_ollama(monkeypatch, handler)

    assert generate_answer("regras", "pergunta") == "Oi [1]"

    body = received["body"]
    assert received["path"] == "/api/chat"
    assert body["model"] == settings.generation_model
    assert body["stream"] is False
    assert body["think"] is False
    assert body["messages"] == [
        {"role": "system", "content": "regras"},
        {"role": "user", "content": "pergunta"},
    ]
    assert body["options"] == {
        "temperature": 0,
        "num_ctx": settings.generation_num_ctx,
        "num_predict": settings.generation_max_tokens,
    }


def test_http_error_becomes_generation_error_without_leaking_body(monkeypatch):
    fake_ollama(monkeypatch, lambda request: httpx2.Response(500, text="segredo interno"))

    with pytest.raises(GenerationError, match="500") as info:
        generate_answer("s", "u")

    assert "segredo interno" not in str(info.value)


def test_offline_becomes_generation_error(monkeypatch):
    def handler(request):
        raise httpx2.ConnectError("recusou", request=request)

    fake_ollama(monkeypatch, handler)

    with pytest.raises(GenerationError, match="conectar"):
        generate_answer("s", "u")


def test_timeout_becomes_generation_error(monkeypatch):
    def handler(request):
        raise httpx2.ReadTimeout("demorou", request=request)

    fake_ollama(monkeypatch, handler)

    with pytest.raises(GenerationError, match="conectar"):
        generate_answer("s", "u")


@pytest.mark.parametrize(
    "payload",
    [{"message": {"content": ""}}, {"message": {"content": "   "}}, {"message": {"content": None}}],
)
def test_empty_answer_raises(monkeypatch, payload):
    fake_ollama(monkeypatch, lambda request: httpx2.Response(200, json=payload))

    with pytest.raises(GenerationError, match="vazia"):
        generate_answer("s", "u")


@pytest.mark.parametrize("response", [
    httpx2.Response(200, json={"outra": "coisa"}),
    httpx2.Response(200, text="nao e json"),
    httpx2.Response(200, json=["lista"]),
])
def test_unexpected_response_raises(monkeypatch, response):
    fake_ollama(monkeypatch, lambda request: response)

    with pytest.raises(GenerationError, match="inesperada"):
        generate_answer("s", "u")
