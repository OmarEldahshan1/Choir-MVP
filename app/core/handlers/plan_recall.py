from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.date_format import friendly_date, friendly_datetime
from app.db.models import Event
from app.core.handlers.base import HandlerServices
from app.core.types import GroupMemory, ParsedMessage, Response


def _summarize(event: Event, timezone_name: str | None) -> str:
    payload = event.payload or {}
    if event.type == "booking":
        what = payload.get("what", "the plan")
        where = payload.get("where", "")
        when = friendly_datetime(event.scheduled_at, timezone_name) if event.scheduled_at else ""
        pieces = [what]
        if where:
            pieces.append(f"at {where}")
        if when:
            pieces.append(when)
        return f"Last plan: {' '.join(pieces)}."
    if event.type == "availability_poll":
        when = friendly_date(event.scheduled_at, timezone_name) if event.scheduled_at else "this week"
        return f"Last thing on deck: an availability poll for {when}."
    return f"Last plan ({event.type}): {payload}."


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    stmt = (
        select(Event)
        .where(Event.group_id == msg.group_id)
        .where(Event.type.in_(("booking", "availability_poll")))
        .where(Event.status.in_(("pending", "open", "done")))
        .order_by(Event.created_at.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    event = result.scalar_one_or_none()
    if event is None:
        return Response(text="I don't have any confirmed plans on record yet.")
    return Response(text=_summarize(event, memory.timezone))
