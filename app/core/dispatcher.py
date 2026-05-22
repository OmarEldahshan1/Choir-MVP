"""CORE — routes an Intent to the right handler. Platform-agnostic.

Plain match statement. No magic. New intent = new case here.
"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.handlers import (
    activity,
    attendance,
    availability,
    booking,
    find_time,
    member_list,
    member_role,
    plan_recall,
    poll,
    reminder,
    update_settings,
)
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
        case Intent.MEMBER_LIST:
            return await member_list.handle(msg, memory, session, services)
        case Intent.MEMBER_ROLE:
            return await member_role.handle(msg, memory, session, services)
        case Intent.ATTENDANCE_START:
            return await attendance.handle_start(msg, memory, session, services)
        case Intent.ATTENDANCE_REPORT:
            return await attendance.handle_report(msg, memory, session, services)
        case Intent.FIND_TIME:
            return await find_time.handle(msg, memory, session, services)
        case Intent.UPDATE_SETTINGS:
            return await update_settings.handle(msg, memory, session, services)
        case Intent.UNKNOWN | _:
            return Response(
                text=(
                    "I can help with polls, plans, reminders, finding a meeting time, "
                    "taking attendance, and managing the roster. What do you need?"
                )
            )
