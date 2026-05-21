"""Member roster: auto-track every speaker + manual role management.

Members are auto-added as they post in the group (passive enrollment — the bot doesn't ask
permission). Roles ("president", "treasurer", etc.) are set by the organizer via the bot.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Member


async def upsert_member(
    session: AsyncSession,
    group_id: str,
    telegram_user_id: int,
    display_name: str,
    username: str | None = None,
) -> Member:
    """Insert (or refresh) a member from an incoming message.

    Updates display_name/username if they've changed, bumps last_seen_at, marks active.
    """
    stmt = (
        select(Member)
        .where(Member.group_id == group_id)
        .where(Member.telegram_user_id == telegram_user_id)
    )
    member = (await session.execute(stmt)).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if member is None:
        member = Member(
            group_id=group_id,
            telegram_user_id=telegram_user_id,
            display_name=display_name,
            username=username,
            last_seen_at=now,
            is_active=True,
        )
        session.add(member)
        await session.flush()
        return member

    if display_name and member.display_name != display_name:
        member.display_name = display_name
    if username and member.username != username:
        member.username = username
    member.last_seen_at = now
    member.is_active = True
    return member


async def list_members(
    session: AsyncSession, group_id: str, *, include_inactive: bool = False,
) -> list[Member]:
    stmt = select(Member).where(Member.group_id == group_id)
    if not include_inactive:
        stmt = stmt.where(Member.is_active.is_(True))
    stmt = stmt.order_by(Member.role.is_(None), Member.role, Member.display_name)
    return list((await session.execute(stmt)).scalars().all())


async def find_member_by_name(
    session: AsyncSession, group_id: str, name: str,
) -> Member | None:
    """Look up a member by @username or display_name. Case-insensitive."""
    target = name.strip().lstrip("@").lower()
    if not target:
        return None
    members = await list_members(session, group_id, include_inactive=True)
    # exact username
    for m in members:
        if m.username and m.username.lower() == target:
            return m
    # exact display_name
    for m in members:
        if m.display_name.lower() == target:
            return m
    # substring fallback
    for m in members:
        if target in m.display_name.lower():
            return m
        if m.username and target in m.username.lower():
            return m
    return None


async def set_role(session: AsyncSession, member: Member, role: str | None) -> None:
    member.role = role
    await session.flush()
