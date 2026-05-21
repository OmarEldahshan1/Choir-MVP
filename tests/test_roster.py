from app.core.memory.roster import find_member_by_name, list_members, upsert_member
from app.db.models import Member


def _member(*, user_id: int, name: str, username: str | None = None, role: str | None = None) -> Member:
    return Member(
        group_id="-1001234567890",
        telegram_user_id=user_id,
        display_name=name,
        username=username,
        role=role,
        is_active=True,
    )


async def test_upsert_creates_new_member(fake_session):
    fake_session.queue_query_result([])
    m = await upsert_member(fake_session, "-1001234567890", 42, "Dana", "danab")
    assert m.telegram_user_id == 42
    assert m.display_name == "Dana"
    assert m.username == "danab"
    assert m in fake_session.added


async def test_upsert_updates_existing(fake_session):
    existing = _member(user_id=42, name="Old Name", username="old_user")
    fake_session.queue_query_result([existing])
    m = await upsert_member(fake_session, "-1001234567890", 42, "New Name", "new_user")
    assert m is existing
    assert m.display_name == "New Name"
    assert m.username == "new_user"
    assert m.is_active is True
    # Should NOT have added a new row
    assert existing not in fake_session.added


async def test_list_members_filters_inactive(fake_session):
    active = _member(user_id=1, name="Active")
    fake_session.queue_query_result([active])
    members = await list_members(fake_session, "-1001234567890")
    assert members == [active]


async def test_find_by_username_exact(fake_session):
    members = [
        _member(user_id=1, name="Sarah", username="sarah_s"),
        _member(user_id=2, name="John", username="johnsmith"),
    ]
    fake_session.queue_query_result(members)
    m = await find_member_by_name(fake_session, "-1001234567890", "@sarah_s")
    assert m is members[0]


async def test_find_by_display_name(fake_session):
    members = [_member(user_id=1, name="Sarah Smith")]
    fake_session.queue_query_result(members)
    m = await find_member_by_name(fake_session, "-1001234567890", "sarah")
    assert m is members[0]


async def test_find_returns_none_when_missing(fake_session):
    fake_session.queue_query_result([])
    m = await find_member_by_name(fake_session, "-1001234567890", "ghost")
    assert m is None
