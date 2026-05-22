from dataclasses import dataclass
from typing import Any


@dataclass
class ServiceContainer:
    """Services injected into handlers and onboarding.

    `arq` is an arq.connections.ArqRedis pool in production; tests substitute a fake.
    `validator` is a Claude-backed input checker used by onboarding (live in webhook process).
    `places` / `weather` / `timezone` are typically only used inside ARQ tasks but live here
    so the worker can construct one container at startup.
    """

    arq: Any
    validator: Any = None
    places: Any = None
    weather: Any = None
    timezone: Any = None


__all__ = ["ServiceContainer"]
