from sqlalchemy.ext.asyncio import AsyncSession

from app.core.date_format import friendly_datetime
from app.core.calendar_file import make_ics_bytes
from app.db.models import Event
from app.core.handlers.base import HandlerServices
from app.core.types import GroupMemory, ParsedMessage, Response


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    if not msg.booking_what:
        return Response(
            text="What's the plan — dinner, drinks, a movie?",
            pending_action={"intent": "booking", "partial": {}},
        )
    if not msg.booking_where:
        return Response(
            text=f"Where for {msg.booking_what}?",
            pending_action={"intent": "booking", "partial": {"booking_what": msg.booking_what}},
        )
    if not msg.booking_when:
        return Response(
            text=f"When's {msg.booking_what} at {msg.booking_where}?",
            pending_action={
                "intent": "booking",
                "partial": {"booking_what": msg.booking_what, "booking_where": msg.booking_where},
            },
        )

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

    ics_data = make_ics_bytes(
        uid=event.id,
        summary=f"{msg.booking_what} at {msg.booking_where}",
        location=msg.booking_where,
        start=msg.booking_when,
    )
    filename = f"{msg.booking_what.replace(' ', '_').lower()}.ics"
    return Response(
        text=f"Got it — {msg.booking_what} at {msg.booking_where}, {friendly_datetime(msg.booking_when, memory.timezone)}. I've noted it.",
        payload={"document": {"filename": filename, "data": ics_data, "caption": "Add to your calendar"}},
    )
