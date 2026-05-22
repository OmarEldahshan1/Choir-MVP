"""3-question onboarding state machine.

State lives in groups.onboarding_state. Every reply during onboarding advances the state
and updates the relevant group column. On COMPLETE we flip onboarding_complete=true and
clear onboarding_state.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Group
from app.core.handlers.base import HandlerServices
from app.core.onboarding.states import OnboardingState
from app.core.types import ParsedMessage, Response

INTRO = (
    "Hey, I'm Choir. I help groups coordinate without the back-and-forth. "
    "Three quick questions to get started."
)
Q_NAME = "What do you call yourselves?"
Q_CITY = "What city are you in? I'll use this for timing and suggestions."
Q_ORGANIZER = "Who's usually the one pushing everyone to make plans? Just their name."


def _completion_text(group: Group) -> str:
    return (
        f"Got it. I've set you up as {group.display_name} in {group.city}, "
        f"with {group.organizer_name} as the organizer. "
        "@mention me anytime — polls, plans, reminders, or ideas for what to do."
    )


async def on_chat_member_update(payload: dict, session: AsyncSession, bot) -> None:
    """Triggered when the bot is added to (or removed from) a chat.

    Creates the Group row on add and sends the intro + first question.
    """
    new_member = payload.get("new_chat_member") or {}
    status = new_member.get("status")
    chat = payload.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return

    if status not in {"member", "administrator"}:
        return

    group_id = str(chat_id)
    existing = await session.get(Group, group_id)
    if existing is None:
        existing = Group(
            id=group_id,
            telegram_chat_id=int(chat_id),
            onboarding_complete=False,
            onboarding_state=OnboardingState.AWAITING_NAME.value,
        )
        session.add(existing)
    else:
        existing.onboarding_complete = False
        existing.onboarding_state = OnboardingState.AWAITING_NAME.value
    await session.flush()

    await bot.send_message(chat_id=int(chat_id), text=INTRO)
    await bot.send_message(chat_id=int(chat_id), text=Q_NAME)


async def on_message(
    msg: ParsedMessage,
    session: AsyncSession,
    services: HandlerServices | None = None,
) -> Response:
    """Advance onboarding by one question based on current state."""
    group = await session.get(Group, msg.group_id)
    if group is None:
        return Response(text=INTRO + "\n\n" + Q_NAME)

    if not group.onboarding_state:
        group.onboarding_state = OnboardingState.AWAITING_NAME.value
        await session.flush()
        return Response(text=Q_NAME)

    state = OnboardingState(group.onboarding_state)
    answer = msg.text.strip()

    if state is OnboardingState.AWAITING_NAME:
        group.display_name = answer
        group.onboarding_state = OnboardingState.AWAITING_CITY.value
        await session.flush()
        return Response(text=Q_CITY)

    if state is OnboardingState.AWAITING_CITY:
        # Soft validation: if the answer looks nothing like a city, ask one more time.
        # The validator fails open (returns valid=True) on any LLM error.
        is_valid = True
        if services is not None and getattr(services, "validator", None) is not None:
            is_valid, _ = await services.validator.validate_city(answer)
        if not is_valid:
            group.onboarding_state = OnboardingState.AWAITING_CITY_RETRY.value
            await session.flush()
            return Response(
                text=(
                    f"Hmm, '{answer[:60]}' doesn't look like a city to me. "
                    "What city are you actually in? (You can also fix this later — "
                    "just say 'our city is X'.)"
                )
            )
        group.city = answer
        group.onboarding_state = OnboardingState.AWAITING_ORGANIZER.value
        await session.flush()
        return Response(text=Q_ORGANIZER)

    if state is OnboardingState.AWAITING_CITY_RETRY:
        # Second try — accept whatever they gave. Users can fix via UPDATE_SETTINGS later.
        group.city = answer
        group.onboarding_state = OnboardingState.AWAITING_ORGANIZER.value
        await session.flush()
        return Response(text=Q_ORGANIZER)

    if state is OnboardingState.AWAITING_ORGANIZER:
        group.organizer_name = answer
        group.organizer_user_id = msg.user_id
        group.onboarding_state = None
        group.onboarding_complete = True
        await session.flush()
        if services is not None and group.city and not group.timezone:
            await services.arq.enqueue_job("derive_timezone", group.id)
        return Response(text=_completion_text(group))

    return Response(text=Q_NAME)
