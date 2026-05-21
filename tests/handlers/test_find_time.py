from app.core.handlers import find_time
from app.core.types import Intent
from app.db.models import AvailabilityRequest

from tests.conftest import make_msg


async def test_find_time_creates_request_and_grid(fake_session, fake_memory):
    msg = make_msg(
        intent=Intent.FIND_TIME,
        find_time_title="Exec sync",
        find_time_week_offset=0,
    )
    resp = await find_time.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "Exec sync" in resp.text
    assert "this week" in resp.text.lower()

    reqs = [a for a in fake_session.added if isinstance(a, AvailabilityRequest)]
    assert len(reqs) == 1
    assert reqs[0].title == "Exec sync"
    assert reqs[0].status == "open"

    buttons = resp.payload["reply_markup_buttons"]
    # 7 day rows × 3 slots + 1 show-overlap row
    assert len(buttons) == 8
    for day_row in buttons[:7]:
        assert len(day_row) == 3
    # Every button data starts with "t:<req_id>:"
    req_id = str(reqs[0].id)
    for row in buttons[:7]:
        for _, data in row:
            assert data.startswith(f"t:{req_id}:")
    # Show overlap button
    assert buttons[-1][0][1] == f"t:{req_id}:show"


async def test_find_time_next_week_label(fake_session, fake_memory):
    msg = make_msg(intent=Intent.FIND_TIME, find_time_week_offset=1)
    resp = await find_time.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "next week" in resp.text.lower()


async def test_find_time_default_title(fake_session, fake_memory):
    msg = make_msg(intent=Intent.FIND_TIME)
    resp = await find_time.handle(msg, fake_memory, fake_session)
    assert resp.ok
    reqs = [a for a in fake_session.added if isinstance(a, AvailabilityRequest)]
    assert reqs[0].title == "Meeting time"
