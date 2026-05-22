from app.core.handlers import update_settings
from app.core.onboarding.states import OnboardingState
from app.core.types import Intent
from app.db.models import Group
from app.core.services import ServiceContainer

from tests.conftest import make_msg


def _group() -> Group:
    return Group(
        id="-1001234567890",
        telegram_chat_id=-1001234567890,
        display_name="The Crew",
        city="Chicago",
        timezone="America/Chicago",
        organizer_name="Dana",
        onboarding_complete=True,
    )


async def test_update_city(fake_session, fake_memory, fake_arq):
    group = _group()
    fake_session.preload(Group, "-1001234567890", group)
    services = ServiceContainer(arq=fake_arq)
    msg = make_msg(intent=Intent.UPDATE_SETTINGS, settings_field="city", settings_value="Boston")
    resp = await update_settings.handle(msg, fake_memory, fake_session, services)
    assert resp.ok
    assert group.city == "Boston"
    assert group.timezone is None  # cleared so worker can re-derive
    # Should have enqueued derive_timezone
    assert any(j["function"] == "derive_timezone" for j in fake_arq.enqueued)


async def test_update_name(fake_session, fake_memory):
    group = _group()
    fake_session.preload(Group, "-1001234567890", group)
    msg = make_msg(intent=Intent.UPDATE_SETTINGS, settings_field="name", settings_value="The Squad")
    resp = await update_settings.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert group.display_name == "The Squad"


async def test_update_organizer(fake_session, fake_memory):
    group = _group()
    fake_session.preload(Group, "-1001234567890", group)
    msg = make_msg(intent=Intent.UPDATE_SETTINGS, settings_field="organizer", settings_value="John")
    resp = await update_settings.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert group.organizer_name == "John"


async def test_reset_all_clears_and_restarts_onboarding(fake_session, fake_memory):
    group = _group()
    fake_session.preload(Group, "-1001234567890", group)
    msg = make_msg(intent=Intent.UPDATE_SETTINGS, settings_field="all")
    resp = await update_settings.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert group.onboarding_complete is False
    assert group.onboarding_state == OnboardingState.AWAITING_NAME.value
    assert group.city is None
    assert group.display_name is None
    assert group.organizer_name is None


async def test_missing_value_asks_with_pending_action(fake_session, fake_memory):
    group = _group()
    fake_session.preload(Group, "-1001234567890", group)
    msg = make_msg(intent=Intent.UPDATE_SETTINGS, settings_field="city")
    resp = await update_settings.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert resp.pending_action is not None
    assert resp.pending_action["partial"]["settings_field"] == "city"


async def test_missing_field_asks_what(fake_session, fake_memory):
    group = _group()
    fake_session.preload(Group, "-1001234567890", group)
    msg = make_msg(intent=Intent.UPDATE_SETTINGS)
    resp = await update_settings.handle(msg, fake_memory, fake_session)
    assert resp.ok
    assert "update" in resp.text.lower() or "change" in resp.text.lower()
