"""FastAPI webhook receiver.

MIXED: core dispatch routing + Telegram-specific I/O (Bot calls, webhook secret, update parsing).
When we add a second channel, the brain-side routing stays; the Telegram-specific bits move
into app/channels/telegram/. See app/channels/base.py for the Channel interface that other
platforms (Discord, GroupMe, WhatsApp) will implement.

Thin routing layer. Each branch delegates to a module: parser/classifier/dispatcher/onboarding.
No intent logic, no formatting logic, no DB-write logic lives here.
"""
from __future__ import annotations

import io
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID

from arq.connections import RedisSettings, create_pool
from fastapi import FastAPI, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, InputFile

from app.channels.telegram import parser as processor
from app.core import classifier, dispatcher
from app.core.classifier import AnthropicClient
from app.core.config import get_settings
from app.core.memory import store as memory_store
from app.core.memory.roster import upsert_member
from app.core.onboarding import flow as onboarding_flow
from app.core.rate_limit import within_rate_limit
from app.core.services import ServiceContainer
from app.core.services.validator import ValidatorService
from app.core.types import Response
from app.db.models import (
    AttendanceRecord,
    AvailabilityRequest,
    AvailabilityResponse,
    Event,
    Group,
    Meeting,
)
from app.db.session import get_session_factory

log = logging.getLogger(__name__)

DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SLOT_LABELS = ["AM", "PM", "EVE"]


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
    validator = None
    if settings.anthropic_api_key:
        llm = AnthropicClient(settings.anthropic_api_key, settings.anthropic_model)
        validator = ValidatorService(llm)
    app.state.services = ServiceContainer(arq=app.state.arq, validator=validator)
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

    # Auto-track members on every incoming message — passive enrollment for the roster.
    # No questions asked. Members can be assigned roles later via "@bot make Sarah president".
    await upsert_member(
        session,
        group_id=msg.group_id,
        telegram_user_id=msg.user_id,
        display_name=msg.user_name,
        username=msg.username,
    )

    memory = await memory_store.load(session, msg.group_id)

    if not memory.onboarding_complete:
        response = await onboarding_flow.on_message(msg, session, state.services)
        await _send(state.bot, msg.group_id, response, session)
        return

    if not processor.is_bot_mentioned(update, state.bot_username):
        return

    # Per-group rate limit — caps Anthropic spend on spammy chats. Configurable via env.
    if not await within_rate_limit(
        state.arq,
        f"ratelimit:classifier:{msg.group_id}",
        state.settings.classifier_max_per_minute,
    ):
        if state.bot is not None:
            try:
                await state.bot.send_message(
                    chat_id=int(msg.group_id),
                    text="Whoa, easy on the @mentions — I'll catch up in a minute.",
                )
            except Exception:
                log.debug("rate-limit notice failed", exc_info=True)
        return

    if state.bot is not None:
        try:
            await state.bot.send_chat_action(chat_id=int(msg.group_id), action="typing")
        except Exception:
            log.debug("send_chat_action failed", exc_info=True)

    msg = await classifier.classify(msg, memory, datetime.now(timezone.utc))
    response = await dispatcher.dispatch(msg, memory, session, state.services)

    # Persist conversational continuity.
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
    telegram_poll_id = poll.get("id")
    stmt = (
        select(Event)
        .where(Event.type.in_(("poll", "availability_poll")))
        .where(Event.payload["telegram_poll_id"].astext == telegram_poll_id)
        .limit(1)
    )
    event = (await session.execute(stmt)).scalar_one_or_none()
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


# ──────────────────────────── Callback router ────────────────────────────


async def _handle_callback_query(cb: dict, session: AsyncSession, state) -> None:
    """Route inline-button taps by data-prefix to the right sub-handler."""
    data = cb.get("data") or ""
    cb_id = cb.get("id")
    if state.bot is None:
        return

    try:
        if data.startswith("r:"):
            await _cb_reminder(cb, session, state)
        elif data.startswith("a:"):
            await _cb_attendance(cb, session, state)
        elif data.startswith("t:"):
            await _cb_time_slot(cb, session, state)
        else:
            if cb_id:
                await state.bot.answer_callback_query(callback_query_id=cb_id)
    except Exception:
        log.exception("callback handler failed for data=%r", data[:80])
        if cb_id:
            try:
                await state.bot.answer_callback_query(callback_query_id=cb_id, text="Something went wrong")
            except Exception:
                pass


