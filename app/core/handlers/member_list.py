"""MEMBER_LIST — show the roster."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.handlers.base import HandlerServices
from app.core.memory.roster import list_members
from app.core.types import GroupMemory, ParsedMessage, Response


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    members = await list_members(session, msg.group_id)
    if not members:
        return Response(
            text="No one's on the roster yet. People get auto-added as they post in the chat."
        )

    # Group by role for readability: roles first (alpha), then unrolled members
    with_role = [m for m in members if m.role]
    without_role = [m for m in members if not m.role]

    lines = [f"Roster ({len(members)} member{'s' if len(members) != 1 else ''}):"]
    if with_role:
        lines.append("")
        for m in with_role:
            handle_str = f" @{m.username}" if m.username else ""
            lines.append(f"  • {m.display_name}{handle_str} — {m.role}")
    if without_role:
        if with_role:
            lines.append("")
            lines.append("Members:")
        for m in without_role:
            handle_str = f" @{m.username}" if m.username else ""
            lines.append(f"  • {m.display_name}{handle_str}")

    lines.append("")
    lines.append("Tip: tell me e.g. 'make Sarah treasurer' to assign roles.")
    return Response(text="\n".join(lines))
