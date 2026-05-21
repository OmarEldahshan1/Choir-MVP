"""FIND_TIME — the When2Meet killer.

Bot posts a 7-day × 3-slot grid (Mon AM/PM/EVE through Sun AM/PM/EVE) as inline buttons.
Each member taps the slots they're free for. Anyone can tap 'Show overlap' to see the best
times where the most people are available.

Slot semantics (in the group's local timezone, derived from city):
  0 = AM  (~8am to noon)
  1 = PM  (~noon to 5pm)
  2 = EVE (~5pm to 10pm)

Callback data shape: t:<request_id>:<day_index>:<slot_index> OR t:<request_id>:show
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.handlers.base import HandlerServices
from app.core.types import GroupMemory, ParsedMessage, Response
from app.db.models import AvailabilityRequest

DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SLOT_LABELS = ["AM", "PM", "EVE"]


def _monday_of(week_offset: int) -> date:
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    return monday + timedelta(weeks=week_offset)


def _build_grid_buttons(req_id: str) -> list[list[tuple[str, str]]]:
    rows: list[list[tuple[str, str]]] = []
    for day_idx, day in enumerate(DAY_LABELS):
        rows.append([
            (f"{day} {SLOT_LABELS[slot_idx]}", f"t:{req_id}:{day_idx}:{slot_idx}")
            for slot_idx in range(3)
        ])
    rows.append([("📊 Show overlap", f"t:{req_id}:show")])
    return rows


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    title = msg.find_time_title or "Meeting time"
    week_offset = msg.find_time_week_offset or 0
    week_start = _monday_of(week_offset)
    week_end = week_start + timedelta(days=6)

    req = AvailabilityRequest(
        group_id=msg.group_id,
        title=title,
        week_start=week_start,
        status="open",
        created_by=msg.user_id,
    )
    session.add(req)
    await session.flush()

    req_id = str(req.id)
    week_str = (
        "this week" if week_offset == 0
        else "next week" if week_offset == 1
        else f"week of {week_start.strftime('%b %d')}"
    )

    text = (
        f"🗓️ Find a time for {title} — {week_str}\n"
        f"({week_start.strftime('%a %b %d')} – {week_end.strftime('%a %b %d')})\n\n"
        "Tap every slot you're free. Tap again to undo.\n"
        "AM = 8am–noon · PM = noon–5pm · EVE = 5pm–10pm\n\n"
        "When everyone's voted, tap 📊 Show overlap."
    )

    return Response(
        text=text,
        payload={"reply_markup_buttons": _build_grid_buttons(req_id)},
    )
