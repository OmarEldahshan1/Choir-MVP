from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Event, Group
from app.core.types import GroupMemory


async def load(session: AsyncSession, group_id: str) -> GroupMemory:
    group = await session.get(Group, group_id)
    if group is None:
        return GroupMemory(group_id=group_id)

    recent_stmt = (
        select(Event)
        .where(Event.group_id == group_id)
        .order_by(Event.created_at.desc())
        .limit(10)
    )
    recent = (await session.execute(recent_stmt)).scalars().all()
    recent_events = [
        {
            "type": e.type,
            "status": e.status,
            "payload": e.payload,
            "scheduled_at": e.scheduled_at.isoformat() if e.scheduled_at else None,
            "created_at": e.created_at.isoformat(),
        }
        for e in recent
    ]

    return GroupMemory(
        group_id=group.id,
        display_name=group.display_name,
        city=group.city,
        timezone=group.timezone,
        organizer_name=group.organizer_name,
        recent_events=recent_events,
        onboarding_complete=group.onboarding_complete,
        pending_action=group.pending_action,
    )


async def touch_last_message(session: AsyncSession, group_id: str) -> None:
    group = await session.get(Group, group_id)
    if group is None:
        return
    group.last_message_at = datetime.now(timezone.utc)
    await session.flush()
