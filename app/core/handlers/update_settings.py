"""UPDATE_SETTINGS — let users fix mistakes from onboarding without re-adding the bot.

Examples the classifier should route here:
- "our city is actually Chicago"        → field=city, value=Chicago
- "set our name to The Crew"            → field=name, value=The Crew
- "make John the organizer"             → field=organizer, value=John
- "reset" / "start over" / "redo setup" → field=all
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.handlers.base import HandlerServices
from app.core.onboarding.states import OnboardingState
from app.core.types import GroupMemory, ParsedMessage, Response
from app.db.models import Group


async def handle(
    msg: ParsedMessage,
    memory: GroupMemory,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    field = (msg.settings_field or "").strip().lower()
    value = (msg.settings_value or "").strip() if msg.settings_value else None

    group = await session.get(Group, msg.group_id)
    if group is None:
        return Response(text="I don't have a record of this group yet — try @-mentioning me first.")

    if field == "all":
        group.display_name = None
        group.city = None
        group.timezone = None
        group.organizer_name = None
        group.organizer_user_id = None
        group.onboarding_complete = False
        group.onboarding_state = OnboardingState.AWAITING_NAME.value
        await session.flush()
        return Response(
            text="Reset. Starting over — what do you call yourselves?"
        )

    if field == "city":
        if not value:
            return Response(
                text="What city should I update to?",
                pending_action={"intent": "update_settings", "partial": {"settings_field": "city"}},
            )
        group.city = value
        group.timezone = None  # clear; worker will re-derive
        await session.flush()
        if services is not None:
            try:
                await services.arq.enqueue_job("derive_timezone", group.id)
            except Exception:
                pass
        return Response(text=f"Updated — your city is now {value}. I'll refresh the timezone in the background.")

    if field == "name":
        if not value:
            return Response(
                text="What should I call the group?",
                pending_action={"intent": "update_settings", "partial": {"settings_field": "name"}},
            )
        group.display_name = value
        await session.flush()
        return Response(text=f"Updated — your group name is now {value}.")

    if field == "organizer":
        if not value:
            return Response(
                text="Who should be the organizer?",
                pending_action={"intent": "update_settings", "partial": {"settings_field": "organizer"}},
            )
        group.organizer_name = value
        await session.flush()
        return Response(text=f"Updated — {value} is now the organizer.")

    return Response(
        text=(
            "What would you like to update? You can change the group name, city, or organizer — "
            "or say 'reset' to start onboarding over."
        ),
        pending_action={"intent": "update_settings", "partial": {}},
    )
