# Prompt autopilot

Keeps the next 7 days of Olímpico prompts scheduled, each with a suggested Olímpico, so your only job is checking them.

## What it does

A GitHub Action (`.github/workflows/autopilot.yml`) runs twice a day, at about 9:00 am and 9:30 pm Eastern. Any day in the next week with fewer than 7 prompts gets new ones, built from Wikidata like the Studio's. They go **straight onto the schedule** with the Studio's top suggested Olímpico starred.

If you'd rather approve everything yourself, add a repository variable `AUTO_APPROVE` = `false` (Settings → Secrets and variables → Actions → Variables). The autopilot then saves drafts instead, and only schedules tomorrow's leftovers at night so the game never repeats.

### Keeping prompts fair

An answer counts as **well known** if its English Wikipedia page had at least 50,000 views over the past year (about 140 a day). A prompt is used only if enough of its answers are well known: 15 for a club's players, 8 for a national-team position, and 6–8 for most others. Obscure ideas fail this check and get skipped. Birthdays, birthplaces, politicians, actors, cricketers and knights were retired as too obscure. Ideas that fail rest for 60 days before being retried.

### Checking answers against a second source

Club, two-club and national-team prompts are also checked against English Wikipedia's player categories ("Arsenal F.C. players", "England men's international footballers"):

- **On both**: confirmed.
- **Wikidata only**: still accepted as correct, but never picked as the Olímpico. The Studio outlines these in orange so you can check them.
- **Wikipedia only**: added, since Wikidata missed them.

The newer fun prompts come from Wikipedia lists (league categories, World Cup and Euro squad boxes, club season pages, goal lists), and every name must also be a footballer on Wikidata.

### Rarity

Tiers come from how likely a player is to think of each answer. That's estimated from two things: how many language Wikipedias cover the answer (long-term worldwide fame) and its English Wikipedia views over the past year (current buzz). The weights were fitted to what players actually answered from Nov 2 to 6. The old views-only rule put 40% of real answers in Scorpion or Olímpico; the fitted one puts about 10% there, as intended. People and things (clubs, countries, grounds) get their own weights. Tap-In is kept strict on top of that: an answer is a Tap-In only if it would still be in the top half when the favourite is assumed to get 12% of answers (real favourites get 12–37%). Anything else that would have been a Tap-In becomes a Through Ball. Rabona and Scorpion come straight from the fitted shares. The Studio's "Rarity spread" slider still stretches or flattens them per prompt.

To redo the tiers on prompts already scheduled (and take retired prompt types off the schedule), run **Prompt autopilot** with mode **maint**. Prompts already played never change.

### Keeping it varied

Each day aims for 2 fun prompts, 1 club, 1 national team, 1 two-club link, 1 of manager/award/trophy, plus 1 spare (usually not fun). A club or country rests 4 days before it appears again. Fun prompts of the same kind rest 3 days. The kinds are: two leagues, surname letters, FC Icons, World Cup squads, Euro and Copa squads, famous club seasons, "countries X scored against", college players, "club names with…", grounds, heights and family. No prompt is ever used twice.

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

## The football database as reference

`footballref.mjs` runs before every plan. It asks the football database (`footballdb/`, in its own private Supabase project, GitHub secret `FOOTBALL_DATABASE_URL`) for the autopilot's clubs and countries and writes the result over the weekly reference lists: who really played, in which years, how often, where on the pitch, in which leagues, and who managed whom. If the secret is missing or the database doesn't answer, the weekly lists are used as before. Only counts are printed.

* New prompts about clubs, pairs of clubs, national teams, leagues, letters, decades, games, goals and managers get their answers checked against it, and their Olímpico needs a record the database is sure of.
* `recheck.mjs` does the same for drafts made earlier, just before they get a day: who never played goes out, who is missing comes in. It makes no Claude calls and leaves reviewed prompts and bank prompts alone.
* Not covered yet: trophies and awards, squads of one season or tournament, goals against somebody, and the hand-made bank prompts.
