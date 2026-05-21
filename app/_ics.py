"""Minimal RFC5545 iCalendar event builder. No external deps."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", r"\;").replace(",", r"\,").replace("\n", r"\n")


def make_ics_bytes(
    *,
    uid: UUID | str,
    summary: str,
    location: str,
    start: datetime,
    duration_minutes: int = 120,
) -> bytes:
    """Build a tiny single-event .ics. Times are emitted in UTC (Z suffix)."""
    end = start + timedelta(minutes=duration_minutes)
    now = datetime.now(timezone.utc)
    body = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//Choir//Telegram bot//EN\r\n"
        "CALSCALE:GREGORIAN\r\n"
        "METHOD:PUBLISH\r\n"
        "BEGIN:VEVENT\r\n"
        f"UID:{uid}@choir\r\n"
        f"DTSTAMP:{_fmt_utc(now)}\r\n"
        f"DTSTART:{_fmt_utc(start)}\r\n"
        f"DTEND:{_fmt_utc(end)}\r\n"
        f"SUMMARY:{_escape(summary)}\r\n"
        f"LOCATION:{_escape(location)}\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    return body.encode("utf-8")
