from app.db.models import Event
from app.core.handlers import poll
from app.core.types import Intent

from tests.conftest import make_msg


async def test_creates_native_poll_and_event(fake_session, fake_memory):
    msg = make_msg(
        intent=Intent.POLL,
        poll_question="Where Friday?",
        poll_options=["Pizza", "Sushi", "Tacos"],
    )
    resp = await poll.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert resp.method == "sendPoll"
    assert resp.payload["question"] == "Where Friday?"
    assert resp.payload["options"] == ["Pizza", "Sushi", "Tacos"]

    events = [a for a in fake_session.added if isinstance(a, Event)]
    assert len(events) == 1
    assert events[0].type == "poll"
    assert events[0].status == "open"


async def test_missing_options_asks_for_them(fake_session, fake_memory):
    msg = make_msg(intent=Intent.POLL, poll_question="What about Friday?", poll_options=[])
    resp = await poll.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert resp.method == "sendMessage"
    assert "options" in resp.text.lower() or "choices" in resp.text.lower()
    assert not [a for a in fake_session.added if isinstance(a, Event)]


async def test_one_option_rejected(fake_session, fake_memory):
    msg = make_msg(intent=Intent.POLL, poll_question="Friday?", poll_options=["Pizza"])
    resp = await poll.handle(msg, fake_memory, fake_session)
    assert "two" in resp.text.lower() or "at least" in resp.text.lower()


async def test_missing_question_asks_for_it(fake_session, fake_memory):
    msg = make_msg(intent=Intent.POLL, poll_question=None, poll_options=["a", "b"])
    resp = await poll.handle(msg, fake_memory, fake_session)
    assert resp.method == "sendMessage"
    assert "question" in resp.text.lower()


async def test_empty_memory_does_not_break(fake_session, empty_memory):
    msg = make_msg(intent=Intent.POLL, poll_question="x?", poll_options=["a", "b"])
    resp = await poll.handle(msg, empty_memory, fake_session)
    assert resp.ok
    assert resp.method == "sendPoll"
