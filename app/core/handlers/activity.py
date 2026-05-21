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
    if not msg.activity_query:
        return Response(
            text="What kind of spot — food, drinks, something to do?",
            pending_action={"intent": "activity_search", "partial": {}},
        )

    if not memory.city:
        return Response(
            text="What city should I search in?",
            pending_action={
                "intent": "activity_search",
                "partial": {"activity_query": msg.activity_query},
            },
        )

    event = Event(
        group_id=msg.group_id,
        type="activity_search",
        status="pending",
        created_by=msg.user_id,
        payload={"query": msg.activity_query, "city": memory.city},
    )
    session.add(event)
    await session.flush()

    if services is not None:
        await services.arq.enqueue_job(
            "find_places",
            msg.group_id,
            msg.activity_query,
            memory.city,
            str(event.id),
        )

    return Response(
        text=f"I remember you're in {memory.city} — looking for {msg.activity_query}. Back in a sec."
    )
