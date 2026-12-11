"""Cliente do Ollama: gera a resposta em texto a partir de um prompt."""

import httpx2

from app.core.config import settings

# Em CPU, ler ~500 tokens e escrever ~150 leva de 30 a 60 s (medido).
REQUEST_TIMEOUT_SECONDS = 180


class GenerationError(Exception):
    """Falha ao gerar a resposta. A mensagem pode ser mostrada com seguranca."""


def _create_client() -> httpx2.Client:
    # Funcao separada para os testes poderem trocar por um cliente falso.
    return httpx2.Client(
        base_url=settings.ollama_base_url,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


def generate_answer(system: str, user: str) -> str:
    """Pede ao modelo uma resposta e devolve o texto (sem espacos nas pontas)."""
    body = {
        "model": settings.generation_model,
        "stream": False,
        "think": False,  # sem "raciocinio" escondido: gasta menos tempo e tokens
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "options": {
            "temperature": 0,  # mesma pergunta, mesma resposta
            "num_ctx": settings.generation_num_ctx,
            "num_predict": settings.generation_max_tokens,
        },
    }

    try:
        with _create_client() as client:
            response = client.post("/api/chat", json=body)
            response.raise_for_status()
            answer = response.json()["message"]["content"]
    except httpx2.HTTPStatusError as error:
        raise GenerationError(
            f"O Ollama respondeu com erro {error.response.status_code}."
        ) from error
    except httpx2.TransportError as error:  # sem conexao, timeout etc.
        raise GenerationError("Nao foi possivel conectar ao Ollama.") from error
    except (ValueError, KeyError, TypeError) as error:  # JSON invalido ou sem "message"
        raise GenerationError("Resposta inesperada do Ollama.") from error

    if not isinstance(answer, str) or not answer.strip():
        raise GenerationError("O modelo devolveu uma resposta vazia.")

    return answer.strip()
