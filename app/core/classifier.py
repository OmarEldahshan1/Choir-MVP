"""CORE — the single Claude call per user message.

Takes a ParsedMessage (from any channel) plus GroupMemory, returns the same ParsedMessage
with intent + extracted fields filled in. Falls back to UNKNOWN on any LLM error.
"""
import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from app.core.config import get_settings
from app.core.types import GroupMemory, Intent, ParsedMessage

log = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).parent / "prompts" / "system.md"
_PROMPT_TEMPLATE: str | None = None


def _load_template() -> str:
    global _PROMPT_TEMPLATE
    if _PROMPT_TEMPLATE is None:
        _PROMPT_TEMPLATE = _PROMPT_PATH.read_text()
    return _PROMPT_TEMPLATE


def _render_system_prompt(memory: GroupMemory, now: datetime) -> str:
    template = _load_template()
    recent = "\n".join(
        f"- {e.get('type')} ({e.get('status')}) — {e.get('payload', {})}" for e in memory.recent_events[:5]
    ) or "(none yet)"
    pending = json.dumps(memory.pending_action) if memory.pending_action else "(none)"
    return (
        template.replace("{group_name}", memory.display_name or "(not set)")
        .replace("{city}", memory.city or "(not set)")
        .replace("{timezone}", memory.timezone or "(not set)")
        .replace("{organizer_name}", memory.organizer_name or "(not set)")
        .replace("{recent_events}", recent)
        .replace("{pending_action}", pending)
        .replace("{now_utc}", now.isoformat())
    )


class _LLMClient(Protocol):
    async def complete(self, system: str, user: str) -> str: ...


class AnthropicClient:
    def __init__(self, api_key: str, model: str) -> None:
        from anthropic import AsyncAnthropic

        self._client = AsyncAnthropic(api_key=api_key)
        self._model = model

    async def complete(self, system: str, user: str) -> str:
        message = await self._client.messages.create(
            model=self._model,
            max_tokens=512,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
        )
        parts = [block.text for block in message.content if getattr(block, "type", None) == "text"]
        return "".join(parts)


_default_client: _LLMClient | None = None


def _get_client() -> _LLMClient:
    global _default_client
    if _default_client is None:
        settings = get_settings()
        _default_client = AnthropicClient(settings.anthropic_api_key, settings.anthropic_model)
    return _default_client


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _parse_json(raw: str) -> dict | None:
    """Be forgiving: strip code fences, fall back to first {...} block."""
    s = _FENCE_RE.sub("", raw.strip()).strip()
    try:
        result = json.loads(s)
        return result if isinstance(result, dict) else None
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", s, re.DOTALL)
    if not match:
        return None
    try:
        result = json.loads(match.group(0))
        return result if isinstance(result, dict) else None
    except json.JSONDecodeError:
        return None


def _coerce_intent(raw: Any) -> Intent:
    if not isinstance(raw, str):
        return Intent.UNKNOWN
    try:
        return Intent(raw)
    except ValueError:
        return Intent.UNKNOWN


def _coerce_datetime(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        s = raw.replace("Z", "+00:00")
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _coerce_str(raw: Any) -> str | None:
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _coerce_int(raw: Any) -> int | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    return None


def _coerce_str_list(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [x.strip() for x in raw if isinstance(x, str) and x.strip()]


async def classify(
    msg: ParsedMessage,
    memory: GroupMemory,
    now: datetime,
    client: _LLMClient | None = None,
) -> ParsedMessage:
    """Single LLM call that populates msg.intent and all extracted fields.

    On any error: returns the original msg with intent=UNKNOWN.
    """
    client = client or _get_client()
    system_prompt = _render_system_prompt(memory, now)

    try:
        raw = await client.complete(system_prompt, msg.text)
    except Exception:
        log.exception("classifier LLM call failed")
        msg.intent = Intent.UNKNOWN
        return msg

    log.warning("classifier raw response: %r", raw[:500])
    data = _parse_json(raw)
    if data is None:
        log.warning("classifier could not parse JSON from: %r", raw[:500])
        msg.intent = Intent.UNKNOWN
        return msg

    msg.intent = _coerce_intent(data.get("intent"))
    msg.poll_question = _coerce_str(data.get("poll_question"))
    msg.poll_options = _coerce_str_list(data.get("poll_options"))
    msg.booking_what = _coerce_str(data.get("booking_what"))
    msg.booking_where = _coerce_str(data.get("booking_where"))
    msg.booking_when = _coerce_datetime(data.get("booking_when"))
    msg.booking_headcount = _coerce_int(data.get("booking_headcount"))
    msg.reminder_text = _coerce_str(data.get("reminder_text"))
    msg.reminder_when = _coerce_datetime(data.get("reminder_when"))
    msg.activity_query = _coerce_str(data.get("activity_query"))
    msg.member_name = _coerce_str(data.get("member_name"))
    msg.member_role = _coerce_str(data.get("member_role"))
    msg.attendance_title = _coerce_str(data.get("attendance_title"))
    msg.find_time_title = _coerce_str(data.get("find_time_title"))
    week_offset = _coerce_int(data.get("find_time_week_offset"))
    msg.find_time_week_offset = week_offset if week_offset is not None else 0
    msg.settings_field = _coerce_str(data.get("settings_field"))
    msg.settings_value = _coerce_str(data.get("settings_value"))
    return msg
