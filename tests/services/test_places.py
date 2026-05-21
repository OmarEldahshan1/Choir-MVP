import json

from app.core.services.places import PlacesService

from tests.conftest import FakeLLMClient


async def test_returns_up_to_three_places():
    canned = json.dumps([
        {"name": "Top of the Mark", "address": "999 California St", "rating": 4.5},
        {"name": "Charmaine's", "address": "55 Cyril Magnin St", "rating": 4.3},
        {"name": "El Techo", "address": "2516 Mission St", "rating": 4.4},
    ])
    svc = PlacesService(FakeLLMClient(responses=[canned]))
    results = await svc.search("rooftop bars", "San Francisco")
    assert len(results) == 3
    assert results[0].name == "Top of the Mark"
    assert results[0].rating == 4.5
    assert "maps.google.com" in results[0].maps_url


async def test_truncates_to_three():
    canned = json.dumps([{"name": f"P{i}", "address": "addr", "rating": 4.0} for i in range(10)])
    svc = PlacesService(FakeLLMClient(responses=[canned]))
    results = await svc.search("anything", "Anywhere")
    assert len(results) == 3


async def test_malformed_returns_empty():
    svc = PlacesService(FakeLLMClient(responses=["not json at all"]))
    assert await svc.search("x", "y") == []


async def test_non_array_returns_empty():
    svc = PlacesService(FakeLLMClient(responses=[json.dumps({"oops": True})]))
    assert await svc.search("x", "y") == []


async def test_llm_error_returns_empty():
    class Boom:
        async def complete(self, system, user):
            raise RuntimeError("nope")

    svc = PlacesService(Boom())
    assert await svc.search("x", "y") == []


async def test_drops_malformed_entries():
    canned = json.dumps([
        {"name": "Good", "address": "addr", "rating": 4.0},
        {"address": "no name"},
        "totally invalid",
    ])
    svc = PlacesService(FakeLLMClient(responses=[canned]))
    results = await svc.search("x", "y")
    assert len(results) == 1
    assert results[0].name == "Good"
