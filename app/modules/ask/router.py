import logging
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rate_limit import ask_limiter, limit_by_user
from app.modules.ask import generation
from app.modules.ask.generation import GenerationError
from app.modules.ask.prompt import build_prompt
from app.modules.ask.schemas import AskRequest, AskResponse, SourceResponse
from app.modules.auth.models import User
from app.modules.documents import embeddings
from app.modules.documents.embeddings import EmbeddingError
from app.modules.search.service import search_chunks

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/ask",
    tags=["ask"],
)

TOP_K = 4  # candidatos da busca; o orcamento de caracteres pode usar menos
NOT_FOUND_ANSWER = "Nao encontrei isso nos seus documentos."
_MARKER = re.compile(r"\[(\d+)\]")


def _remove_invalid_markers(answer: str, valid_count: int) -> str:
    """Apaga marcadores como [7] quando nao existe o trecho 7."""

    def keep_or_drop(match: re.Match) -> str:
        return match.group(0) if 1 <= int(match.group(1)) <= valid_count else ""

    cleaned = _MARKER.sub(keep_or_drop, answer)
    return re.sub(r"[ \t]+([.,;:!?])", r"\1", re.sub(r"[ \t]{2,}", " ", cleaned)).strip()


# "def": a rota espera o Ollama (busca e geracao) e o banco, entao roda na pool de threads.
@router.post("", response_model=AskResponse, dependencies=[Depends(limit_by_user(ask_limiter))])
def ask(
    body: AskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        [question_vector] = embeddings.embed_texts([body.question])
    except EmbeddingError as error:
        logger.warning("Pergunta indisponivel (busca): %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O servico de perguntas esta indisponivel no momento.",
        )

    # O id vem do token, nunca do corpo: so entram trechos da propria pessoa.
    rows = search_chunks(db, current_user.id, question_vector, TOP_K, settings.search_min_similarity)

    # Sem trechos parecidos, nem chamamos o modelo: ele inventaria algo.
    if not rows:
        return AskResponse(answer=NOT_FOUND_ANSWER, sources=[])

    prompt = build_prompt(body.question, rows, settings.generation_context_chars)

    try:
        raw_answer = generation.generate_answer(prompt.system, prompt.user)
    except GenerationError as error:
        logger.warning("Pergunta indisponivel (geracao): %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O servico de perguntas esta indisponivel no momento.",
        )

    sources = [
        SourceResponse(
            number=number,
            document_id=row.document_id,
            original_filename=row.original_filename,
            page_number=row.page_number,
        )
        for number, row in enumerate(prompt.used_chunks, start=1)
    ]
    answer = _remove_invalid_markers(raw_answer, len(sources)) or NOT_FOUND_ANSWER
    return AskResponse(answer=answer, sources=sources)
