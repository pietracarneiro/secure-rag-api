"""Calcula as metricas da busca para varios cortes, so com contas (sem Ollama).

Uso: .\\.venv\\Scripts\\python.exe eval/report.py
Le eval/results/retrieval.json (gerado por run_retrieval.py).

- hit@4:  das perguntas COM resposta, quantas tem o trecho certo entre os 4
          primeiros resultados que passam do corte.
- MRR:    media de 1/posicao do trecho certo (0 se ele nao passa do corte).
- FP sem resposta / FP fronteira: das perguntas que o texto NAO responde, em
          quantas a busca ainda devolveu algo (falso positivo).
"""

import json
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
CUTOFFS = [0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70]
TOP_K = 4


def metrics(cases, cutoff):
    answerable = [c for c in cases if c["type"] == "answerable"]
    unanswerable = [c for c in cases if c["type"] == "unanswerable"]
    boundary = [c for c in cases if c["type"] == "boundary"]

    def above(case):
        return [r for r in case["results"] if r["similarity"] >= cutoff]

    def rank_of_expected(case):
        for position, result in enumerate(above(case)[:TOP_K], start=1):
            if result["is_expected"]:
                return position
        return None

    ranks = [rank_of_expected(c) for c in answerable]
    return {
        "hit": sum(r is not None for r in ranks) / len(answerable) if answerable else None,
        "mrr": sum(1 / r for r in ranks if r) / len(answerable) if answerable else None,
        "fp_unanswerable": sum(bool(above(c)) for c in unanswerable) / len(unanswerable) if unanswerable else None,
        "fp_boundary": sum(bool(above(c)) for c in boundary) / len(boundary) if boundary else None,
        "n": (len(answerable), len(unanswerable), len(boundary)),
    }


def pct(value):
    return "-" if value is None else f"{value * 100:.0f}%"


def table(title, cases):
    n = metrics(cases, 0.0)["n"]
    lines = [
        f"### {title} ({n[0]} com resposta, {n[1]} sem resposta, {n[2]} de fronteira)",
        "",
        "| Corte | hit@4 | MRR | FP sem resposta | FP fronteira |",
        "|---|---|---|---|---|",
    ]
    for cutoff in CUTOFFS:
        m = metrics(cases, cutoff)
        mrr = "-" if m["mrr"] is None else f"{m['mrr']:.2f}"
        lines.append(
            f"| {cutoff:.2f} | {pct(m['hit'])} | {mrr} | {pct(m['fp_unanswerable'])} | {pct(m['fp_boundary'])} |"
        )
    return "\n".join(lines)


def gap(cases):
    """Folga entre o maior resultado de uma pergunta sem resposta e o menor trecho certo.

    Qualquer corte dentro dessa folga separa os dois grupos. Perguntas de fronteira
    ficam de fora: elas se misturam com as respostas certas e nenhum corte as separa.
    """
    top_unanswerable = max(
        (c["results"][0]["similarity"] for c in cases if c["type"] == "unanswerable" and c["results"]),
        default=None,
    )
    lowest_expected = min(
        (r["similarity"] for c in cases if c["type"] == "answerable" for r in c["results"] if r["is_expected"]),
        default=None,
    )
    return top_unanswerable, lowest_expected


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads((EVAL_DIR / "results" / "retrieval.json").read_text(encoding="utf-8"))
    cases = data["cases"]
    calibration = [c for c in cases if c["split"] == "calibracao"]
    check = [c for c in cases if c["split"] == "conferencia"]

    meta = data["meta"]
    parts = [
        f"Modelo de embedding: {meta['embedding_model']} | chunks: {meta['chunks']} "
        f"(tamanho {meta['chunk_size']}, overlap {meta['chunk_overlap']}) | data: {meta['date']}",
        "",
        table("Calibracao (serve para escolher o corte)", calibration),
        "",
        table("Conferencia (so para checar, nao foi usada na escolha)", check),
        "",
        table("Todos os casos", cases),
    ]

    parts += ["", "Folga entre grupos (qualquer corte dentro dela separa 'sem resposta' de 'resposta certa'):"]
    for name, subset in (("calibracao", calibration), ("conferencia", check), ("todos", cases)):
        low, high = gap(subset)
        parts.append(f"- {name}: maior 'sem resposta' = {low:.3f} | menor trecho certo = {high:.3f} | folga = {high - low:.3f}")

    misses = [
        (c["id"], c["question"], max((r["similarity"] for r in c["results"] if r["is_expected"]), default=None))
        for c in cases
        if c["type"] == "answerable"
    ]
    parts += ["", "Similaridade do trecho certo em cada pergunta com resposta (do menor para o maior):"]
    for case_id, question, sim in sorted(misses, key=lambda m: m[2] if m[2] is not None else -1)[:6]:
        parts.append(f"- {case_id}: {sim} | {question}")

    report = "\n".join(parts)
    print(report)
    (EVAL_DIR / "results" / "report.md").write_text(report + "\n", encoding="utf-8")


main()