async def _cb_reminder(cb: dict, session: AsyncSession, state) -> None:
    """Reminder snooze/done buttons (data prefix 'r:')."""
    cb_id = cb.get("id")
    data = cb["data"]
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    message_id = msg.get("message_id")
    original_text = msg.get("text") or "Reminder"

    parts = data.split(":", 2)
    if len(parts) != 3:
        return
    _, action, event_id_str = parts

    if action == "done":
        await _safe_answer(state.bot, cb_id, "Done")
        await _safe_edit(state.bot, chat_id, message_id, f"{original_text}\n\nDone ✓")
        return

    snooze_seconds = {"s30": 30 * 60, "s60": 60 * 60}.get(action)
    if snooze_seconds is None:
        return

    try:
        event_uuid = UUID(event_id_str)
    except ValueError:
        return

    event = await session.get(Event, event_uuid)
    if event is None:
        await _safe_answer(state.bot, cb_id, "Reminder not found")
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
    await _safe_answer(state.bot, cb_id, f"Snoozed {label}")
    await _safe_edit(state.bot, chat_id, message_id, f"{original_text}\n\nSnoozed {label}.")


async def _cb_attendance(cb: dict, session: AsyncSession, state) -> None:
    """Attendance buttons: a:h:<mtg> (here), a:n:<mtg> (not coming), a:c:<mtg> (close)."""
    cb_id = cb.get("id")
    data = cb["data"]
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    message_id = msg.get("message_id")
    user = cb.get("from") or {}
    user_id = user.get("id")
    display_name = user.get("first_name") or user.get("username") or "someone"

    parts = data.split(":", 2)
    if len(parts) != 3:
        return
    _, action, mtg_id_str = parts
    try:
        mtg_uuid = UUID(mtg_id_str)
    except ValueError:
        return

    meeting = await session.get(Meeting, mtg_uuid)
    if meeting is None:
        await _safe_answer(state.bot, cb_id, "Meeting not found")
        return

    if action == "c":
        meeting.status = "closed"
        meeting.closed_at = datetime.now(timezone.utc)
        await session.flush()
        await _safe_answer(state.bot, cb_id, "Closed")
        await _refresh_attendance_message(
            state.bot, session, meeting, chat_id, message_id, closed=True,
        )
        return

    if action not in ("h", "n") or user_id is None:
        return

    status = "here" if action == "h" else "absent"

    # Upsert this user's attendance record
    stmt = (
        select(AttendanceRecord)
        .where(AttendanceRecord.meeting_id == meeting.id)
        .where(AttendanceRecord.telegram_user_id == int(user_id))
    )
    record = (await session.execute(stmt)).scalar_one_or_none()
    if record is None:
        record = AttendanceRecord(
            meeting_id=meeting.id,
            telegram_user_id=int(user_id),
            display_name=display_name,
            status=status,
        )
        session.add(record)
    else:
        record.status = status
        record.display_name = display_name
        record.marked_at = datetime.now(timezone.utc)
    await session.flush()

    await _safe_answer(state.bot, cb_id, "Marked ✓")
    await _refresh_attendance_message(
        state.bot, session, meeting, chat_id, message_id, closed=False,
    )


