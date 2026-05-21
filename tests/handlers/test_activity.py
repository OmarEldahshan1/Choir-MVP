from app.db.models import Event
from app.core.handlers import activity
from app.core.services import ServiceContainer
from app.core.types import Intent

from tests.conftest import make_msg


async def test_with_city_writes_event_and_enqueues(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    msg = make_msg(intent=Intent.ACTIVITY_SEARCH, activity_query="rooftop bars")
    resp = await activity.handle(msg, fake_memory, fake_session, services)

    assert resp.ok
    assert "San Francisco" in resp.text
    assert "rooftop bars" in resp.text

    events = [a for a in fake_session.added if isinstance(a, Event)]
    assert len(events) == 1
    assert events[0].type == "activity_search"
    assert events[0].payload["query"] == "rooftop bars"
    assert events[0].payload["city"] == "San Francisco"

    assert len(fake_arq.enqueued) == 1
    assert fake_arq.enqueued[0]["function"] == "find_places"


async def test_missing_query_asks(fake_session, fake_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    msg = make_msg(intent=Intent.ACTIVITY_SEARCH)
    resp = await activity.handle(msg, fake_memory, fake_session, services)
    assert "spot" in resp.text.lower() or "kind" in resp.text.lower()
    assert not fake_arq.enqueued


async def test_no_city_asks_for_city(fake_session, empty_memory, fake_arq):
    services = ServiceContainer(arq=fake_arq)
    msg = make_msg(intent=Intent.ACTIVITY_SEARCH, activity_query="dinner")
    resp = await activity.handle(msg, empty_memory, fake_session, services)
    assert "city" in resp.text.lower()
    assert not fake_arq.enqueued
    assert not [a for a in fake_session.added if isinstance(a, Event)]
