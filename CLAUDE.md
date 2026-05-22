# Choir — Telegram coordination assistant

@mention-only group bot. FastAPI webhook + ARQ worker. Single external dependency: the Anthropic API.

## Layout

The codebase splits brain (platform-agnostic) from mouth/ears (per-platform).
See README.md for the human-readable map.

```
app/
  main.py                          FastAPI entry. Currently MIXED: brain dispatch + Telegram I/O.
                                   Telegram bits move to channels/telegram/ when we add a 2nd platform.
  core/                            THE BRAIN — platform-agnostic. Same code on Telegram, Discord, GroupMe, etc.
    config.py                      Settings (pydantic-settings). One get_settings() entry point.
    types.py                       Intent, ParsedMessage, Response, GroupMemory.
    classifier.py                  The only LLM call per user message. JSON-out, falls back to UNKNOWN on error.
    dispatcher.py                  Plain match statement on Intent. No magic.
    date_format.py                 Cross-platform datetime formatting.
    calendar_file.py               .ics calendar file builder (booking exports).
    handlers/                      poll, booking, reminder, activity, availability, plan_recall,
                                   member_list, member_role, attendance, find_time, update_settings.
                                   Shared signature: handle(msg, memory, session, services=None) -> Response.
                                   attendance.py exports handle_start + handle_report (2 intents).
    rate_limit.py                  Redis-backed per-key INCR+TTL rate limiter.
    services/                      places.py, weather.py, timezone.py, validator.py: Claude-backed adapters.
    memory/store.py                GroupMemory load/save. Reads last 10 events.
    memory/roster.py               Member roster: upsert (auto-track), list, find-by-name, set_role.
    onboarding/                    3-question state machine (AWAITING_NAME -> _CITY -> _ORGANIZER -> COMPLETE).
    prompts/system.md              Classifier system prompt template.
  channels/                        MOUTH AND EARS — one folder per messaging platform.
    base.py                        Channel Protocol — what every platform must implement.
    telegram/parser.py             Telegram update -> ParsedMessage. Pure / sync. No I/O.
    (discord/, groupme/, whatsapp/ — planned)
  db/                              SQLAlchemy 2.0 async models + Alembic migrations. Platform-agnostic.
                                   Tables: groups, members, events, meetings, attendance_records,
                                   availability_requests, availability_responses.
  worker/                          ARQ tasks: send_reminder, check_weather, find_places, derive_timezone
                                   + check_group_silence cron. MIXED: calls telegram.Bot directly today.
tests/                             Pytest-asyncio. Every test is isolated; no real DB / Redis / HTTP / Anthropic.
```

## Engineering rules (from spec)

1. `Intent` is an enum. All branching is on it.
2. Every handler has the same signature: `handle(msg, memory, session, services=None) -> Response`.
3. The classifier is the only place an LLM is called per user message. Services that need LLMs (places, weather) are invoked from ARQ worker tasks, not from handlers.
4. External services are injected adapters, never inline calls.
5. All config in env via `app/core/config.py`.
6. Handlers return `Response`, never raise. Dispatcher checks `response.ok`.
7. Async all the way down.
8. One migration per schema change. Migrations are append-only.
9. Tests don't touch real services.
10. No magic — dispatcher is a plain `match`.

## Claude as sole external API (deviation from original spec)

The original spec called for Google Places, OpenWeatherMap, and Google Calendar adapters. This build replaces them as follows:

- `PlacesService` → asks Claude for plausible places. Output is "ideas to consider," not authoritative listings. URLs are constructed Google Maps search URLs, not verified place URLs.
- `WeatherService` → asks Claude for a typical-for-this-city-and-date guess. NOT a real forecast. The `check_weather` task still only nudges the group on bad-weather guesses, matching spec UX.
- Calendar integration is removed entirely (`gcal.py`, `create_calendar_event` task, calendar fields in booking payload, `test_gcal.py`). The booking handler simply confirms the plan in chat.

When real data matters, swap the service implementations — handlers and worker tasks do not change.

## Other deviations from original spec

- Activity handler does not implement the "confirm city" two-turn dance. If `memory.city` is set, it enqueues the search immediately and tells the user where it's looking. If not, it asks. This drops a Redis-pending-state subsystem that would have required webhook-level pre-classifier dispatch for one minor confirmation flow.
- Onboarding always uses the "new group" intro. Active-group detection in the original spec relied on Telegram chat creation timestamps, which the Bot API does not expose.
- Webhook supports `X-Telegram-Bot-Api-Secret-Token` header verification. Standard Telegram practice — set `TELEGRAM_WEBHOOK_SECRET` and pass the same value to `setWebhook`.
- Model: `claude-haiku-4-5` (env-configurable via `ANTHROPIC_MODEL`). Plenty for intent classification; cheap and fast. Original spec named `claude-sonnet-4-5` which is not a real model ID.

## Running locally

```sh
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env  # fill in tokens
alembic upgrade head
uvicorn app.main:app --reload --port 8000
# in another shell:
arq app.worker.settings.WorkerSettings
```

Expose the webhook via ngrok and register with Telegram:

```sh
curl -X POST "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/setWebhook" \
  -d "url=https://<ngrok>/webhook" \
  -d "secret_token=$TELEGRAM_WEBHOOK_SECRET"
```

## Tests

```sh
pytest
```

Every handler has happy-path, missing-required-field, and empty-memory cases. The classifier test uses canned JSON fixtures (`tests/fixtures/classifier_*.json`) injected via `FakeLLMClient`. Services are tested with the same fake client.

## What not to do

- Do not add a second LLM call inside any handler. If a handler needs extra extraction, fix the classifier prompt or enqueue an ARQ task.
- Do not edit an existing migration. New migration per schema change.
- Do not import one handler from another.
- Do not put business logic in `main.py`.
- Do not write `print()` for logging — use the `logging` module.
