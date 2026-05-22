from dataclasses import dataclass, field

import pytest

from app.core.rate_limit import within_rate_limit


@dataclass
class FakeRedis:
    """Counts INCRs per key; tracks expire calls."""
    counts: dict[str, int] = field(default_factory=dict)
    expires: dict[str, int] = field(default_factory=dict)

    async def incr(self, key: str) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key: str, seconds: int) -> None:
        self.expires[key] = seconds


@pytest.mark.asyncio
async def test_first_call_sets_expire():
    r = FakeRedis()
    assert await within_rate_limit(r, "k", max_per_window=10) is True
    assert r.expires["k"] == 60


@pytest.mark.asyncio
async def test_within_limit_passes_through():
    r = FakeRedis()
    for _ in range(10):
        assert await within_rate_limit(r, "k", max_per_window=10) is True


@pytest.mark.asyncio
async def test_over_limit_blocks():
    r = FakeRedis()
    for _ in range(10):
        await within_rate_limit(r, "k", max_per_window=10)
    assert await within_rate_limit(r, "k", max_per_window=10) is False


@pytest.mark.asyncio
async def test_separate_keys_isolated():
    r = FakeRedis()
    for _ in range(10):
        await within_rate_limit(r, "ka", max_per_window=10)
    # ka exhausted but kb is fresh
    assert await within_rate_limit(r, "kb", max_per_window=10) is True


@pytest.mark.asyncio
async def test_window_seconds_custom():
    r = FakeRedis()
    await within_rate_limit(r, "k", max_per_window=5, window_seconds=30)
    assert r.expires["k"] == 30
