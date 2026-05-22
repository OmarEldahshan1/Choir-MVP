from app.core.services.validator import ValidatorService

from tests.conftest import FakeLLMClient


async def test_validate_city_accepts_real_city():
    client = FakeLLMClient(responses=['{"valid": true, "reason": "Chicago is a US city"}'])
    svc = ValidatorService(client)
    is_valid, reason = await svc.validate_city("Chicago")
    assert is_valid is True
    assert "Chicago" in (reason or "")


async def test_validate_city_rejects_obvious_garbage():
    client = FakeLLMClient(
        responses=['{"valid": false, "reason": "Looks like a bot command"}']
    )
    svc = ValidatorService(client)
    is_valid, reason = await svc.validate_city("@choir make a poll")
    assert is_valid is False
    assert reason


async def test_validate_city_fails_open_on_llm_error():
    """If Claude is down/errors, don't block the user — accept input."""

    class BrokenClient:
        async def complete(self, *args, **kwargs) -> str:
            raise RuntimeError("LLM down")

    svc = ValidatorService(BrokenClient())
    is_valid, reason = await svc.validate_city("Chicago")
    assert is_valid is True
    assert reason is None


async def test_validate_city_fails_open_on_bad_json():
    client = FakeLLMClient(responses=["this is not json"])
    svc = ValidatorService(client)
    is_valid, _ = await svc.validate_city("Chicago")
    assert is_valid is True


async def test_validate_city_strips_code_fences():
    client = FakeLLMClient(
        responses=['```json\n{"valid": true, "reason": "ok"}\n```']
    )
    svc = ValidatorService(client)
    is_valid, _ = await svc.validate_city("Chicago")
    assert is_valid is True
