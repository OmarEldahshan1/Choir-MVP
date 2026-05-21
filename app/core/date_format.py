"""Cross-platform datetime formatting.

POSIX %-d/%-I and Windows %#d/%#I differ, so we format day/hour manually.
Datetimes are stored in UTC; pass the group's IANA timezone to display them locally.
"""
from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

log = logging.getLogger(__name__)


def _localize(dt: datetime, timezone_name: str | None) -> datetime:
    if not timezone_name:
        return dt
    try:
        return dt.astimezone(ZoneInfo(timezone_name))
    except ZoneInfoNotFoundError:
        log.warning("unknown IANA timezone %r — falling back to UTC display", timezone_name)
        return dt


def friendly_datetime(dt: datetime, timezone_name: str | None = None) -> str:
    """'Mon Jun 2 at 7:30 PM CDT' — converts UTC→local if timezone_name is given."""
    local = _localize(dt, timezone_name)
    hour_12 = local.hour % 12 or 12
    tz_suffix = f" {local.tzname()}" if local.tzname() else ""
    return f"{local.strftime('%a %b')} {local.day} at {hour_12}:{local.minute:02d} {local.strftime('%p')}{tz_suffix}"


def friendly_date(dt: datetime, timezone_name: str | None = None) -> str:
    """'Mon Jun 2' — converts UTC→local if timezone_name is given (date may roll a day)."""
    local = _localize(dt, timezone_name)
    return f"{local.strftime('%a %b')} {local.day}"
