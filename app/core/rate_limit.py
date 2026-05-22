"""Redis-backed sliding-ish rate limiter.

Pattern: INCR key, set TTL to window_seconds on the first increment. The window resets
when the TTL expires. Simple and good enough for per-group classifier-call capping —
trades exact "60-second sliding window" precision for one Redis roundtrip per call.

Used from main.py before each classifier call to cap Anthropic API spend per group.
"""
from __future__ import annotations


async def within_rate_limit(
    redis, key: str, max_per_window: int, window_seconds: int = 60,
) -> bool:
    """True if the call should proceed, False if rate-limited.

    `redis` is a redis.asyncio.Redis (or ArqRedis, which subclasses it).
    """
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)
    return count <= max_per_window
