from sqlalchemy.ext.asyncio import AsyncSession

from app.core.date_format import friendly_date
from app.db.models import Event
from app.core.handlers.base import HandlerServices
from app.core.types import GroupMemory, ParsedMessage, Response


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    when_str = friendly_date(msg.booking_when, memory.timezone) if msg.booking_when else "this week"
    question = f"Who's free {when_str}?"
    options = ["Free", "Busy"]

    event = Event(
        group_id=msg.group_id,
        type="availability_poll",
        status="open",
        created_by=msg.user_id,
        scheduled_at=msg.booking_when,
        payload={"question": question, "options": options},
    )
    session.add(event)
    await session.flush()

    return Response(
        text=question,
        method="sendPoll",
        payload={
            "chat_id": int(msg.group_id),
            "question": question,
            "options": options,
            "is_anonymous": False,
            "allows_multiple_answers": False,
            "_event_id": str(event.id),
        },
    )
