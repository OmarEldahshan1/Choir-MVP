"""CHANNEL: telegram — parses Telegram update dicts into our ParsedMessage type.

Every messaging platform has its own incoming-message format. This file is Telegram-specific.
Equivalents for Discord/GroupMe/WhatsApp would live in app/channels/<platform>/processor.py
and satisfy the same parse_incoming() / is_bot_addressed() interface in app/channels/base.py.
"""
from app.core.types import ParsedMessage


def parse(update: dict) -> ParsedMessage | None:
    """Extract a ParsedMessage from a raw Telegram update dict.

    Returns None for updates we don't process: edits, channel posts, non-text messages,
    and system updates (member changes, poll answers, etc.). Those are handled elsewhere.
    """
    message = update.get("message")
    if not message:
        return None
    text = message.get("text")
    if not text:
        return None

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return None

    user = message.get("from") or {}
    user_id = user.get("id")
    if user_id is None:
        return None

    user_name = user.get("first_name") or user.get("username") or "there"
    username = user.get("username")

    return ParsedMessage(
        group_id=str(chat_id),
        user_id=int(user_id),
        user_name=user_name,
        text=text,
        username=username,
    )


def is_bot_mentioned(update: dict, bot_username: str) -> bool:
    """True if the text message in this update @-mentions the bot OR replies to a bot message."""
    message = update.get("message")
    if not message:
        return False

    reply = message.get("reply_to_message") or {}
    reply_from = reply.get("from") or {}
    if reply_from.get("username", "").lower() == bot_username.lstrip("@").lower() and bot_username:
        return True

    text = message.get("text") or ""
    handle = f"@{bot_username.lstrip('@')}"
    if handle.lower() in text.lower():
        return True

    for entity in message.get("entities") or []:
        if entity.get("type") == "mention":
            offset = entity.get("offset", 0)
            length = entity.get("length", 0)
            mentioned = text[offset : offset + length]
            if mentioned.lower() == handle.lower():
                return True
    return False
