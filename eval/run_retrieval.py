"""Avalia a BUSCA com o Ollama de verdade e grava as similaridades de cada caso.

Uso (na raiz do projeto, com Docker e Ollama ligados):
    .\\.venv\\Scripts\\python.exe eval/run_retrieval.py

Usa o banco *_test (as tabelas sao apagadas no fim). Os cortes sao calculados
depois, por eval/report.py, so com as similaridades gravadas aqui.
"""

import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "eval"
TOP_K = 10  # olhamos fundo; o corte e aplicado depois, nas contas

test_url = os.getenv("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env").get("TEST_DATABASE_URL")
if not test_url or not test_url.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
    sys.exit("Defina TEST_DATABASE_URL (banco terminado em _test) no .env.")
os.environ["DATABASE_URL"] = test_url  # antes de importar a aplicacao
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth.models import User  # noqa: E402
from app.modules.documents import embeddings  # noqa: E402
from app.modules.documents.chunking import CHUNK_OVERLAP, CHUNK_SIZE  # noqa: E402
from app.modules.documents.models import DocumentChunk  # noqa: E402
from app.modules.search.service import search_chunks  # noqa: E402


def main() -> None:
    cases = json.loads((EVAL_DIR / "cases.json").read_text(encoding="utf-8"))["cases"]
    settings.storage_dir = tempfile.mkdtemp()

    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)

    try:
        with TestClient(app) as client:
            credentials = {"email": "avaliacao@example.com", "password": "senha-segura-123"}
            client.post("/auth/register", json=credentials)
            login = client.post(
                "/auth/login",
                data={"username": credentials["email"], "password": credentials["password"]},
            )
            headers = {"Authorization": "Bearer " + login.json()["access_token"]}

            started = time.time()
            for path in sorted((EVAL_DIR / "docs").glob("*.txt")):
                response = client.post(
                    "/documents",
                    headers=headers,
                    files={"file": (path.name, path.read_bytes(), "text/plain")},
                )
                assert response.status_code == 201, (path.name, response.text)
            print(f"documentos enviados e processados em {time.time() - started:.0f}s")

        with Session(engine) as db:
            user_id = db.query(User).one().id
            total = db.scalar(select(func.count()).select_from(DocumentChunk))
            with_vector = db.scalar(
                select(func.count()).select_from(DocumentChunk).where(DocumentChunk.embedding.is_not(None))
            )
            print(f"chunks: {total} | com embedding: {with_vector}")
            assert total == with_vector, "algum chunk ficou sem embedding"

            results = []
            for case in cases:
                [vector] = embeddings.embed_texts([case["question"]])
                rows = search_chunks(db, user_id, vector, TOP_K, 0.0)
                ranked = [
                    {
                        "rank": rank,
                        "document": row.original_filename,
                        "similarity": round(float(row.similarity), 4),
                        "is_expected": bool(
                            case["expected_snippet"]
                            and row.original_filename == case["expected_document"]
                            and case["expected_snippet"] in row.content
                        ),
                    }
                    for rank, row in enumerate(rows, start=1)
                ]
                results.append({**case, "results": ranked})
    finally:
        Base.metadata.drop_all(engine)

    out = {
        "meta": {
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "embedding_model": settings.embedding_model,
            "chunk_size": CHUNK_SIZE,
            "chunk_overlap": CHUNK_OVERLAP,
            "chunks": total,
            "top_k": TOP_K,
        },
        "cases": results,
    }
    (EVAL_DIR / "results").mkdir(exist_ok=True)
    (EVAL_DIR / "results" / "retrieval.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"\n{'id':4} {'tipo':12} {'split':12} {'1o resultado':>12} {'certo (rank/sim)':>18}")
    for case in results:
        top = case["results"][0]["similarity"] if case["results"] else 0
        hit = next((r for r in case["results"] if r["is_expected"]), None)
        found = f"{hit['rank']} / {hit['similarity']:.3f}" if hit else "-"
        print(f"{case['id']:4} {case['type']:12} {case['split']:12} {top:12.3f} {found:>18}")


main()
