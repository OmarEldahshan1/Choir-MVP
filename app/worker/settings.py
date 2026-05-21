"""ARQ WorkerSettings.

MIXED: creates the Telegram Bot client at startup, but the task functions themselves
are mostly platform-agnostic. When we add a second channel, ctx["channel"] (a Channel
adapter — see app/channels/base.py) will replace the direct telegram.Bot dependency.

Run with:
    arq app.worker.settings.WorkerSettings
"""
from __future__ import annotations

from arq.connections import RedisSettings
from arq.cron import cron
from telegram import Bot

from app.core.classifier import AnthropicClient
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.core.services.places import PlacesService
from app.core.services.timezone import TimezoneService
from app.core.services.weather import WeatherService
from app.worker.tasks import (
    check_group_silence,
    check_weather,
    derive_timezone,
    find_places,
    send_reminder,
)


async def on_startup(ctx: dict) -> None:
    settings = get_settings()
    llm = AnthropicClient(settings.anthropic_api_key, settings.anthropic_model)
    ctx["bot"] = Bot(token=settings.telegram_bot_token)
    ctx["session_factory"] = get_session_factory()
    ctx["places"] = PlacesService(llm)
    ctx["weather"] = WeatherService(llm)
    ctx["timezone"] = TimezoneService(llm)


async def on_shutdown(ctx: dict) -> None:
    bot = ctx.get("bot")
    if bot is not None:
        await bot.shutdown()


class WorkerSettings:
    functions = [send_reminder, check_weather, find_places, derive_timezone]
    cron_jobs = [cron(check_group_silence, second={0})]
    on_startup = staticmethod(on_startup)
    on_shutdown = staticmethod(on_shutdown)
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
