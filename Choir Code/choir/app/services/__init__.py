from dataclasses import dataclass
from typing import Any


@dataclass
class ServiceContainer:
    """Services injected into handlers and ARQ tasks.

    `arq` is an arq.connections.ArqRedis pool in production; tests substitute a fake.
    `places` / `weather` are typically only used inside ARQ tasks, but live here so
    the worker can construct one container at startup.
    """

    arq: Any
    places: Any = None
    weather: Any = None


__all__ = ["ServiceContainer"]
