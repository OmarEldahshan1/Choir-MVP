"""Claude-backed input validation for onboarding fields.

The classifier never runs during onboarding (it's a state machine before user is even
@mention-required). So when a user types something off-the-wall when asked "what city are
you in?", we have no safety net — we'd save the literal text and break the timezone derivation.
This service is the safety net: a small synchronous Claude call that flags obviously-invalid
answers so we can ask one more time before accepting.
"""
from __future__ import annotations

import json
import logging
import re

log = logging.getLogger(__name__)

_CITY_PROMPT = """Does this look like a plausible answer to "What city are you in?" for a friend group's bot setup?

Acceptable (return valid=true):
- Any city name (Chicago, San Francisco, Cairo, "the Bay Area")
- "Online", "remote", "various cities", "we move around"
- Slightly misspelled or casual city names

Not acceptable (return valid=false):
- Bot commands like "@bot something" or "make a poll"
- URLs, emails, long descriptions, code snippets
- Just punctuation, emoji-only, gibberish keysmashes
- Anything clearly NOT a place

Return ONLY a JSON object: {"valid": true/false, "reason": "one short sentence"}

Input: {input}
"""

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _parse_json(raw: str) -> dict | None:
    s = _FENCE_RE.sub("", raw.strip()).strip()
    try:
        result = json.loads(s)
        return result if isinstance(result, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", s, re.DOTALL)
        if not match:
            return None
        try:
            result = json.loads(match.group(0))
            return result if isinstance(result, dict) else None
        except json.JSONDecodeError:
            return None


class ValidatorService:
    """Lightweight Claude wrapper for input sanity checks."""

    def __init__(self, llm_client) -> None:
        self._client = llm_client

    async def validate_city(self, text: str) -> tuple[bool, str | None]:
        """Returns (is_valid, reason). On any LLM error, returns (True, None) — fail open."""
        try:
            raw = await self._client.complete(
                "You return only valid JSON.",
                _CITY_PROMPT.replace("{input}", text[:200]),
            )
        except Exception:
            log.exception("ValidatorService LLM call failed for city")
            return True, None

        data = _parse_json(raw)
        if data is None or "valid" not in data:
            log.warning("ValidatorService could not parse: %r", raw[:200])
            return True, None

        is_valid = bool(data.get("valid"))
        reason = data.get("reason") if isinstance(data.get("reason"), str) else None
        return is_valid, reason
