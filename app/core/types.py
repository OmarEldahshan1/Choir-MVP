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
    UNKNOWN = "unknown"


@dataclass
class ParsedMessage:
    group_id: str
    user_id: int
    user_name: str
    text: str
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
