from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Event
from app.handlers.base import HandlerServices
from app.types import GroupMemory, ParsedMessage, Response


def _format_when(dt: datetime) -> str:
    return dt.strftime("%a %b %-d")


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    when_str = _format_when(msg.booking_when) if msg.booking_when else "this week"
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
