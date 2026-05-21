"""FastAPI webhook receiver.

MIXED: core dispatch routing + Telegram-specific I/O (Bot calls, webhook secret, update parsing).
When we add a second channel, the brain-side routing stays; the Telegram-specific bits move
into app/channels/telegram/. See app/channels/base.py for the Channel interface that other
platforms (Discord, GroupMe, WhatsApp) will implement.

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

from app.core import classifier, dispatcher
from app.channels.telegram import parser as processor
from app.core.config import get_settings
from app.db.models import Group
from app.db.session import get_session_factory
from app.core.memory import store as memory_store
from app.core.onboarding import flow as onboarding_flow
from app.core.services import ServiceContainer
from app.core.types import Response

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
async def healthz(request: Request) -> dict:
    state = request.app.state
    checks: dict[str, str] = {}

    try:
        from sqlalchemy import text

        async with state.session_factory() as session:
            await session.execute(text("SELECT 1"))
        checks["db"] = "ok"
    except Exception as e:
        checks["db"] = f"error: {type(e).__name__}"

    try:
        await state.arq.ping()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {type(e).__name__}"

    checks["bot"] = "ok" if state.bot is not None else "no-token"
    ok = all(v == "ok" for k, v in checks.items() if k != "bot")
    return {"ok": ok, "checks": checks}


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

    if "callback_query" in update:
        await _handle_callback_query(update["callback_query"], session, state)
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
        response = await onboarding_flow.on_message(msg, session, state.services)
        await _send(state.bot, msg.group_id, response, session)
        return

    if not processor.is_bot_mentioned(update, state.bot_username):
        return

    if state.bot is not None:
        try:
            await state.bot.send_chat_action(chat_id=int(msg.group_id), action="typing")
        except Exception:
            log.debug("send_chat_action failed", exc_info=True)

    msg = await classifier.classify(msg, memory, datetime.now(timezone.utc))
    response = await dispatcher.dispatch(msg, memory, session, state.services)

    # Persist conversational continuity: handler sets pending_action when asking for a missing
    # field, leaves it None on success. We mirror that into the groups table.
    group = await session.get(Group, msg.group_id)
    if group is not None:
        group.pending_action = response.pending_action
        await session.flush()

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


async def _handle_callback_query(cb: dict, session: AsyncSession, state) -> None:
    """Handle inline-keyboard button presses (reminder snooze/done)."""
    from datetime import timedelta
    from uuid import UUID

    from app.db.models import Event

    cb_id = cb.get("id")
    data = cb.get("data") or ""
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    message_id = msg.get("message_id")
    original_text = msg.get("text") or "Reminder"

    if not data.startswith("r:") or state.bot is None:
        if cb_id:
            try:
                await state.bot.answer_callback_query(callback_query_id=cb_id)
            except Exception:
                log.debug("answer_callback_query failed", exc_info=True)
        return

    parts = data.split(":", 2)
    if len(parts) != 3:
        return
    _, action, event_id_str = parts

    snooze_seconds = {"s30": 30 * 60, "s60": 60 * 60}.get(action)

    if action == "done":
        try:
            await state.bot.answer_callback_query(callback_query_id=cb_id, text="Done")
        except Exception:
            log.debug("answer_callback_query failed", exc_info=True)
        if chat_id and message_id:
            try:
                await state.bot.edit_message_text(
                    chat_id=chat_id, message_id=message_id, text=f"{original_text}\n\nDone ✓",
                )
            except Exception:
                log.debug("edit_message_text failed", exc_info=True)
        return

    if snooze_seconds is None:
        return

    try:
        event_uuid = UUID(event_id_str)
    except ValueError:
        return

    event = await session.get(Event, event_uuid)
    if event is None:
        try:
            await state.bot.answer_callback_query(callback_query_id=cb_id, text="Reminder not found")
        except Exception:
            pass
        return

    text = (event.payload or {}).get("text", "(reminder)")
    new_time = datetime.now(timezone.utc) + timedelta(seconds=snooze_seconds)
    new_event = Event(
        group_id=event.group_id,
        type="reminder",
        status="pending",
        scheduled_at=new_time,
        payload={"text": text, "job_id": None, "snoozed_from": str(event.id)},
    )
    session.add(new_event)
    await session.flush()
    job = await state.arq.enqueue_job(
        "send_reminder", event.group_id, text, str(new_event.id), _defer_until=new_time,
    )
    new_event.payload = {**new_event.payload, "job_id": getattr(job, "job_id", None)}
    await session.flush()

    label = "30 min" if action == "s30" else "1 hr"
    try:
        await state.bot.answer_callback_query(callback_query_id=cb_id, text=f"Snoozed {label}")
    except Exception:
        log.debug("answer_callback_query failed", exc_info=True)
    if chat_id and message_id:
        try:
            await state.bot.edit_message_text(
                chat_id=chat_id, message_id=message_id, text=f"{original_text}\n\nSnoozed {label}.",
            )
        except Exception:
            log.debug("edit_message_text failed", exc_info=True)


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
        ics = (response.payload or {}).get("ics_attachment")
        if ics:
            import io

            from telegram import InputFile

            try:
                await bot.send_document(
                    chat_id=chat_id,
                    document=InputFile(io.BytesIO(ics["data"]), filename=ics["filename"]),
                    caption="Add to your calendar",
                )
            except Exception:
                log.exception("send_document (ics) failed")
