"""Configuracao compartilhada dos testes. O pytest carrega este arquivo sozinho."""

import os

import pytest
from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.engine import make_url

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL") or dotenv_values(".env").get(
    "TEST_DATABASE_URL"
)

# Trava de seguranca: os testes apagam tabelas, entao so rodam em um banco *_test.
if not TEST_DATABASE_URL:
    pytest.exit("Defina TEST_DATABASE_URL no .env (veja .env.example).", returncode=1)
if not (make_url(TEST_DATABASE_URL).database or "").endswith("_test"):
    pytest.exit("O banco de TEST_DATABASE_URL precisa terminar em _test.", returncode=1)

# Precisa vir ANTES de importar a aplicacao: o Settings e lido na importacao.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import Base, engine  # noqa: E402
from app.core.rate_limit import reset_all_limiters  # noqa: E402
from app.modules.documents import embeddings  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth.models import User  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Entrega um cliente HTTP com o banco vazio a cada teste."""
    # Os uploads dos testes vao para uma pasta temporaria, nao para a real.
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    # Nenhum teste fala com o Ollama de verdade: ele e lento e pode estar desligado.
    monkeypatch.setattr(
        embeddings,
        "embed_texts",
        lambda texts: [[0.1] * embeddings.EMBEDDING_DIMENSIONS for _ in texts],
    )
    reset_all_limiters()  # o limite de um teste nao pode afetar o proximo
    Base.metadata.drop_all(engine)
    # create_all nao usa as migrations, entao a extensao precisa existir antes.
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    with TestClient(app) as test_client:
        yield test_client  # o teste roda aqui
    Base.metadata.drop_all(engine)


@pytest.fixture
def user_credentials(client):
    """Registra um usuario e devolve as credenciais dele."""
    credentials = {"email": "ana@example.com", "password": "senha-segura-123"}
    response = client.post("/auth/register", json=credentials)
    assert response.status_code == 201
    return credentials


@pytest.fixture
def deactivate_user(user_credentials):
    """Devolve uma funcao que desativa o usuario direto no banco."""

    def _deactivate():
        with Session(engine) as db:
            user = db.query(User).filter(User.email == user_credentials["email"]).one()
            user.is_active = False
            db.commit()

    return _deactivate


@pytest.fixture
def auth_headers(client, user_credentials):
    """Faz login e devolve o cabecalho Authorization."""
    response = client.post(
        "/auth/login",
        data={
            "username": user_credentials["email"],
            "password": user_credentials["password"],
        },
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
