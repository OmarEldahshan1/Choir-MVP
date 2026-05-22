# Choir Privacy Policy

**Last updated**: 2026-05-21

Choir ("the bot", "we", "us") is a coordination assistant that lives inside Telegram group chats. This policy explains what data Choir collects, why, who it's shared with, and how you can have it deleted. We've written it in plain English on purpose.

## TL;DR

- Choir stores your group's chat ID, the names of members who post, your group's chosen settings (city, organizer), and the bookings/polls/reminders/meetings the bot helps you organize.
- Choir sends the text of messages addressed to the bot to Anthropic so Claude can understand what you're asking for.
- **We do not sell your data, ever.**
- You can ask us to delete your group's data anytime by saying "@Choir reset" in your chat, by removing the bot from your group, or by emailing us.

## Data we collect

When you add Choir to a Telegram group and use it:

- **Group identity** — Telegram chat ID, the display name you give the group during onboarding, your city, your timezone, and the name of the person you designate as the organizer.
- **Member roster** — For each person who posts in the group, we store their Telegram user ID, first name, and @username (if they have one). We do not collect phone numbers, emails, profile photos, or any other Telegram profile data.
- **Message content** — The text of any message you @-mention the bot in (so Claude can understand your intent), and a short summary of your group's last 10 actions (so the bot has context). We do not store messages between members that aren't directed at the bot.
- **Group events** — Polls you create, plans you book, reminders you set, meetings where you take attendance, and the availability slots members tap when finding a meeting time.
- **Short-term conversational state** — A note of any in-progress action (e.g., "you asked for a poll but haven't given options yet") so the bot can complete it in your next message.

## Where the data lives and who else sees it

- **Supabase (PostgreSQL hosting)** — primary database, hosted in the United States. [Supabase's privacy policy](https://supabase.com/privacy).
- **Upstash (Redis hosting)** — short-lived queue for background tasks like sending reminders later. [Upstash's privacy policy](https://upstash.com/trust/privacy.pdf).
- **Anthropic** — receives the text of @-mentioned messages plus a summary of your group's recent activity, in order to classify intent and extract structured fields. Per Anthropic's commercial terms, your data is not used to train their models. [Anthropic's privacy policy](https://www.anthropic.com/legal/privacy).
- **Telegram** — the messaging platform itself. Telegram's own privacy policy covers messages between members; Choir only sees the messages Telegram delivers to its webhook. [Telegram's privacy policy](https://telegram.org/privacy).

We do not share, sell, rent, or otherwise transfer your data to any party not listed above.

## How long we keep it

Data persists as long as your group has the bot installed.

- If you **remove the bot from your group**, we stop receiving new messages, but existing data remains. To fully delete it, email us.
- If you say "**@bot reset**" in your group, we wipe your group's settings (name, city, organizer) and restart onboarding. Member roster, attendance, and event history are kept unless you ask us to delete those too.
- If you **email us to delete everything**, we delete your group's row and everything cascading from it (members, events, meetings, attendance records, availability responses) within 30 days.

## Your rights

You can:
- **Request a copy** of all data we have for your group
- **Request deletion** of all data we have for your group
- **Correct inaccurate information** — for most fields, you can do this directly in chat ("@bot our city is X", "@bot make Sarah president")

If you're in the EU, UK, or California, you have additional rights under GDPR / UK GDPR / CCPA respectively, including the right to data portability and the right to object to processing. We honor these rights for all users regardless of location.

Send requests to: **alidahshan1@gmail.com**

We'll respond within 30 days.

## Children

Choir is intended for university students and adults. We do not knowingly collect data from anyone under 13. If you believe a minor has used the bot, contact us and we'll delete their information.

## Security

- All connections between Choir, Supabase, Upstash, Telegram, and Anthropic use TLS encryption in transit.
- The database is encrypted at rest by Supabase.
- API credentials are stored as environment variables, not committed to source code.
- The Telegram webhook is protected by a secret token that only Telegram and Choir know.

No system is invincible. If there is ever a breach affecting your group's data, we will notify the group within 72 hours of discovery, per GDPR-style standards.

## Changes to this policy

If we change this policy, we'll post the new version at this URL and update the "Last updated" date at the top. Material changes (new third parties, new categories of data, new retention practices) will be announced in the bot itself.

## Contact

Questions, requests, or concerns: **alidahshan1@gmail.com**
