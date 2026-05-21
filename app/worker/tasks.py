"""ARQ task functions.

MIXED: business logic is platform-agnostic, but the tasks currently call ctx["bot"]
(telegram.Bot) directly. When we add a second channel, ctx["channel"] (a Channel adapter —
see app/channels/base.py) will replace those direct Bot calls.

Each task receives an ARQ ctx dict containing services we populated in WorkerSettings.on_startup:
  ctx["bot"]            telegram.Bot
  ctx["session_factory"] async_sessionmaker
  ctx["places"]         PlacesService
  ctx["weather"]        WeatherService
  ctx["timezone"]       TimezoneService
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select

from app.core.date_format import friendly_date
from app.core.services.places import Place
from app.core.services.weather import WeatherResult
from app.db.models import Event, Group

log = logging.getLogger(__name__)


async def derive_timezone(ctx: dict, group_id: str) -> None:
    """One-shot Claude call to backfill a group's timezone from its city."""
    timezone_service = ctx["timezone"]
    session_factory = ctx["session_factory"]

    async with session_factory() as session:
        group = await session.get(Group, group_id)
        if group is None or not group.city or group.timezone:
            return
        tz = await timezone_service.for_city(group.city)
        if tz:
            group.timezone = tz
            await session.commit()


async def send_reminder(ctx: dict, group_id: str, text: str, event_id: str) -> None:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    bot = ctx["bot"]
    session_factory = ctx["session_factory"]
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("Snooze 30m", callback_data=f"r:s30:{event_id}"),
        InlineKeyboardButton("Snooze 1h", callback_data=f"r:s60:{event_id}"),
        InlineKeyboardButton("Done", callback_data=f"r:done:{event_id}"),
    ]])
    await bot.send_message(chat_id=int(group_id), text=f"Reminder: {text}", reply_markup=keyboard)
    async with session_factory() as session:
        event = await session.get(Event, UUID(event_id))
        if event is not None:
            event.status = "done"
        await session.commit()


async def check_weather(ctx: dict, group_id: str, city: str, when_iso: str, event_id: str) -> None:
    weather = ctx["weather"]
    bot = ctx["bot"]
    session_factory = ctx["session_factory"]

    when = datetime.fromisoformat(when_iso)
    result: WeatherResult = await weather.get_forecast(city, when)

    tz_name: str | None = None
    async with session_factory() as session:
        event = await session.get(Event, UUID(event_id))
        if event is not None:
            event.payload = {**(event.payload or {}), "weather": {
                "condition": result.condition,
                "temp_c": result.temp_c,
                "is_bad": result.is_bad,
            }}
        group = await session.get(Group, group_id)
        if group is not None:
            tz_name = group.timezone
        await session.commit()

    if not result.is_bad:
        return

    nice_date = friendly_date(when, tz_name)
    await bot.send_message(
        chat_id=int(group_id),
        text=f"Heads up — looks like {result.condition.lower()} on {nice_date}. Still on?",
    )


async def find_places(ctx: dict, group_id: str, query: str, city: str, event_id: str) -> None:
    places = ctx["places"]
    bot = ctx["bot"]
    session_factory = ctx["session_factory"]

    results: list[Place] = await places.search(query, city)

    async with session_factory() as session:
        event = await session.get(Event, UUID(event_id))
        if event is not None:
            event.status = "done"
            event.payload = {**(event.payload or {}), "results": [
                {"name": p.name, "address": p.address, "rating": p.rating, "url": p.maps_url}
                for p in results
            ]}
        await session.commit()

    if not results:
        await bot.send_message(
            chat_id=int(group_id),
            text=f"Couldn't find anything for {query} in {city} — try a different angle?",
        )
        return

    lines = []
    for p in results:
        rating = f" ({p.rating}★)" if p.rating is not None else ""
        lines.append(f"{p.name} — {p.address}{rating} {p.maps_url}")
    await bot.send_message(chat_id=int(group_id), text="\n".join(lines))


async def check_group_silence(ctx: dict) -> None:
    """Cron: send a one-time nudge to any group that has gone quiet."""
    from app.core.config import get_settings

    settings = get_settings()
    threshold = datetime.now(timezone.utc) - timedelta(seconds=settings.nudge_silence_seconds)

    bot = ctx["bot"]
    session_factory = ctx["session_factory"]

    async with session_factory() as session:
        stmt = (
            select(Group)
            .where(Group.onboarding_complete.is_(True))
            .where(Group.nudge_sent.is_(False))
            .where(Group.last_message_at.is_not(None))
            .where(Group.last_message_at < threshold)
        )
        rows = (await session.execute(stmt)).scalars().all()
        for group in rows:
            try:
                await bot.send_message(
                    chat_id=int(group.telegram_chat_id),
                    text=(
                        "Haven't heard from you in a bit — need help planning something? "
                        "Just @mention me."
                    ),
                )
                group.nudge_sent = True
            except Exception:
                log.exception("nudge failed for group %s", group.id)
        await session.commit()
