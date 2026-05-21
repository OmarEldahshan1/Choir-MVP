import json
from datetime import datetime, timezone

from app.core.services.weather import WeatherService

from tests.conftest import FakeLLMClient


async def test_good_weather_is_not_bad():
    raw = json.dumps({"condition": "Clear", "temp_c": 22.0, "confidence": "high"})
    svc = WeatherService(FakeLLMClient(responses=[raw]))
    result = await svc.get_forecast("San Francisco", datetime(2026, 5, 22, tzinfo=timezone.utc))
    assert result.condition == "Clear"
    assert result.is_bad is False


async def test_rain_is_bad():
    raw = json.dumps({"condition": "Rain", "temp_c": 12.0, "confidence": "medium"})
    svc = WeatherService(FakeLLMClient(responses=[raw]))
    result = await svc.get_forecast("Seattle", datetime(2026, 11, 1, tzinfo=timezone.utc))
    assert result.is_bad is True


async def test_thunderstorm_is_bad():
    raw = json.dumps({"condition": "Thunderstorm", "temp_c": 18.0})
    svc = WeatherService(FakeLLMClient(responses=[raw]))
    result = await svc.get_forecast("Miami", datetime(2026, 8, 1, tzinfo=timezone.utc))
    assert result.is_bad is True


async def test_malformed_falls_back_to_unknown_not_bad():
    svc = WeatherService(FakeLLMClient(responses=["not json"]))
    result = await svc.get_forecast("x", datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert result.condition == "Unknown"
    assert result.is_bad is False


async def test_llm_error_returns_unknown_not_bad():
    class Boom:
        async def complete(self, system, user):
            raise RuntimeError("nope")

    svc = WeatherService(Boom())
    result = await svc.get_forecast("x", datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert result.is_bad is False
