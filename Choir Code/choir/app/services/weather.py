"""Weather service: Claude-backed best-effort.

Claude can't fetch live forecasts. This service asks Claude for a "typical for this
city and date" guess. Treat output as a rough seasonal estimate, NOT a real forecast.
When real weather data matters, swap in a real adapter — the public interface here
matches what a real adapter would expose.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime

log = logging.getLogger(__name__)

_BAD_CONDITIONS = {"Rain", "Thunderstorm", "Snow", "Extreme"}

_PROMPT = """Estimate typical weather for the given city and date based on seasonal climate norms.

Return ONLY a JSON object: {{"condition": one of [Clear, Clouds, Rain, Thunderstorm, Snow, Extreme],
"temp_c": number, "confidence": low|medium|high}}

City: {city}
Date: {date_iso}
"""


@dataclass
class WeatherResult:
    condition: str
    temp_c: float
    is_bad: bool


class WeatherService:
    def __init__(self, llm_client) -> None:
        self._client = llm_client

    async def get_forecast(self, city: str, date: datetime) -> WeatherResult:
        prompt = _PROMPT.format(city=city, date_iso=date.isoformat())
        try:
            raw = await self._client.complete("You return only valid JSON.", prompt)
        except Exception:
            log.exception("WeatherService LLM call failed")
            return WeatherResult(condition="Unknown", temp_c=0.0, is_bad=False)

        try:
            data = json.loads(raw.strip())
        except json.JSONDecodeError:
            log.warning("WeatherService got non-JSON: %r", raw[:200])
            return WeatherResult(condition="Unknown", temp_c=0.0, is_bad=False)

        if not isinstance(data, dict):
            return WeatherResult(condition="Unknown", temp_c=0.0, is_bad=False)

        condition = data.get("condition", "Unknown")
        if not isinstance(condition, str):
            condition = "Unknown"
        temp = data.get("temp_c", 0.0)
        if not isinstance(temp, (int, float)):
            temp = 0.0

        return WeatherResult(
            condition=condition,
            temp_c=float(temp),
            is_bad=condition in _BAD_CONDITIONS,
        )
