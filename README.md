# Choir

Choir is a coordination assistant that lives inside a group chat. Mention it in a Telegram group and it runs polls, books plans with calendar invites, sets reminders, takes attendance and finds a meeting time that works for everyone.

<!-- Add a screenshot of Choir working in a group chat here, e.g. ![Choir in a Telegram group](docs/screenshot.png) -->

**Built with:** Python, FastAPI, ARQ worker queue, Redis, PostgreSQL with SQLAlchemy and Alembic, the Anthropic API, and a pytest test suite.

**Design:** platform logic is separated from the messaging layer, so Discord, GroupMe and WhatsApp can be added without rewriting the core. It runs on Telegram today.

## The mental model: brain vs. mouth & ears

Two kinds of code in this project:

- **The brain** (`app/core/`) — what Choir *thinks*, decides, and remembers. Same on every chat app. ("This message is a poll request." "Extract the question and options." "Save this to memory.")
- **The mouth & ears** (`app/channels/`) — how Choir *hears* messages from a specific app and how it *talks back*. Telegram, Discord, and GroupMe each speak a different "language" — these files translate.

When we add Discord, we build a new mouth & ears in `app/channels/discord/`. The brain stays untouched.

## File map

```
app/
  main.py                          FastAPI entry. Today MIXED: brain dispatch + Telegram I/O.
                                   Telegram bits move to channels/telegram/ when a 2nd channel arrives.

  ─── core/  THE BRAIN  (platform-agnostic) ──────────────────────
  core/
    types.py                       Vocabulary: Intent, ParsedMessage, Response, GroupMemory.
    config.py                      Reads .env settings.
    classifier.py                  The one Claude call per user message — figures out intent.
    dispatcher.py                  Routes the user's intent to the right handler.
    date_format.py                 Date/time formatting (Windows + POSIX safe).
    calendar_file.py               Builds .ics calendar files (for booking confirmations).
    rate_limit.py                  Redis-backed per-key rate limiter. Caps Anthropic spend per group.
    prompts/
      system.md                    System prompt sent to Claude for classification.
    handlers/                      One file per intent. Same signature, same return shape.
      base.py                      Defines the handler shape (Protocol).
      poll.py                      "Make a poll"
      booking.py                   "Let's book / let's plan dinner Friday" (sends an .ics file)
      reminder.py                  "Remind us at 3pm to leave" (snooze/done buttons when it fires)
      activity.py                  "Find us something to do"
      availability.py              Quick free/busy poll (legacy; prefer find_time)
      plan_recall.py               "What's the plan / what did we decide?"
      member_list.py               "Show the roster" — lists everyone Choir's tracked
      member_role.py               "Make Sarah president" — assign or clear someone's role
      attendance.py                "Take attendance" (start) + "Show attendance" (report+CSV export)
      find_time.py                 THE wedge — When2Meet-style 7-day × 3-slot grid for finding meeting times
      update_settings.py           Self-service reset: "our city is Chicago" / "reset" — fix onboarding mistakes
    onboarding/
      flow.py                      3-question intro when bot joins a new group.
      states.py                    States of that flow.
    memory/
      store.py                     Loads/saves group memory (city, organizer, recent events, pending action).
      roster.py                    Member roster: upsert (auto-track), list, find-by-name, set_role.
    services/                      Claude-backed adapters. Take an LLM client, return data.
      places.py                    "Find places" guesses.
      weather.py                   "Typical weather for city + date" guesses.
      timezone.py                  "IANA timezone for this city" lookup.
      validator.py                 Sanity-checks onboarding input (catches "@bot make a poll" as a city).

  ─── channels/  MOUTH & EARS  (one folder per platform) ─────────
  channels/
    base.py                        Channel Protocol — what every platform must implement.
                                   Read this first if you want to know what adding Discord involves.
    telegram/
      parser.py                    Parses incoming Telegram updates into ParsedMessage.
    (discord/, groupme/, whatsapp/  — planned)

  ─── db/  DATABASE  (platform-agnostic) ──────────────────────────
  db/
    models.py                      SQLAlchemy tables: Group, Member, Event, Meeting, AttendanceRecord,
                                   AvailabilityRequest, AvailabilityResponse.
    session.py                     Connection setup.
    migrations/                    Versioned schema changes (Alembic). One file per change.
                                   001=init, 002=pending_action, 003=member_roster,
                                   004=attendance, 005=find_time

  ─── worker/  BACKGROUND JOBS  (MIXED today) ────────────────────
  worker/
    settings.py                    ARQ worker startup — creates Telegram Bot + LLM-backed services.
    tasks.py                       Background jobs: send_reminder, check_weather, find_places,
                                   derive_timezone, check_group_silence (cron).

tests/                             Test suite (pytest). All fakes — no real Telegram, DB, or Claude.
logs/                              Runtime logs from uvicorn, arq, ngrok.

.env                               Secrets and config (not committed).
alembic.ini                        Migration tool config.
pyproject.toml                     Python package + dependencies.
Choir.md                           Project rules and engineering principles.
README.md                          This file.
```

