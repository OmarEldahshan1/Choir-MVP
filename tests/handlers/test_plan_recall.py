from datetime import datetime, timezone

from app.db.models import Event
from app.core.handlers import plan_recall
from app.core.types import Intent

from tests.conftest import make_msg


async def test_returns_summary_of_recent_booking(fake_session, fake_memory):
    event = Event(
        group_id="-1001234567890",
        type="booking",
        status="pending",
        payload={"what": "dinner", "where": "Tartine", "when": "2026-05-22T19:30:00+00:00"},
        scheduled_at=datetime(2026, 5, 22, 19, 30, tzinfo=timezone.utc),
    )
    fake_session.queue_query_result([event])

    msg = make_msg(intent=Intent.PLAN_RECALL, text="@choir what's on the books?")
    resp = await plan_recall.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "dinner" in resp.text and "Tartine" in resp.text


async def test_no_events_returns_friendly_empty_message(fake_session, fake_memory):
    fake_session.queue_query_result([])
    msg = make_msg(intent=Intent.PLAN_RECALL)
    resp = await plan_recall.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "don't have" in resp.text.lower() or "no plans" in resp.text.lower()


async def test_summarizes_availability_poll(fake_session, fake_memory):
    event = Event(
        group_id="-1001234567890",
        type="availability_poll",
        status="open",
        payload={"question": "Who's free Friday?", "options": ["Free", "Busy"]},
        scheduled_at=datetime(2026, 5, 22, 19, 0, tzinfo=timezone.utc),
    )
    fake_session.queue_query_result([event])

    msg = make_msg(intent=Intent.PLAN_RECALL)
    resp = await plan_recall.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "availability" in resp.text.lower()


async def test_empty_memory_still_works(fake_session, empty_memory):
    fake_session.queue_query_result([])
    msg = make_msg(intent=Intent.PLAN_RECALL)
    resp = await plan_recall.handle(msg, empty_memory, fake_session)
    assert resp.ok
