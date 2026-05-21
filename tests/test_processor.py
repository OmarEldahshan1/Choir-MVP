from app.channels.telegram.parser import is_bot_mentioned, parse


def _text_update(text: str, *, entities: list[dict] | None = None) -> dict:
    return {
        "update_id": 1,
        "message": {
            "message_id": 1,
            "text": text,
            "chat": {"id": -1001234567890, "type": "group"},
            "from": {"id": 42, "first_name": "Dana", "username": "danab"},
            "entities": entities or [],
        },
    }


def test_parse_text_message():
    msg = parse(_text_update("@choir set a reminder"))
    assert msg is not None
    assert msg.group_id == "-1001234567890"
    assert msg.user_id == 42
    assert msg.user_name == "Dana"
    assert msg.text == "@choir set a reminder"


def test_parse_skips_non_text():
    update = {"update_id": 1, "message": {"chat": {"id": 1}, "from": {"id": 1}, "photo": []}}
    assert parse(update) is None


def test_parse_skips_channel_post():
    assert parse({"update_id": 1, "channel_post": {"text": "hi", "chat": {"id": 1}}}) is None


def test_parse_skips_edited_message():
    assert parse({"update_id": 1, "edited_message": {"text": "hi", "chat": {"id": 1}, "from": {"id": 1}}}) is None


def test_parse_uses_username_when_no_first_name():
    update = _text_update("hi")
    update["message"]["from"] = {"id": 7, "username": "noname"}
    msg = parse(update)
    assert msg is not None
    assert msg.user_name == "noname"


def test_mention_detected_via_substring():
    assert is_bot_mentioned(_text_update("@choir hello"), "choir") is True
    assert is_bot_mentioned(_text_update("hello @Choir"), "choir") is True


def test_mention_detected_via_entity():
    entities = [{"type": "mention", "offset": 0, "length": 6}]
    assert is_bot_mentioned(_text_update("@choir something", entities=entities), "choir") is True


def test_mention_absent():
    assert is_bot_mentioned(_text_update("just a regular message"), "choir") is False


def test_mention_returns_false_for_empty_update():
    assert is_bot_mentioned({}, "choir") is False


def test_reply_to_bot_message_counts_as_mention():
    update = _text_update("yes that one")
    update["message"]["reply_to_message"] = {
        "message_id": 99,
        "from": {"id": 1, "username": "choir", "is_bot": True},
        "text": "which option?",
    }
    assert is_bot_mentioned(update, "choir") is True


def test_reply_to_other_user_is_not_a_mention():
    update = _text_update("yes that one")
    update["message"]["reply_to_message"] = {
        "message_id": 99,
        "from": {"id": 2, "username": "someone_else"},
        "text": "anyone hungry?",
    }
    assert is_bot_mentioned(update, "choir") is False


def test_empty_bot_username_does_not_match_anyone():
    update = _text_update("hi")
    update["message"]["reply_to_message"] = {"from": {"username": ""}}
    assert is_bot_mentioned(update, "") is False
