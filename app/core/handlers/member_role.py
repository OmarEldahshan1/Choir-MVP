"""MEMBER_ROLE — set someone's role in the group."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.handlers.base import HandlerServices
from app.core.memory.roster import find_member_by_name, set_role
from app.core.types import GroupMemory, ParsedMessage, Response


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    if not msg.member_name:
        return Response(
            text="Who? e.g. 'make Sarah president' or 'Sarah is the treasurer'.",
            pending_action={"intent": "member_role", "partial": {}},
        )
    if not msg.member_role:
        return Response(
            text=f"What role for {msg.member_name}? (president, treasurer, social chair, etc.)",
            pending_action={
                "intent": "member_role",
                "partial": {"member_name": msg.member_name},
            },
        )

    member = await find_member_by_name(session, msg.group_id, msg.member_name)
    if member is None:
        return Response(
            text=(
                f"I don't see anyone named {msg.member_name} in the roster yet. "
                "People get auto-added when they post in the chat — have them say hi and try again."
            )
        )

    role = msg.member_role.strip().lower()
    if role in ("none", "clear", "remove", "no role"):
        await set_role(session, member, None)
        return Response(text=f"Cleared {member.display_name}'s role.")

    await set_role(session, member, msg.member_role.strip())
    return Response(text=f"Done — {member.display_name} is now {member.role}.")
