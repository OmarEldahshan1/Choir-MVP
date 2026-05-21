"""Cross-platform datetime formatting.

POSIX %-d/%-I and Windows %#d/%#I differ, so we format day/hour manually.
"""
from __future__ import annotations

from datetime import datetime


def friendly_datetime(dt: datetime) -> str:
    """'Mon Jun 2 at 7:30 PM'."""
    hour_12 = dt.hour % 12 or 12
    return f"{dt.strftime('%a %b')} {dt.day} at {hour_12}:{dt.minute:02d} {dt.strftime('%p')}"


def friendly_date(dt: datetime) -> str:
    """'Mon Jun 2'."""
    return f"{dt.strftime('%a %b')} {dt.day}"
