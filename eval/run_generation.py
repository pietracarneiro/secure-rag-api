"""Avalia a GERACAO (/ask) com o Ollama de verdade, numa amostra pequena de casos.

Uso (na raiz do projeto, com Docker e Ollama ligados; leva alguns minutos):
    .\\.venv\\Scripts\\python.exe eval/run_generation.py [corte]

O corte (padrao 0.50) vale so para esta execucao: nao altera a configuracao do projeto.
Checagens automaticas: citacoes validas, citacao do documento certo, palavra-chave
esperada e "nao encontrei" nas perguntas que o texto nao responde. A fidelidade da
resposta ao texto continua exigindo leitura humana: por isso as respostas sao impressas.
"""

import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "eval"
SAMPLE = ["c2", "c3", "k3", "i2", "b3", "b1", "b6", "b5", "u2"]  # ver cases.json

test_url = os.getenv("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env").get("TEST_DATABASE_URL")
if not test_url or not test_url.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
    sys.exit("Defina TEST_DATABASE_URL (banco terminado em _test) no .env.")
os.environ["DATABASE_URL"] = test_url
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import Base, engine  # noqa: E402
from app.core.rate_limit import reset_all_limiters  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.ask.router import NOT_FOUND_ANSWER  # noqa: E402


def main() -> None:
    cutoff = float(sys.argv[1]) if len(sys.argv) > 1 else 0.50
    settings.search_min_similarity = cutoff
    settings.storage_dir = tempfile.mkdtemp()
    all_cases = {c["id"]: c for c in json.loads((EVAL_DIR / "cases.json").read_text(encoding="utf-8"))["cases"]}
    cases = [all_cases[i] for i in SAMPLE]

    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)

    rows = []
    try:
        with TestClient(app) as client:
            credentials = {"email": "avaliacao@example.com", "password": "senha-segura-123"}
            client.post("/auth/register", json=credentials)
            login = client.post(
                "/auth/login",
                data={"username": credentials["email"], "password": credentials["password"]},
            )
            headers = {"Authorization": "Bearer " + login.json()["access_token"]}
            for path in sorted((EVAL_DIR / "docs").glob("*.txt")):
                response = client.post(
                    "/documents",
                    headers=headers,
                    files={"file": (path.name, path.read_bytes(), "text/plain")},
                )
                assert response.status_code == 201, path.name

            for case in cases:
                reset_all_limiters()  # a avaliacao nao deve esbarrar no limite do /ask
                started = time.time()
                response = client.post("/ask", headers=headers, json={"question": case["question"]})
                seconds = time.time() - started
                assert response.status_code == 200, (case["id"], response.status_code)
                data = response.json()
                answer, sources = data["answer"], data["sources"]
                refused = answer.startswith("Nao encontrei")
                cited = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
                source_numbers = {s["number"] for s in sources}
                cited_docs = {s["original_filename"] for s in sources if s["number"] in cited}

                if case["type"] == "answerable":
                    checks = {
                        "respondeu (nao recusou)": not refused,
                        "citacoes validas": bool(cited) and cited <= source_numbers,
                        "cita o documento certo": case["expected_document"] in cited_docs,
                        "palavra-chave": any(k.lower() in answer.lower() for k in case["expected_keywords"]),
                    }
                else:
                    checks = {"recusou (nao encontrei)": refused}

                rows.append(
                    {
                        "id": case["id"], "type": case["type"], "question": case["question"],
                        "answer": answer, "sources": [s["original_filename"] for s in sources],
                        "seconds": round(seconds, 1), "checks": checks,
                    }
                )
                print(f"[{case['id']}] ({case['type']}, {seconds:.0f}s) {case['question']}")
                print(f"    resposta: {answer}")
                print(f"    fontes: {[s['original_filename'] for s in sources]}")
                print(f"    checagens: {checks}", flush=True)
    finally:
        Base.metadata.drop_all(engine)

    passed = sum(all(r["checks"].values()) for r in rows)
    print(f"\ncorte {cutoff}: {passed} de {len(rows)} casos passaram em todas as checagens automaticas")
    (EVAL_DIR / "results").mkdir(exist_ok=True)
    (EVAL_DIR / "results" / "generation.json").write_text(
        json.dumps({"cutoff": cutoff, "model": settings.generation_model, "cases": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


main()
