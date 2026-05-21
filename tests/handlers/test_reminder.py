from datetime import datetime, timedelta, timezone

from app.db.models import Event
from app.core.handlers import reminder
from app.core.services import ServiceContainer
from app.core.types import Intent

from tests.conftest import make_msg


def _future(hours: int = 2) -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=hours)


async def test_happy_path_writes_event_and_enqueues(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    msg = make_msg(
        intent=Intent.REMINDER,
        reminder_text="buy ice",
        reminder_when=_future(3),
    )
    resp = await reminder.handle(msg, fake_memory, fake_session, services)
    assert resp.ok
    assert "reminder set" in resp.text.lower()

    events = [a for a in fake_session.added if isinstance(a, Event)]
    assert len(events) == 1
    assert events[0].type == "reminder"
    assert events[0].payload["text"] == "buy ice"

    assert len(fake_arq.enqueued) == 1
    assert fake_arq.enqueued[0]["function"] == "send_reminder"
    assert "_defer_until" in fake_arq.enqueued[0]["kwargs"]

    assert events[0].payload["job_id"] is not None


async def test_missing_text_asks(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    msg = make_msg(intent=Intent.REMINDER, reminder_when=_future())
    resp = await reminder.handle(msg, fake_memory, fake_session, services)
    assert "remind" in resp.text.lower()
    assert not fake_arq.enqueued


async def test_missing_time_asks(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    msg = make_msg(intent=Intent.REMINDER, reminder_text="buy ice")
    resp = await reminder.handle(msg, fake_memory, fake_session, services)
    assert "when" in resp.text.lower()
    assert not fake_arq.enqueued


async def test_past_time_rejected(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    msg = make_msg(intent=Intent.REMINDER, reminder_text="x", reminder_when=past)
    resp = await reminder.handle(msg, fake_memory, fake_session, services)
    assert "passed" in resp.text.lower() or "already" in resp.text.lower()
    assert not fake_arq.enqueued


async def test_empty_memory_does_not_break(fake_session, empty_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    msg = make_msg(intent=Intent.REMINDER, reminder_text="buy ice", reminder_when=_future())
    resp = await reminder.handle(msg, empty_memory, fake_session, services)
    assert resp.ok
