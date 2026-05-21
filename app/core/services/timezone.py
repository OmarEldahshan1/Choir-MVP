"""Timezone derivation: Claude-backed.

One-shot lookup: given a city, return an IANA timezone string (e.g. 'America/Los_Angeles').
Used during onboarding so the classifier can resolve 'tomorrow at 3pm' correctly.
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger(__name__)

_PROMPT = """Given a city name, return ONLY the canonical IANA timezone identifier (like 'America/Los_Angeles' or 'Europe/London'). No other text. No quotes. No explanation.

City: {city}
"""

_IANA_RE = re.compile(r"^[A-Za-z_]+/[A-Za-z_/\-]+$")


class TimezoneService:
    def __init__(self, llm_client) -> None:
        self._client = llm_client

    async def for_city(self, city: str) -> str | None:
        try:
            raw = await self._client.complete("You return only an IANA timezone string.", _PROMPT.format(city=city))
        except Exception:
            log.exception("TimezoneService LLM call failed for %r", city)
            return None
        candidate = raw.strip().strip("'\"`")
        if _IANA_RE.match(candidate):
            return candidate
        log.warning("TimezoneService got non-IANA reply: %r", candidate[:100])
        return None
