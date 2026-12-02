"""Rate limit simples em memória (sem dependência nova).

Serve para o modo de demonstração de um processo só. Em produção, o ideal é
fazer isso no proxy/API gateway (ver DECISIONS.md).
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        if limit <= 0:
            return True
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] < cutoff:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def enforce(scope: str, identity: str, limit: int) -> None:
    if not limiter.allow(f"{scope}:{identity}", limit):
        raise HTTPException(
            status_code=429,
            detail="Muitas requisições em pouco tempo. Aguarde um minuto e tente de novo.",
        )
