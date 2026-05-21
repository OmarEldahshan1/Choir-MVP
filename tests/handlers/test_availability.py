from datetime import datetime, timezone

from app.db.models import Event
from app.core.handlers import availability
from app.core.types import Intent

from tests.conftest import make_msg


async def test_creates_native_poll_with_free_busy(fake_session, fake_memory):
    msg = make_msg(
        intent=Intent.AVAILABILITY,
        booking_when=datetime(2026, 5, 22, 19, 0, tzinfo=timezone.utc),
    )
    resp = await availability.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert resp.method == "sendPoll"
    assert resp.payload["options"] == ["Free", "Busy"]
    assert "free" in resp.payload["question"].lower()

    events = [a for a in fake_session.added if isinstance(a, Event)]
    assert len(events) == 1
    assert events[0].type == "availability_poll"
    assert events[0].status == "open"


async def test_works_without_specific_date(fake_session, fake_memory):
    msg = make_msg(intent=Intent.AVAILABILITY)
    resp = await availability.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert resp.method == "sendPoll"


async def test_empty_memory_does_not_break(fake_session, empty_memory):
    msg = make_msg(intent=Intent.AVAILABILITY)
    resp = await availability.handle(msg, empty_memory, fake_session)
    assert resp.ok
