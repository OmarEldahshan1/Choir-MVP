from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Event
from app.handlers.base import HandlerServices
from app.types import GroupMemory, ParsedMessage, Response


def _format_when(dt) -> str:
    return dt.strftime("%a %b %-d at %-I:%M %p")


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    if not msg.booking_what:
        return Response(text="What's the plan — dinner, drinks, a movie?")
    if not msg.booking_where:
        return Response(text=f"Where for {msg.booking_what}?")
    if not msg.booking_when:
        return Response(text=f"When's {msg.booking_what} at {msg.booking_where}?")

    event = Event(
        group_id=msg.group_id,
        type="booking",
        status="pending",
        created_by=msg.user_id,
        scheduled_at=msg.booking_when,
        payload={
            "what": msg.booking_what,
            "where": msg.booking_where,
            "when": msg.booking_when.isoformat(),
            "headcount": msg.booking_headcount,
        },
    )
    session.add(event)
    await session.flush()

    if services is not None and memory.city:
        await services.arq.enqueue_job(
            "check_weather",
            msg.group_id,
            memory.city,
            msg.booking_when.isoformat(),
            str(event.id),
        )

    return Response(
        text=f"Got it — {msg.booking_what} at {msg.booking_where}, {_format_when(msg.booking_when)}. I've noted it."
    )
