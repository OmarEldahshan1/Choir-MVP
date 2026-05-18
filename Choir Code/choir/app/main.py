"""FastAPI webhook receiver.

Thin routing layer. Each branch delegates to a module: processor/classifier/dispatcher/onboarding.
No intent logic, no formatting logic, no DB-write logic lives here.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from arq.connections import RedisSettings, create_pool
from fastapi import FastAPI, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from telegram import Bot

from app import classifier, dispatcher, processor
from app.config import get_settings
from app.db.models import Group
from app.db.session import get_session_factory
from app.memory import store as memory_store
from app.onboarding import flow as onboarding_flow
from app.services import ServiceContainer
from app.types import Response

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    if settings.telegram_bot_token:
        app.state.bot = Bot(token=settings.telegram_bot_token)
        await app.state.bot.initialize()
        app.state.bot_username = (await app.state.bot.get_me()).username or ""
    else:
        app.state.bot = None
        app.state.bot_username = ""
    app.state.arq = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    app.state.services = ServiceContainer(arq=app.state.arq)
    app.state.session_factory = get_session_factory()
    yield
    await app.state.arq.close()
    if app.state.bot is not None:
        await app.state.bot.shutdown()


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True}


@app.post("/webhook")
async def webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict:
    settings: object = request.app.state.settings
    expected = settings.telegram_webhook_secret
    if expected and x_telegram_bot_api_secret_token != expected:
        raise HTTPException(status_code=401, detail="invalid webhook secret")

    update = await request.json()
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with session_factory() as session:
        await _route(update, session, request.app.state)
        await session.commit()
    return {"ok": True}


async def _route(update: dict, session: AsyncSession, state) -> None:
    if "my_chat_member" in update:
        await onboarding_flow.on_chat_member_update(update["my_chat_member"], session, state.bot)
        return

    if "poll" in update and update["poll"].get("is_closed"):
        await _handle_poll_closed(update["poll"], session, state.bot)
        return

    msg = processor.parse(update)
    if msg is None:
        return

    await _ensure_group_exists(session, update["message"], msg.group_id)
    await memory_store.touch_last_message(session, msg.group_id)

    memory = await memory_store.load(session, msg.group_id)

    if not memory.onboarding_complete:
        response = await onboarding_flow.on_message(msg, session)
        await _send(state.bot, msg.group_id, response, session)
        return

    if not processor.is_bot_mentioned(update, state.bot_username):
        return

    msg = await classifier.classify(msg, memory, datetime.now(timezone.utc))
    response = await dispatcher.dispatch(msg, memory, session, state.services)
    await _send(state.bot, msg.group_id, response, session)


async def _ensure_group_exists(session: AsyncSession, message: dict, group_id: str) -> None:
    existing = await session.get(Group, group_id)
    if existing is not None:
        return
    chat = message.get("chat") or {}
    group = Group(
        id=group_id,
        telegram_chat_id=int(chat.get("id")),
        onboarding_complete=False,
    )
    session.add(group)
    await session.flush()


async def _handle_poll_closed(poll: dict, session: AsyncSession, bot: Bot) -> None:
    """Tally a closed Telegram poll and announce the winner.

    Looks up the originating event by telegram_poll_id to find the chat.
    """
    from sqlalchemy import select

    from app.db.models import Event

    telegram_poll_id = poll.get("id")
    stmt = (
        select(Event)
        .where(Event.type.in_(("poll", "availability_poll")))
        .where(Event.payload["telegram_poll_id"].astext == telegram_poll_id)
        .limit(1)
    )
    result = await session.execute(stmt)
    event = result.scalar_one_or_none()
    if event is None:
        return

    options = poll.get("options") or []
    if not options:
        return
    top = max(options, key=lambda o: o.get("voter_count", 0))
    voters = top.get("voter_count", 0)
    ties = [o for o in options if o.get("voter_count", 0) == voters and voters > 0]
    if len(ties) > 1:
        names = ", ".join(o.get("text", "?") for o in ties)
        text = f"It's a tie between {names} — want to make the call?"
    elif voters == 0:
        text = "The poll closed without any votes."
    else:
        text = f"The poll is in — {top.get('text')} won."

    event.status = "closed"
    await session.flush()
    await bot.send_message(chat_id=int(event.group_id), text=text)


async def _send(bot: Bot, group_id: str, response: Response, session: AsyncSession) -> None:
    if not response.ok:
        log.error("handler returned error: %s", response.error)
        return
    chat_id = int(group_id)
    if response.method == "sendPoll":
        payload = dict(response.payload)
        event_id = payload.pop("_event_id", None)
        payload.setdefault("chat_id", chat_id)
        message = await bot.send_poll(**payload)
        if event_id and message.poll is not None:
            from uuid import UUID

            from app.db.models import Event

            event = await session.get(Event, UUID(event_id))
            if event is not None:
                event.payload = {**(event.payload or {}), "telegram_poll_id": message.poll.id}
                await session.flush()
    else:
        await bot.send_message(chat_id=chat_id, text=response.text)
