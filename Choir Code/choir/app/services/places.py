"""Places service: Claude-backed.

Claude doesn't have realtime business data; it returns plausible suggestions from
its training data. URLs are constructed as Google Maps search URLs, not verified.
Treat output as "ideas to consider," not authoritative listings.
"""
from __future__ import annotations

import json
import logging
import urllib.parse
from dataclasses import dataclass

log = logging.getLogger(__name__)

_PROMPT = """You suggest real places in a city in response to a short query.

Return ONLY a JSON array of up to 3 objects. No preamble, no markdown.
Each object: {{"name": string, "address": string, "rating": number or null}}

Query: {query}
City: {city}
"""


@dataclass
class Place:
    name: str
    address: str
    rating: float | None
    maps_url: str


class PlacesService:
    def __init__(self, llm_client) -> None:
        self._client = llm_client

    async def search(self, query: str, city: str) -> list[Place]:
        prompt = _PROMPT.format(query=query, city=city)
        try:
            raw = await self._client.complete("You return only valid JSON.", prompt)
        except Exception:
            log.exception("PlacesService LLM call failed")
            return []

        try:
            data = json.loads(raw.strip())
        except json.JSONDecodeError:
            log.warning("PlacesService got non-JSON: %r", raw[:200])
            return []

        if not isinstance(data, list):
            return []

        results: list[Place] = []
        for item in data[:3]:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            address = item.get("address")
            if not isinstance(name, str) or not isinstance(address, str):
                continue
            rating = item.get("rating")
            if not isinstance(rating, (int, float)):
                rating = None
            q = urllib.parse.quote_plus(f"{name} {address}")
            results.append(
                Place(
                    name=name,
                    address=address,
                    rating=float(rating) if rating is not None else None,
                    maps_url=f"https://maps.google.com/?q={q}",
                )
            )
        return results
