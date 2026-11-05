# Prompt autopilot

Keeps the next 7 days of Olímpico prompts scheduled, each with a suggested Olímpico, so your only job is checking them.

## What it does

A GitHub Action (`.github/workflows/autopilot.yml`) runs twice a day, at about 9:00 am and 9:30 pm Eastern. Any day in the next week with fewer than 7 prompts gets new ones, built from Wikidata like the Studio's. They go **straight onto the schedule** with the Studio's top suggested Olímpico starred.

If you'd rather approve everything yourself, add a repository variable `AUTO_APPROVE` = `false` (Settings → Secrets and variables → Actions → Variables). The autopilot then saves drafts instead, and only schedules tomorrow's leftovers at night so the game never repeats.

### Keeping prompts fair

An answer counts as **well known** if its English Wikipedia page had at least 50,000 views over the past year (about 140 a day). A prompt is used only if enough of its answers are well known: 15 for a club's players, 8 for a national-team position, and 6–8 for most others. Prompts like "born in Lagos" fail this check and get skipped. Ideas that fail rest for 60 days before being retried.

### Keeping it varied

Each day aims for 2 fun prompts, 1 club, 1 national team, 1 two-club link, 1 of manager/award/trophy, plus 1 spare (usually not fun). A club or country rests 4 days before it appears again. Fun prompts of the same kind (birthdays, birthplaces, "club names with…", grounds, heights, jobs, family) rest 3 days. No prompt is ever used twice.

The ideas live in `catalog.mjs`. To add more, add a club, pair, country, award or fun idea there.

## Your part

Open the Studio → **Schedule**. Prompts you haven't looked at yet are marked *autopilot · not checked*.

- **Edit** opens a prompt. Change the Olímpico, rename answers ("Real Madrid Club de Fútbol" → "Real Madrid"), remove bad ones, then **Save changes**. That marks it checked.
- **Replace** (or *Remove from schedule* in the editor) drops a prompt for good. The next run fills the slot with a new one.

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
