from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.security import ALGORITHM, create_access_token


def test_register_does_not_expose_password(client):
    response = client.post(
        "/auth/register",
        json={"email": "bia@example.com", "password": "senha-segura-123"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "bia@example.com"
    assert "password" not in body
    assert "hashed_password" not in body


def test_register_duplicate_email_is_rejected(client, user_credentials):
    response = client.post("/auth/register", json=user_credentials)

    assert response.status_code == 400


def test_login_with_wrong_password_returns_401(client, user_credentials):
    response = client.post(
        "/auth/login",
        data={"username": user_credentials["email"], "password": "senha-errada"},
    )

    assert response.status_code == 401


def test_me_returns_logged_user(client, user_credentials, auth_headers):
    response = client.get("/auth/me", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["email"] == user_credentials["email"]


def test_me_without_token_returns_401(client):
    response = client.get("/auth/me")

    assert response.status_code == 401


@pytest.mark.parametrize(
    "password",
    [
        "1234567",  # 7 caracteres: abaixo do minimo de 8
        "á" * 37,  # 37 caracteres, mas 74 bytes: acima do maximo de 72
    ],
    ids=["curta", "acima-de-72-bytes"],
)
def test_register_with_invalid_password_returns_422(client, password):
    response = client.post(
        "/auth/register",
        json={"email": "bia@example.com", "password": password},
    )

    assert response.status_code == 422


def test_login_with_too_long_password_returns_401(client, user_credentials):
    response = client.post(
        "/auth/login",
        data={"username": user_credentials["email"], "password": "a" * 200},
    )

    assert response.status_code == 401


def test_login_with_inactive_account_returns_401(
    client, user_credentials, deactivate_user
):
    deactivate_user()

    response = client.post(
        "/auth/login",
        data={
            "username": user_credentials["email"],
            "password": user_credentials["password"],
        },
    )

    assert response.status_code == 401


def test_token_stops_working_after_account_is_deactivated(
    client, auth_headers, deactivate_user
):
    deactivate_user()  # o token ja foi emitido pela fixture auth_headers

    response = client.get("/auth/me", headers=auth_headers)

    assert response.status_code == 401


def test_token_signed_with_another_secret_returns_401(client, auth_headers):
    # Usa o id de um usuario real: a unica coisa errada no token e a assinatura.
    user_id = client.get("/auth/me", headers=auth_headers).json()["id"]
    forged_token = jwt.encode(
        {"sub": user_id, "exp": datetime.now(UTC) + timedelta(minutes=5)},
        "outro-segredo-qualquer-com-mais-de-32-caracteres",
        algorithm=ALGORITHM,
    )

    response = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {forged_token}"}
    )

    assert response.status_code == 401


def test_token_with_non_uuid_sub_returns_401(client):
    # Assinatura valida, conteudo invalido.
    token = create_access_token(data={"sub": "isto-nao-e-um-uuid"})

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
