from app.db.models import Group
from app.core.onboarding import flow
from app.core.onboarding.states import OnboardingState

from tests.conftest import make_msg


def _group(state: OnboardingState | None) -> Group:
    return Group(
        id="-1001234567890",
        telegram_chat_id=-1001234567890,
        onboarding_complete=False,
        onboarding_state=state.value if state else None,
    )


async def test_name_question_records_name_and_asks_city(fake_session):
    group = _group(OnboardingState.AWAITING_NAME)
    fake_session.preload(Group, "-1001234567890", group)

    msg = make_msg(text="The Crew")
    resp = await flow.on_message(msg, fake_session)
    assert "city" in resp.text.lower()
    assert group.display_name == "The Crew"
    assert group.onboarding_state == OnboardingState.AWAITING_CITY.value


async def test_city_question_records_city_and_asks_organizer(fake_session):
    group = _group(OnboardingState.AWAITING_CITY)
    fake_session.preload(Group, "-1001234567890", group)

    msg = make_msg(text="San Francisco")
    resp = await flow.on_message(msg, fake_session)
    assert "organizer" in resp.text.lower() or "pushing" in resp.text.lower() or "plans" in resp.text.lower()
    assert group.city == "San Francisco"
    assert group.onboarding_state == OnboardingState.AWAITING_ORGANIZER.value


async def test_organizer_question_completes_onboarding(fake_session):
    group = _group(OnboardingState.AWAITING_ORGANIZER)
    group.display_name = "The Crew"
    group.city = "San Francisco"
    fake_session.preload(Group, "-1001234567890", group)

    msg = make_msg(text="Dana", user_id=42)
    resp = await flow.on_message(msg, fake_session)
    assert "Got it" in resp.text
    assert "The Crew" in resp.text
    assert "San Francisco" in resp.text
    assert "Dana" in resp.text

    assert group.organizer_name == "Dana"
    assert group.organizer_user_id == 42
    assert group.onboarding_complete is True
    assert group.onboarding_state is None


async def test_unknown_state_defaults_to_name_question(fake_session):
    group = _group(None)
    fake_session.preload(Group, "-1001234567890", group)
    msg = make_msg(text="hi")
    resp = await flow.on_message(msg, fake_session)
    assert "call yourselves" in resp.text.lower() or "name" in resp.text.lower() or "what do you" in resp.text.lower()


async def test_no_group_yet_returns_intro(fake_session):
    msg = make_msg(text="hi")
    resp = await flow.on_message(msg, fake_session)
    assert "Choir" in resp.text


async def test_chat_member_add_creates_group_and_messages(fake_session):
    sent: list[dict] = []

    class FakeBot:
        async def send_message(self, *, chat_id, text):
            sent.append({"chat_id": chat_id, "text": text})

    payload = {
        "new_chat_member": {"status": "member"},
        "chat": {"id": -1001234567890, "type": "group"},
    }
    await flow.on_chat_member_update(payload, fake_session, FakeBot())

    assert len(sent) == 2
    assert "Choir" in sent[0]["text"]
    assert "call yourselves" in sent[1]["text"].lower()

    groups = [a for a in fake_session.added if isinstance(a, Group)]
    assert len(groups) == 1
    assert groups[0].onboarding_state == OnboardingState.AWAITING_NAME.value


async def test_chat_member_left_does_nothing(fake_session):
    sent: list = []

    class FakeBot:
        async def send_message(self, **kwargs):
            sent.append(kwargs)

    payload = {"new_chat_member": {"status": "left"}, "chat": {"id": -1, "type": "group"}}
    await flow.on_chat_member_update(payload, fake_session, FakeBot())
    assert not sent
    assert not fake_session.added
