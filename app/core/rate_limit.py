"""Limitador de requisicoes em memoria (janela deslizante).

Limitacao conhecida: a contagem vive no processo. Reiniciar o servidor zera tudo,
e com varios processos cada um conta separado. Para producao, o caminho e o Redis.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status

from app.core.config import settings
from app.core.deps import get_current_user
from app.modules.auth.models import User


class RateLimiter:
    """Permite no maximo `max_requests` pedidos por chave em `window_seconds`."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock  # injetavel: os testes usam um relogio falso
        self._hits: dict[str, deque[float]] = {}
        # As rotas "def" rodam em threads; sem o lock, duas threads poderiam
        # ler a mesma contagem e deixar passar mais pedidos que o limite.
        self._lock = threading.Lock()

    def hit(self, key: str) -> int | None:
        """Registra um pedido. Devolve None se passou, ou os segundos a esperar se bloqueou.

        Pedidos bloqueados nao entram na contagem.
        """
        with self._lock:
            now = self._clock()
            window_start = now - self.window_seconds
            hits = self._hits.setdefault(key, deque())

            while hits and hits[0] <= window_start:  # esquece o que saiu da janela
                hits.popleft()

            if len(hits) >= self.max_requests:
                wait = hits[0] + self.window_seconds - now
                return max(1, math.ceil(wait))

            hits.append(now)
            return None

    def reset(self) -> None:
        """Apaga todas as contagens (usado nos testes)."""
        with self._lock:
            self._hits.clear()


WINDOW_SECONDS = 60

login_limiter = RateLimiter(settings.login_rate_limit_per_minute, WINDOW_SECONDS)

search_limiter = RateLimiter(settings.search_rate_limit_per_minute, WINDOW_SECONDS)
ask_limiter = RateLimiter(settings.ask_rate_limit_per_minute, WINDOW_SECONDS)

ALL_LIMITERS = [login_limiter, search_limiter, ask_limiter]


def reset_all_limiters() -> None:
    for limiter in ALL_LIMITERS:
        limiter.reset()


def _reject(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Muitas requisicoes. Tente novamente em instantes.",
        headers={"Retry-After": str(retry_after)},
    )


def limit_by_ip(limiter: RateLimiter):
    """Cria uma dependencia do FastAPI que limita por IP (para rotas sem login)."""

    def dependency(request: Request) -> None:
        ip = request.client.host if request.client else "desconhecido"
        retry_after = limiter.hit(ip)
        if retry_after is not None:
            raise _reject(retry_after)

    return dependency


def limit_by_user(limiter: RateLimiter):
    """Cria uma dependencia que limita por usuario logado (o id vem do token)."""

    # Depende de get_current_user: sem token valido responde 401 e nao gasta cota.
    def dependency(current_user: User = Depends(get_current_user)) -> None:
        retry_after = limiter.hit(str(current_user.id))
        if retry_after is not None:
            raise _reject(retry_after)

    return dependency