async def _refresh_attendance_message(
    bot: Bot,
    session: AsyncSession,
    meeting: Meeting,
    chat_id: int | None,
    message_id: int | None,
    *,
    closed: bool,
) -> None:
    if not chat_id or not message_id:
        return

    records = list(
        (
            await session.execute(
                select(AttendanceRecord).where(AttendanceRecord.meeting_id == meeting.id)
            )
        ).scalars().all()
    )
    here = [r.display_name for r in records if r.status == "here"]
    absent = [r.display_name for r in records if r.status == "absent"]

    header_emoji = "🔒" if closed else "📋"
    suffix = " — closed" if closed else " — taking attendance"
    here_line = f"✅ Here ({len(here)}): " + (", ".join(here) if here else "nobody yet")
    absent_line = f"❌ Out ({len(absent)}): " + (", ".join(absent) if absent else "nobody yet")
    text = f"{header_emoji} {meeting.title}{suffix}\n\n{here_line}\n{absent_line}"
    if not closed:
        text += "\n\nTap to mark yourself:"

    if closed:
        reply_markup = None
    else:
        m_id = str(meeting.id)
        reply_markup = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ I'm here", callback_data=f"a:h:{m_id}"),
                InlineKeyboardButton("❌ Can't make it", callback_data=f"a:n:{m_id}"),
            ],
            [InlineKeyboardButton("🔒 Close attendance", callback_data=f"a:c:{m_id}")],
        ])

    try:
        await bot.edit_message_text(
            chat_id=chat_id, message_id=message_id, text=text, reply_markup=reply_markup,
        )
    except Exception:
        log.debug("edit_message_text (attendance) failed", exc_info=True)


async def _cb_time_slot(cb: dict, session: AsyncSession, state) -> None:
    """Find-a-time buttons: t:<req>:<day>:<slot> (toggle) or t:<req>:show (overlap)."""
    cb_id = cb.get("id")
    data = cb["data"]
    chat_id = (cb.get("message") or {}).get("chat", {}).get("id")
    user = cb.get("from") or {}
    user_id = user.get("id")
    display_name = user.get("first_name") or user.get("username") or "someone"

    parts = data.split(":")
    if len(parts) < 3:
        return
    _, req_id_str, action = parts[0], parts[1], parts[2]

    try:
        req_uuid = UUID(req_id_str)
    except ValueError:
        return

    req = await session.get(AvailabilityRequest, req_uuid)
    if req is None:
        await _safe_answer(state.bot, cb_id, "Request not found")
        return

    if action == "show":
        await _send_overlap_summary(state.bot, session, req, chat_id)
        await _safe_answer(state.bot, cb_id)
        return

    # Toggle slot: action == day_index, parts[3] == slot_index
    if len(parts) != 4 or user_id is None:
        return
    try:
        day_idx = int(action)
        slot_idx = int(parts[3])
    except ValueError:
        return
    if not (0 <= day_idx < 7) or not (0 <= slot_idx < 3):
        return

    stmt = (
        select(AvailabilityResponse)
        .where(AvailabilityResponse.request_id == req.id)
        .where(AvailabilityResponse.telegram_user_id == int(user_id))
        .where(AvailabilityResponse.day_index == day_idx)
        .where(AvailabilityResponse.slot_index == slot_idx)
    )
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is None:
        session.add(AvailabilityResponse(
            request_id=req.id,
            telegram_user_id=int(user_id),
            display_name=display_name,
            day_index=day_idx,
            slot_index=slot_idx,
        ))
        await session.flush()
        await _safe_answer(state.bot, cb_id, f"Added {DAY_LABELS[day_idx]} {SLOT_LABELS[slot_idx]}")
    else:
        await session.delete(existing)
        await session.flush()
        await _safe_answer(state.bot, cb_id, f"Removed {DAY_LABELS[day_idx]} {SLOT_LABELS[slot_idx]}")


