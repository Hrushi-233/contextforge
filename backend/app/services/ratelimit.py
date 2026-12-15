"""Simple sliding-window in-memory rate limiter (per instance).

Documented limitation: per-process memory only; for multi-instance production
deployments swap in a Redis-backed limiter with the same interface.
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import settings

_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(request: Request, bucket: str = "default", limit: int | None = None) -> None:
    limit = limit or settings.contextforge_rate_limit_per_minute
    window = 60.0
    client = request.client.host if request.client else "unknown"
    key = f"{bucket}:{client}"
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded, retry shortly",
            )
        q.append(now)


def reset() -> None:
    with _lock:
        _hits.clear()
