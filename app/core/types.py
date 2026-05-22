"""CORE — vocabulary used everywhere in the brain.

Platform-agnostic. Every channel produces ParsedMessage and consumes Response, so these types
are the contract between the brain and the mouth/ears. See app/channels/base.py.
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Intent(str, Enum):
    POLL = "poll"
    BOOKING = "booking"
    REMINDER = "reminder"
    ACTIVITY_SEARCH = "activity_search"
    PLAN_RECALL = "plan_recall"
    AVAILABILITY = "availability"
    # Member roster
    MEMBER_LIST = "member_list"
    MEMBER_ROLE = "member_role"
    # Attendance
    ATTENDANCE_START = "attendance_start"
    ATTENDANCE_REPORT = "attendance_report"
    # When2Meet killer
    FIND_TIME = "find_time"
    # Self-service settings reset / update
    UPDATE_SETTINGS = "update_settings"
    UNKNOWN = "unknown"


@dataclass
class ParsedMessage:
    group_id: str
    user_id: int
    user_name: str
    text: str
    username: str | None = None
    intent: Intent = Intent.UNKNOWN
    poll_question: str | None = None
    poll_options: list[str] = field(default_factory=list)
    booking_what: str | None = None
    booking_where: str | None = None
    booking_when: datetime | None = None
    booking_headcount: int | None = None
    reminder_text: str | None = None
    reminder_when: datetime | None = None
    activity_query: str | None = None
    # Roster
    member_name: str | None = None
    member_role: str | None = None
    # Attendance
    attendance_title: str | None = None
    # When2Meet
    find_time_title: str | None = None
    find_time_week_offset: int = 0  # 0 = this week, 1 = next week
    # Settings update
    settings_field: str | None = None  # 'name' | 'city' | 'organizer' | 'all'
    settings_value: str | None = None


@dataclass
class Response:
    text: str
    method: str = "sendMessage"
    payload: dict = field(default_factory=dict)
    error: str | None = None
    pending_action: dict | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass
class GroupMemory:
    group_id: str
    display_name: str | None = None
    city: str | None = None
    timezone: str | None = None
    organizer_name: str | None = None
    recent_events: list[dict] = field(default_factory=list)
    onboarding_complete: bool = False
    pending_action: dict | None = None
