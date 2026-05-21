from app.core.handlers import member_list, member_role
from app.core.types import Intent
from app.db.models import Member

from tests.conftest import make_msg


def _member(*, user_id: int, name: str, username: str | None = None, role: str | None = None) -> Member:
    return Member(
        group_id="-1001234567890",
        telegram_user_id=user_id,
        display_name=name,
        username=username,
        role=role,
        is_active=True,
    )


async def test_member_list_empty(fake_session, fake_memory):
    fake_session.queue_query_result([])
    resp = await member_list.handle(make_msg(intent=Intent.MEMBER_LIST), fake_memory, fake_session)
    assert resp.ok
    assert "no one" in resp.text.lower() or "roster" in resp.text.lower()


async def test_member_list_groups_by_role(fake_session, fake_memory):
    members = [
        _member(user_id=1, name="Sarah", username="sarah_s", role="president"),
        _member(user_id=2, name="John", username="john_t", role="treasurer"),
        _member(user_id=3, name="Bob"),
    ]
    fake_session.queue_query_result(members)
    resp = await member_list.handle(make_msg(intent=Intent.MEMBER_LIST), fake_memory, fake_session)
    assert resp.ok
    assert "Sarah" in resp.text and "president" in resp.text
    assert "John" in resp.text and "treasurer" in resp.text
    assert "Bob" in resp.text
    assert "3 members" in resp.text


async def test_member_role_asks_for_name(fake_session, fake_memory):
    msg = make_msg(intent=Intent.MEMBER_ROLE)
    resp = await member_role.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "who" in resp.text.lower()
    assert resp.pending_action is not None
    assert resp.pending_action["intent"] == "member_role"


async def test_member_role_asks_for_role(fake_session, fake_memory):
    msg = make_msg(intent=Intent.MEMBER_ROLE, member_name="Sarah")
    resp = await member_role.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "role" in resp.text.lower() or "treasurer" in resp.text.lower()
    assert resp.pending_action["partial"]["member_name"] == "Sarah"


async def test_member_role_assigns(fake_session, fake_memory):
    sarah = _member(user_id=42, name="Sarah", username="sarah_s")
    fake_session.queue_query_result([sarah])  # for find_member_by_name -> list_members
    msg = make_msg(intent=Intent.MEMBER_ROLE, member_name="sarah", member_role="treasurer")
    resp = await member_role.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert sarah.role == "treasurer"
    assert "Sarah" in resp.text


async def test_member_role_clear_with_none(fake_session, fake_memory):
    sarah = _member(user_id=42, name="Sarah", role="treasurer")
    fake_session.queue_query_result([sarah])
    msg = make_msg(intent=Intent.MEMBER_ROLE, member_name="sarah", member_role="none")
    resp = await member_role.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert sarah.role is None
    assert "cleared" in resp.text.lower()


async def test_member_role_unknown_person(fake_session, fake_memory):
    fake_session.queue_query_result([])  # no members match
    msg = make_msg(intent=Intent.MEMBER_ROLE, member_name="ghost", member_role="vp")
    resp = await member_role.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "don't see anyone" in resp.text.lower() or "have them say hi" in resp.text.lower()
