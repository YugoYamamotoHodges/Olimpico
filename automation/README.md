# Prompt autopilot

Keeps the next 7 days of Olímpico prompts planned, so your only job is reviewing them and picking the Olímpicos.

## What it does

A GitHub Action (`.github/workflows/autopilot.yml`) runs twice a day:

- **~9:00 am Eastern:** every day in the next week that has fewer than 7 prompts gets new drafts. Each draft is built from Wikidata like the Studio's, and saved with a **planned day and slot**. Players never see drafts.
- **~9:30 pm Eastern:** the same, and then any of **tomorrow's** drafts you haven't approved go live, with the Studio's top suggested Olímpico starred. That way the game never falls back to repeating old prompts. To switch this off, add a repository variable `AUTO_APPROVE` = `false` (Settings → Secrets and variables → Actions → Variables).

### Keeping prompts fair

An answer counts as **well known** if its English Wikipedia page had at least 50,000 views over the past year (about 140 a day). A prompt is used only if enough of its answers are well known: 15 for a club's players, 8 for a national-team position, and 6–8 for most others. Prompts like "born in Lagos" fail this check and get skipped. Ideas that fail rest for 60 days before being retried.

### Keeping it varied

Each day aims for 2 fun prompts, 1 club, 1 national team, 1 two-club link, 1 of manager/award/trophy, plus 1 spare (usually not fun). A club or country rests 4 days before it appears again. Fun prompts of the same kind (birthdays, birthplaces, "club names with…", grounds, heights, jobs, family) rest 3 days. No prompt is ever used twice.

The ideas live in `catalog.mjs`. To add more, add a club, pair, country, award or fun idea there.

## Your part

1. Open the Studio → **Drafts**. The autopilot's drafts are grouped by day.
2. Open one, star 1–2 Olímpicos (the suggestions are a good start), and click **Approve & schedule**. It keeps its planned day, and the next draft opens automatically.
3. Don't like one? Click **Cut**. The next run plans a replacement.

## Setup (once)

The job needs your Supabase **secret key** to write drafts:

1. In Supabase, go to Project Settings → API Keys and copy the **secret** key (`sb_secret_…`). On older projects it's called the `service_role` key.
2. In GitHub, go to the repo → Settings → Secrets and variables → Actions → **New repository secret**. Name it `SUPABASE_SECRET_KEY` and paste the key.
3. Go to Actions → **Prompt autopilot** → **Run workflow** to fill the week now, instead of waiting for the morning run.

Keep that key out of the website and out of chats. It can change anything in the database.

## Running it yourself

```
cd automation && npm ci
DRY_RUN=1 DAYS_AHEAD=2 node fill.mjs     # builds and reports, saves nothing
npm test                                 # planner tests
```
