"""Shared test fixtures.

No test in this suite touches a real database, redis, or any HTTP service.
"""
from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from app.core.types import GroupMemory, ParsedMessage

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text())


@dataclass
class FakeLLMClient:
    """Returns canned JSON strings in order."""

    responses: list[str] = field(default_factory=list)
    calls: list[tuple[str, str]] = field(default_factory=list)

    async def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if not self.responses:
            raise RuntimeError("FakeLLMClient: no canned response remaining")
        return self.responses.pop(0)


@dataclass
class FakeSession:
    """Records adds, flushes, and lets tests preload `get` lookups."""

    added: list[Any] = field(default_factory=list)
    flushed: int = 0
    committed: int = 0
    _by_pk: dict[tuple[type, Any], Any] = field(default_factory=dict)
    _query_results: list[Iterable[Any]] = field(default_factory=list)

    def add(self, instance: Any) -> None:
        self.added.append(instance)

    async def flush(self) -> None:
        self.flushed += 1

    async def commit(self) -> None:
        self.committed += 1

    async def rollback(self) -> None:
        pass

    async def get(self, cls: type, pk: Any) -> Any | None:
        return self._by_pk.get((cls, pk))

    def preload(self, cls: type, pk: Any, instance: Any) -> None:
        self._by_pk[(cls, pk)] = instance

    def queue_query_result(self, rows: Iterable[Any]) -> None:
        self._query_results.append(rows)

    async def execute(self, _stmt: Any) -> "_FakeResult":
        rows = list(self._query_results.pop(0)) if self._query_results else []
        return _FakeResult(rows)


@dataclass
class _FakeResult:
    rows: list[Any]

    def scalars(self) -> "_FakeScalars":
        return _FakeScalars(self.rows)

    def scalar_one_or_none(self) -> Any | None:
        return self.rows[0] if self.rows else None


@dataclass
class _FakeScalars:
    rows: list[Any]

    def all(self) -> list[Any]:
        return self.rows

    def first(self) -> Any | None:
        return self.rows[0] if self.rows else None


@pytest.fixture
def fake_session() -> FakeSession:
    return FakeSession()


@pytest.fixture
def fake_memory() -> GroupMemory:
    return GroupMemory(
        group_id="-1001234567890",
        display_name="The Crew",
        city="San Francisco",
        timezone="America/Los_Angeles",
        organizer_name="Dana",
        onboarding_complete=True,
    )


@pytest.fixture
def empty_memory() -> GroupMemory:
    return GroupMemory(group_id="-1001234567890")


def make_msg(text: str = "hi", **kwargs: Any) -> ParsedMessage:
    base: dict[str, Any] = {
        "group_id": "-1001234567890",
        "user_id": 42,
        "user_name": "Dana",
        "text": text,
    }
    base.update(kwargs)
    return ParsedMessage(**base)


@pytest.fixture
def msg_factory() -> Callable[..., ParsedMessage]:
    return make_msg


@pytest.fixture
def now_utc() -> datetime:
    return datetime(2026, 5, 17, 12, 0, tzinfo=timezone.utc)


@dataclass
class FakeArq:
    """Captures enqueued jobs for assertion in tests."""

    enqueued: list[dict[str, Any]] = field(default_factory=list)

    async def enqueue_job(self, function: str, *args: Any, **kwargs: Any) -> "_FakeJob":
        self.enqueued.append({"function": function, "args": args, "kwargs": kwargs})
        return _FakeJob(job_id=f"job-{len(self.enqueued)}")


@dataclass
class _FakeJob:
    job_id: str

    async def abort(self) -> bool:
        return True


@pytest.fixture
def fake_arq() -> FakeArq:
    return FakeArq()


@dataclass
class FakePlacesService:
    canned: list[dict[str, Any]] = field(default_factory=list)
    calls: list[tuple[str, str]] = field(default_factory=list)

    async def search(self, query: str, city: str) -> list[Any]:
        from app.core.services.places import Place

        self.calls.append((query, city))
        return [Place(**c) for c in self.canned]


@dataclass
class FakeWeatherService:
    canned: Any | None = None
    calls: list[tuple[str, datetime]] = field(default_factory=list)

    async def get_forecast(self, city: str, date: datetime) -> Any:
        from app.core.services.weather import WeatherResult

        self.calls.append((city, date))
        return self.canned or WeatherResult(condition="Clear", temp_c=20.0, is_bad=False)


__all__ = [
    "FakeArq",
    "FakeLLMClient",
    "FakePlacesService",
    "FakeSession",
    "FakeWeatherService",
    "load_fixture",
    "make_msg",
]
