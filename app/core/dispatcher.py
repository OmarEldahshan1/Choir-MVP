"""CORE — routes an Intent to the right handler. Platform-agnostic.

Plain match statement. No magic. New intent = new case here.
"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.handlers import activity, availability, booking, plan_recall, poll, reminder
from app.core.handlers.base import HandlerServices
from app.core.types import GroupMemory, Intent, ParsedMessage, Response


async def dispatch(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    match msg.intent:
        case Intent.POLL:
            return await poll.handle(msg, memory, session, services)
        case Intent.BOOKING:
            return await booking.handle(msg, memory, session, services)
        case Intent.REMINDER:
            return await reminder.handle(msg, memory, session, services)
        case Intent.ACTIVITY_SEARCH:
            return await activity.handle(msg, memory, session, services)
        case Intent.PLAN_RECALL:
            return await plan_recall.handle(msg, memory, session, services)
        case Intent.AVAILABILITY:
            return await availability.handle(msg, memory, session, services)
        case Intent.UNKNOWN | _:
            return Response(
                text="I can help with polls, plans, reminders, and finding things to do. What do you need?"
            )
