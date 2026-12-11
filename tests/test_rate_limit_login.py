from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.rate_limit import login_limiter
from app.main import app


def login(client, password="senha-errada-123"):
    return client.post("/auth/login", data={"username": "ana@example.com", "password": password})


def test_login_is_blocked_after_the_limit_with_retry_after(client, user_credentials):
    for _ in range(settings.login_rate_limit_per_minute):
        assert login(client).status_code == 401

    response = login(client)

    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert "Muitas requisicoes" in response.json()["detail"]


def test_correct_password_is_also_blocked_once_over_the_limit(client, user_credentials):
    for _ in range(settings.login_rate_limit_per_minute):
        login(client)

    assert login(client, user_credentials["password"]).status_code == 429


def test_other_ip_is_not_affected(client, user_credentials):
    for _ in range(settings.login_rate_limit_per_minute + 1):
        login(client)

    with TestClient(app, client=("10.0.0.2", 5000)) as other:
        assert login(other, user_credentials["password"]).status_code == 200


def test_counters_are_reset_between_tests(client, user_credentials):
    # Se o conftest nao zerasse os contadores, o teste anterior deixaria o IP bloqueado.
    assert login(client, user_credentials["password"]).status_code == 200
    assert login_limiter.max_requests == settings.login_rate_limit_per_minute
