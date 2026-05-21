import json
from datetime import datetime, timezone

import pytest

from app.core.classifier import classify
from app.core.types import Intent

from tests.conftest import FakeLLMClient, load_fixture, make_msg


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 5, 17, 12, 0, tzinfo=timezone.utc)


async def test_classifies_poll(fake_memory, now):
    client = FakeLLMClient(responses=[json.dumps(load_fixture("classifier_poll.json"))])
    msg = await classify(make_msg("@choir poll: where to eat Friday — Pizza, Sushi, Tacos"), fake_memory, now, client)

    assert msg.intent is Intent.POLL
    assert msg.poll_question == "Where should we eat Friday?"
    assert msg.poll_options == ["Pizza", "Sushi", "Tacos"]


async def test_classifies_booking_extracts_datetime(fake_memory, now):
    client = FakeLLMClient(responses=[json.dumps(load_fixture("classifier_booking.json"))])
    msg = await classify(make_msg("@choir dinner at Tartine Friday 7:30pm, 5 of us"), fake_memory, now, client)

    assert msg.intent is Intent.BOOKING
    assert msg.booking_what == "dinner"
    assert msg.booking_where == "Tartine"
    assert msg.booking_when == datetime(2026, 5, 22, 19, 30, tzinfo=timezone.utc)
    assert msg.booking_headcount == 5


async def test_classifies_reminder(fake_memory, now):
    client = FakeLLMClient(responses=[json.dumps(load_fixture("classifier_reminder.json"))])
    msg = await classify(make_msg("@choir remind us to buy ice tomorrow at 10am"), fake_memory, now, client)

    assert msg.intent is Intent.REMINDER
    assert msg.reminder_text == "buy ice for the party"
    assert msg.reminder_when == datetime(2026, 5, 18, 17, 0, tzinfo=timezone.utc)


async def test_classifies_activity_search(fake_memory, now):
    client = FakeLLMClient(responses=[json.dumps(load_fixture("classifier_activity.json"))])
    msg = await classify(make_msg("@choir rooftop bar ideas"), fake_memory, now, client)

    assert msg.intent is Intent.ACTIVITY_SEARCH
    assert msg.activity_query == "rooftop bars"


async def test_unknown_intent(fake_memory, now):
    client = FakeLLMClient(responses=[json.dumps(load_fixture("classifier_unknown.json"))])
    msg = await classify(make_msg("@choir what's the meaning of life"), fake_memory, now, client)

    assert msg.intent is Intent.UNKNOWN


async def test_malformed_json_falls_back_to_unknown(fake_memory, now):
    client = FakeLLMClient(responses=["this is not json"])
    msg = await classify(make_msg("@choir something"), fake_memory, now, client)
    assert msg.intent is Intent.UNKNOWN


async def test_invalid_intent_string_falls_back_to_unknown(fake_memory, now):
    client = FakeLLMClient(responses=[json.dumps({"intent": "shopping"})])
    msg = await classify(make_msg("@choir buy stuff"), fake_memory, now, client)
    assert msg.intent is Intent.UNKNOWN


async def test_client_exception_falls_back_to_unknown(fake_memory, now):
    class Boom:
        async def complete(self, system: str, user: str) -> str:
            raise RuntimeError("nope")

    msg = await classify(make_msg("@choir hi"), fake_memory, now, Boom())
    assert msg.intent is Intent.UNKNOWN


async def test_system_prompt_includes_group_context(fake_memory, now):
    client = FakeLLMClient(responses=[json.dumps(load_fixture("classifier_unknown.json"))])
    await classify(make_msg("@choir hi"), fake_memory, now, client)

    system, _user = client.calls[0]
    assert "The Crew" in system
    assert "San Francisco" in system
    assert "Dana" in system
    assert "2026-05-17T12:00:00+00:00" in system
