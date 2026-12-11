"""Fixed-window rate limiter. Uses Redis when REDIS_URL is set (shared across servers),
otherwise an in-process store (fine for a single server and for tests)."""

from __future__ import annotations

import time
from collections import defaultdict

import structlog

from app.core.config import get_settings
from app.core.errors import RateLimited

log = structlog.get_logger(__name__)


class RateLimiter:
    def __init__(self, redis_url: str | None = None):
        self._redis = None
        if redis_url:
            import redis.asyncio as redis

            self._redis = redis.from_url(redis_url, encoding="utf-8", decode_responses=True)
        self._local: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))

    async def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Count one hit. Returns (allowed, seconds_until_reset)."""
        now = time.time()
        bucket = int(now // window_seconds)
        reset = int((bucket + 1) * window_seconds - now) + 1
        full_key = f"rl:{key}:{bucket}"
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(full_key)
                pipe.expire(full_key, window_seconds + 5)
                count, _ = await pipe.execute()
                return count <= limit, reset
            except Exception as exc:  # noqa: BLE001 - never take the API down because Redis is down
                log.warning("ratelimit.redis_error", error=str(exc))
        count, _ = self._local[full_key]
        self._local[full_key] = (count + 1, now)
        if len(self._local) > 50_000:  # simple memory bound
            self._local.clear()
        return count + 1 <= limit, reset

    async def enforce(self, key: str, limit: int, window_seconds: int, message: str | None = None) -> None:
        allowed, reset = await self.hit(key, limit, window_seconds)
        if not allowed:
            raise RateLimited(message or "Too many requests. Please slow down.", details={"retry_after": reset})


_limiter: RateLimiter | None = None


def get_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter(get_settings().redis_url)
    return _limiter


def reset_limiter() -> None:
    global _limiter
    _limiter = None
