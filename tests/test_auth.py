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