async def _send_overlap_summary(
    bot: Bot,
    session: AsyncSession,
    req: AvailabilityRequest,
    chat_id: int | None,
) -> None:
    if not chat_id:
        return

    responses = list(
        (
            await session.execute(
                select(AvailabilityResponse).where(AvailabilityResponse.request_id == req.id)
            )
        ).scalars().all()
    )

    if not responses:
        await bot.send_message(
            chat_id=chat_id,
            text=f"📊 {req.title} — no votes yet. Tap a slot to add your availability.",
        )
        return

    # Per slot: how many distinct users voted?
    slot_users: dict[tuple[int, int], set[int]] = {}
    all_users: set[int] = set()
    user_names: dict[int, str] = {}
    for r in responses:
        slot_users.setdefault((r.day_index, r.slot_index), set()).add(r.telegram_user_id)
        all_users.add(r.telegram_user_id)
        user_names[r.telegram_user_id] = r.display_name

    n_responders = len(all_users)
    # Rank slots by count (descending), then earliest-day then earliest-slot for tie-break
    ranked = sorted(
        slot_users.items(),
        key=lambda kv: (-len(kv[1]), kv[0][0], kv[0][1]),
    )
    top = ranked[:5]

    lines = [
        f"📊 {req.title} — {n_responders} {'person has' if n_responders == 1 else 'people have'} voted:",
        "",
    ]
    for (day_idx, slot_idx), users in top:
        label = f"{DAY_LABELS[day_idx]} {SLOT_LABELS[slot_idx]}"
        names = ", ".join(sorted(user_names[u] for u in users))
        lines.append(f"  • {label} — {len(users)}/{n_responders} ({names})")

    if len(ranked) > 5:
        lines.append(f"  …and {len(ranked) - 5} more slot(s) with at least one vote.")

    lines.append("")
    lines.append("Tap more slots above to add yours, or tap 📊 Show overlap again for fresh totals.")
    await bot.send_message(chat_id=chat_id, text="\n".join(lines))


async def _safe_answer(bot: Bot, cb_id: str | None, text: str | None = None) -> None:
    if not cb_id:
        return
    try:
        if text:
            await bot.answer_callback_query(callback_query_id=cb_id, text=text)
        else:
            await bot.answer_callback_query(callback_query_id=cb_id)
    except Exception:
        log.debug("answer_callback_query failed", exc_info=True)


async def _safe_edit(bot: Bot, chat_id: int | None, message_id: int | None, text: str) -> None:
    if not chat_id or not message_id:
        return
    try:
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
    except Exception:
        log.debug("edit_message_text failed", exc_info=True)


# ──────────────────────────── Outgoing send ──────────────────────────────


def _build_reply_markup(
    buttons: list[list[tuple[str, str]]] | None,
) -> InlineKeyboardMarkup | None:
    if not buttons:
        return None
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label, callback_data=data) for label, data in row]
        for row in buttons
    ])


async def _send(bot: Bot, group_id: str, response: Response, session: AsyncSession) -> None:
    if not response.ok:
        log.error("handler returned error: %s", response.error)
        return

    chat_id = int(group_id)
    payload = response.payload or {}

    if response.method == "sendPoll":
        poll_payload = dict(payload)
        event_id = poll_payload.pop("_event_id", None)
        poll_payload.setdefault("chat_id", chat_id)
        message = await bot.send_poll(**poll_payload)
        if event_id and message.poll is not None:
            event = await session.get(Event, UUID(event_id))
            if event is not None:
                event.payload = {**(event.payload or {}), "telegram_poll_id": message.poll.id}
                await session.flush()
        return

    # default: sendMessage (with optional buttons + document attachment + message_id recording)
    reply_markup = _build_reply_markup(payload.get("reply_markup_buttons"))
    sent = await bot.send_message(
        chat_id=chat_id, text=response.text, reply_markup=reply_markup,
    )

    record = payload.get("record_message_id")
    if record:
        await _record_message_id(session, record, sent.message_id)

    doc = payload.get("document")
    if doc:
        try:
            await bot.send_document(
                chat_id=chat_id,
                document=InputFile(io.BytesIO(doc["data"]), filename=doc["filename"]),
                caption=doc.get("caption"),
            )
        except Exception:
            log.exception("send_document failed")


async def _record_message_id(
    session: AsyncSession, record: dict, message_id: int,
) -> None:
    table = record.get("table")
    row_id = record.get("id")
    if not table or not row_id:
        return
    cls_map = {"meeting": Meeting, "availability_request": AvailabilityRequest}
    cls = cls_map.get(table)
    if cls is None:
        return
    try:
        row = await session.get(cls, UUID(row_id))
    except (ValueError, TypeError):
        return
    if row is not None and hasattr(row, "telegram_message_id"):
        row.telegram_message_id = message_id
        await session.flush()
