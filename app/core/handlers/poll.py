from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Event
from app.core.handlers.base import HandlerServices
from app.core.types import GroupMemory, ParsedMessage, Response


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    if not msg.poll_question:
        return Response(
            text="What's the question and what are the options?",
            pending_action={"intent": "poll", "partial": {}},
        )
    if len(msg.poll_options) < 2:
        return Response(
            text="I need at least two options — what should the choices be?",
            pending_action={"intent": "poll", "partial": {"poll_question": msg.poll_question}},
        )

    event = Event(
        group_id=msg.group_id,
        type="poll",
        status="open",
        created_by=msg.user_id,
        payload={"question": msg.poll_question, "options": msg.poll_options},
    )
    session.add(event)
    await session.flush()

    return Response(
        text=msg.poll_question,
        method="sendPoll",
        payload={
            "chat_id": int(msg.group_id),
            "question": msg.poll_question,
            "options": msg.poll_options,
            "is_anonymous": False,
            "allows_multiple_answers": False,
            "_event_id": str(event.id),
        },
    )
