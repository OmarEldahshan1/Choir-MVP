from datetime import datetime, timezone

from app.db.models import Event
from app.core.handlers import booking
from app.core.services import ServiceContainer
from app.core.types import Intent

from tests.conftest import make_msg


def _full_msg(**overrides):
    base = dict(
        intent=Intent.BOOKING,
        booking_what="dinner",
        booking_where="Tartine",
        booking_when=datetime(2026, 5, 22, 19, 30, tzinfo=timezone.utc),
        booking_headcount=5,
    )
    base.update(overrides)
    return make_msg(**base)


async def test_happy_path_writes_event_and_enqueues_weather(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    resp = await booking.handle(_full_msg(), fake_memory, fake_session, services)
    assert resp.ok
    assert "dinner" in resp.text and "Tartine" in resp.text

    events = [a for a in fake_session.added if isinstance(a, Event)]
    assert len(events) == 1
    assert events[0].type == "booking"
    assert events[0].status == "pending"
    assert events[0].payload["headcount"] == 5

    assert any(j["function"] == "check_weather" for j in fake_arq.enqueued)


async def test_missing_what_asks_first(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    resp = await booking.handle(_full_msg(booking_what=None), fake_memory, fake_session, services)
    assert "plan" in resp.text.lower() or "dinner" in resp.text.lower() or "what" in resp.text.lower()
    assert not fake_session.added
    assert not fake_arq.enqueued


async def test_missing_where_asks_only_for_where(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    resp = await booking.handle(_full_msg(booking_where=None), fake_memory, fake_session, services)
    assert "where" in resp.text.lower()
    assert "when" not in resp.text.lower()
    assert not fake_session.added


async def test_missing_when_asks_only_for_when(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    resp = await booking.handle(_full_msg(booking_when=None), fake_memory, fake_session, services)
    assert "when" in resp.text.lower()
    assert not fake_session.added


async def test_no_city_means_no_weather_enqueued(fake_session, empty_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    resp = await booking.handle(_full_msg(), empty_memory, fake_session, services)
    assert resp.ok
    assert not [j for j in fake_arq.enqueued if j["function"] == "check_weather"]
