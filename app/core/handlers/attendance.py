"""ATTENDANCE_START — create a meeting and post the take-attendance message.

ATTENDANCE_REPORT — show recent meetings + per-meeting attendance + CSV export.
"""
from __future__ import annotations

import csv
import io

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.date_format import friendly_datetime
from app.core.handlers.base import HandlerServices
from app.core.memory.roster import list_members
from app.core.types import GroupMemory, ParsedMessage, Response
from app.db.models import AttendanceRecord, Meeting


async def handle_start(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    title = msg.attendance_title or "Meeting"
    meeting = Meeting(
        group_id=msg.group_id,
        title=title,
        status="open",
        created_by=msg.user_id,
    )
    session.add(meeting)
    await session.flush()

    meeting_id = str(meeting.id)
    text = (
        f"📋 {title} — taking attendance\n\n"
        "✅ Here (0): nobody yet\n"
        "❌ Out (0): nobody yet\n\n"
        "Tap to mark yourself:"
    )
    return Response(
        text=text,
        payload={
            "reply_markup_buttons": [
                [("✅ I'm here", f"a:h:{meeting_id}"), ("❌ Can't make it", f"a:n:{meeting_id}")],
                [("🔒 Close attendance", f"a:c:{meeting_id}")],
            ],
            "record_message_id": {"table": "meeting", "id": meeting_id},
        },
    )


async def handle_report(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    stmt = (
        select(Meeting)
        .where(Meeting.group_id == msg.group_id)
        .order_by(Meeting.created_at.desc())
        .limit(8)
    )
    meetings = list((await session.execute(stmt)).scalars().all())
    if not meetings:
        return Response(
            text="No meetings on record yet. Try 'take attendance for tonight' to start one."
        )

    roster = await list_members(session, msg.group_id)
    roster_size = len(roster)

    lines = [f"📊 Recent attendance ({len(meetings)} meeting{'s' if len(meetings) != 1 else ''}):", ""]
    csv_rows: list[list[str]] = [["meeting", "date", "status", "here_count", "absent_count", "roster_size", "attendance_pct"]]

    for m in meetings:
        records = list(
            (
                await session.execute(
                    select(AttendanceRecord).where(AttendanceRecord.meeting_id == m.id)
                )
            ).scalars().all()
        )
        here_count = sum(1 for r in records if r.status == "here")
        absent_count = sum(1 for r in records if r.status == "absent")
        pct = int(here_count / roster_size * 100) if roster_size else 0
        date_str = friendly_datetime(m.created_at, memory.timezone)
        status_emoji = "🔒" if m.status == "closed" else "🟢"
        lines.append(f"{status_emoji} {m.title} — {date_str}")
        if roster_size:
            lines.append(f"    {here_count}/{roster_size} here ({pct}%) · {absent_count} declined")
        else:
            lines.append(f"    {here_count} here · {absent_count} declined")
        lines.append("")
        csv_rows.append([
            m.title, m.created_at.isoformat(), m.status,
            str(here_count), str(absent_count), str(roster_size), str(pct),
        ])

    buf = io.StringIO()
    csv.writer(buf).writerows(csv_rows)
    csv_bytes = buf.getvalue().encode("utf-8")

    return Response(
        text="\n".join(lines).rstrip(),
        payload={
            "document": {
                "filename": "attendance.csv",
                "data": csv_bytes,
                "caption": "Full attendance export",
            }
        },
    )
