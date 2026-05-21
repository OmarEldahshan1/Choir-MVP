from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.date_format import friendly_datetime
from app.db.models import Event
from app.core.handlers.base import HandlerServices
from app.core.types import GroupMemory, ParsedMessage, Response


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    if not msg.reminder_text:
        return Response(
            text="What should I remind everyone about?",
            pending_action={"intent": "reminder", "partial": {}},
        )
    if not msg.reminder_when:
        return Response(
            text=f"When should I remind everyone to {msg.reminder_text}?",
            pending_action={"intent": "reminder", "partial": {"reminder_text": msg.reminder_text}},
        )

    if msg.reminder_when <= datetime.now(timezone.utc):
        return Response(text="That time's already passed — when should the reminder fire?")

    event = Event(
        group_id=msg.group_id,
        type="reminder",
        status="pending",
        created_by=msg.user_id,
        scheduled_at=msg.reminder_when,
        payload={"text": msg.reminder_text, "job_id": None},
    )
    session.add(event)
    await session.flush()

    if services is not None:
        job = await services.arq.enqueue_job(
            "send_reminder",
            msg.group_id,
            msg.reminder_text,
            str(event.id),
            _defer_until=msg.reminder_when,
        )
        event.payload = {**event.payload, "job_id": getattr(job, "job_id", None)}
        await session.flush()

    return Response(text=f"Reminder set for {friendly_datetime(msg.reminder_when, memory.timezone)}. I'll let the group know.")
