from app.core.handlers import attendance
from app.core.types import Intent
from app.db.models import Meeting

from tests.conftest import make_msg


async def test_attendance_start_creates_meeting_with_buttons(fake_session, fake_memory):
    msg = make_msg(intent=Intent.ATTENDANCE_START, attendance_title="Exec Meeting")
    resp = await attendance.handle_start(msg, fake_memory, fake_session)
    assert resp.ok
    assert "Exec Meeting" in resp.text
    assert "Here" in resp.text and "Out" in resp.text

    meetings = [a for a in fake_session.added if isinstance(a, Meeting)]
    assert len(meetings) == 1
    assert meetings[0].title == "Exec Meeting"
    assert meetings[0].status == "open"

    buttons = resp.payload["reply_markup_buttons"]
    button_labels = [label for row in buttons for label, _ in row]
    assert any("here" in lbl.lower() for lbl in button_labels)
    assert any("can't make it" in lbl.lower() for lbl in button_labels)
    assert any("close" in lbl.lower() for lbl in button_labels)

    # Records message_id back into the meeting row so the callback handler can edit it later
    assert resp.payload["record_message_id"]["table"] == "meeting"


async def test_attendance_start_default_title(fake_session, fake_memory):
    msg = make_msg(intent=Intent.ATTENDANCE_START)
    resp = await attendance.handle_start(msg, fake_memory, fake_session)
    assert resp.ok
    meetings = [a for a in fake_session.added if isinstance(a, Meeting)]
    assert meetings[0].title == "Meeting"


async def test_attendance_report_empty(fake_session, fake_memory):
    fake_session.queue_query_result([])  # no meetings
    msg = make_msg(intent=Intent.ATTENDANCE_REPORT)
    resp = await attendance.handle_report(msg, fake_memory, fake_session)
    assert resp.ok
    assert "no meetings" in resp.text.lower()