## "Where do I change X?"

| Goal | File(s) |
|---|---|
| Change what Claude extracts from a message | `app/core/prompts/system.md` |
| Add a new intent (e.g., "show attendance") | `app/core/types.py` (extend `Intent`) + new file in `app/core/handlers/` + case in `app/core/dispatcher.py` |
| Tweak a handler's reply | The matching file in `app/core/handlers/` |
| Add a new background job | `app/worker/tasks.py` + register in `app/worker/settings.py` (`functions` list) |
| Add a new database column | New file in `app/db/migrations/versions/` + update `app/db/models.py` |
| Change onboarding questions | `app/core/onboarding/flow.py` |
| Tweak roster behavior | `app/core/memory/roster.py` (auto-track + lookup) |
| Tweak attendance message format | `app/core/handlers/attendance.py` + `_refresh_attendance_message` in `app/main.py` |
| Change find-time slot definitions (AM/PM/EVE) | `app/core/handlers/find_time.py` (`SLOT_LABELS`) + `app/main.py` (same constants) |
| Add Discord support | Create `app/channels/discord/`, implement the methods in `app/channels/base.py` |
| Add GroupMe support | Create `app/channels/groupme/`, implement the methods in `app/channels/base.py` |

## Running it

See `Choir.md` for setup and run commands. Quick version:

```sh
# Start services (already running as background processes):
.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
.venv\Scripts\arq.exe app.worker.settings.WorkerSettings
ngrok http --domain=cedar-sister-trifocals.ngrok-free.dev 8000

# Run tests:
.venv\Scripts\python.exe -m pytest -q

# Check health:
curl http://localhost:8000/healthz
```

## Architecture rules (also in Choir.md)

1. **One Claude call per user message** — only the classifier. Handlers don't call Claude.
2. **Heavy work goes to the worker** — webhooks should be fast. Anything slow gets enqueued via ARQ.
3. **New schema change = new migration file.** Never edit an existing one.
4. **Handlers never call platform SDKs directly.** They return a `Response`; the channel adapter sends it. (Today this rule is bent in `main.py` for Telegram — will be enforced when we add a second platform.)
5. **Tests don't touch real services** — no real DB, no real Telegram, no real Claude.

## Current feature set

What Choir does today:
- **Polls** — `/poll` or "@bot poll for dinner: pizza, sushi, tacos"
- **Plans** — "@bot let's do dinner at Tartine Friday 8pm" (sends an .ics calendar file)
- **Reminders** — "@bot remind us in 2 minutes" (with snooze/done buttons when they fire)
- **Activity search** — "@bot find us something to do" (Claude-guessed)
- **Plan recall** — "@bot what's the plan"
- **Roster** — auto-tracks every member who speaks; `/members` to view; "@bot make Sarah president" to assign roles
- **Attendance** — `/attendance` posts a take-roll message with Here/Out/Close buttons; `/attended` shows recent stats + CSV export
- **Find-a-time** — `/findtime` posts a 7-day × 3-slot grid; members tap their free slots; Show overlap reveals the best times
- **Self-service settings** — "our city is actually Chicago", "set our name to The Crew", "reset" — users can fix mistakes without re-adding the bot
- **Input validation** — onboarding asks Claude to sanity-check city answers (catches "@bot make a poll" as a city)
- **Rate limiting** — per-group cap on classifier calls (default 10/min) to keep Anthropic bills bounded

## What's next on the roadmap

Short-term:
- Per-member DMs for richer availability (requires each member to /start the bot first)
- Google Calendar read/write integration (real moat)
- Web dashboard for exec boards (attendance graphs, member directory, monetization unlock)

Adding platforms (in priority order):
- Discord (richest API, tech-club friendly)
- GroupMe (broadest US college reach)
- WhatsApp (international student orgs)

Discussed but not on the near-term roadmap:
- Voice / image message understanding (Claude multimodal)
- iMessage gateway (via Sendblue-style Mac mini relays — expensive, fragile, "Pro tier" later)
- Recurring reminders (weekly meeting RRULE handling)
