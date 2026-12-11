import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rate_limit import limit_by_user, search_limiter
from app.modules.auth.models import User
from app.modules.documents import embeddings
from app.modules.documents.embeddings import EmbeddingError
from app.modules.search.schemas import SearchRequest, SearchResultResponse
from app.modules.search.service import search_chunks

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/search",
    tags=["search"],
)


# "def" (e nao "async def"): a rota espera o Ollama e o banco, e o FastAPI roda
# funcoes "def" numa pool de threads, sem travar as outras requisicoes.
@router.post(
    "",
    response_model=list[SearchResultResponse],
    dependencies=[Depends(limit_by_user(search_limiter))],
)
def search(
    body: SearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        [question_vector] = embeddings.embed_texts([body.question])
    except EmbeddingError as error:
        logger.warning("Busca indisponivel: %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O servico de busca esta indisponivel no momento.",
        )

    # O id vem do token (current_user), nunca do corpo da requisicao.
    return search_chunks(
        db,
        current_user.id,
        question_vector,
        body.top_k,
        settings.search_min_similarity,
    )
