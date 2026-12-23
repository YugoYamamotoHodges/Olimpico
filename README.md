# Olímpico

**A daily soccer trivia game where the obvious answer loses.** Play it at **[playolimpico.com](https://playolimpico.com)**.

![Olímpico](og.png)

Every day everyone gets the same 7 soccer prompts, like *"Name a player who has played for both Chelsea and Arsenal since 1990"*, with 25 seconds each. Any correct answer counts, but rarer answers carry the ball further upfield:

| Tier | Points | Distance |
|---|---|---|
| Tap-In | 10 | +1.5 m |
| Through Ball | 30 | +4.5 m |
| Rabona | 60 | +9 m |
| Scorpion | 85 | +12.8 m |
| **Olímpico** | 100 | +15 m |

A perfect day is 105 m: a goal. Answers are revealed at full time, and there's a daily table, streaks and optional accounts.

Inspired by [Krillion](https://krillion.io). I built Olímpico for my college teammates in November 2026 and opened it to everyone a few days later. It grows by word of mouth.

## How it works

```mermaid
flowchart LR
  subgraph Sources
    WD[Wikidata] --- WP[Wikipedia]
    OF[openfootball] --- FU[Icon lists]
  end
  Sources --> RB[Weekly reference database<br/>cross-checked, multi-source]
  Sources --> AP
  RB --> AP[Prompt autopilot<br/>GitHub Actions, twice a day]
  CL[Claude API<br/>ideas, review, checks] --> AP
  AP --> DB[(Supabase<br/>prompts, plays, accounts)]
  ST[Prompt Studio<br/>review and edit] --> DB
  DB --> G[Game<br/>static site]
```

**The game** is one static page (`index.html`) with no framework: plain HTML, CSS and JavaScript, a pixel-art pitch, and Supabase for prompts, scores, the daily table and optional accounts. Answer matching handles accents, nicknames and surnames on their own.

**The prompt autopilot** (`automation/`) keeps the next 7 days scheduled with no manual work:

- **Building answer lists.** Each prompt idea is turned into a full answer list from Wikidata (SPARQL) and Wikipedia, limited to the 1990s onward and to about 300 answers, so it fits a 25-second round.
- **Fairness.** A prompt is used only if enough of its answers are genuinely well known, measured by a year of Wikipedia page views.
- **Variety.** Days are planned for a mix of prompt families, and a club or country rests for days before it can appear again.
- **Accuracy.** Answers are cross-checked between sources. The Olímpico (the one starred answer every player sees as the day's best) must be one that both sources agree on and that Claude is certain fits the prompt exactly.
- **AI on a budget.** Claude suggests ideas, reviews lists and checks the Olímpico, capped at $5 a month.

**Rarity** is a model, not a guess. Each answer's chance of being given is estimated from how many language Wikipedias cover it (long-term fame) and its English Wikipedia views (current fame). The weights were fitted by maximum likelihood to what real players actually answered and checked by leaving each prompt out in turn (`automation/calibrate.mjs`).

**The reference database** (`automation/refdb/`, Python + DuckDB) is rebuilt every Monday. It merges who played for which club and country from several sources, cleans the names, and records how many sources back each answer.

## A problem I fixed

In late November 2026 prompts stopped appearing and players started reporting errors. I traced it to two separate problems:

- **The autopilot was stuck.** One family of prompts sent Wikidata a query too slow to ever answer. Each run retried it for its whole 90 minutes, so nothing new was scheduled and GitHub's free monthly minutes ran out.
- **The game page locked up.** On days with a missing prompt, the page could only find 6 of the 7 it needs, which disabled the Start button for everyone.

The fix (PR #5) rewrote the slow query, made failing ideas rest for a few days instead of being retried, capped each run's time budget, and made the page fill any gap from earlier prompts. A full week's schedule now builds in about 25 minutes instead of timing out.

## Repo layout

| Path | What it is |
|---|---|
| `index.html` | The game |
| `studio-*.html`, `stats-*.html` | Admin pages: Prompt Studio (sign-in required) and play stats |
| `automation/` | Prompt autopilot (Node): `fill.mjs` runs it, `engine.mjs` builds answer lists, `catalog.mjs` holds the prompt ideas, `plan.mjs` plans each day |
| `automation/refdb/` | Weekly reference database (Python, DuckDB) |
| `automation/probes/` | One-off research and diagnostic scripts |
| `.github/workflows/` | Autopilot, reference database and probe runs |

**Keeping answers secret in a public repo.** Upcoming prompts and answers never go into this repo or its logs. Each run's full report and the reference database are kept in private storage, and the Actions logs show only counts.

## How it's built

I designed Olímpico and run it: the game design, the prompts, the rarity and accuracy rules, and choosing the Olímpico answers. Most of the code was written with AI assistance (Claude), which I direct, review and test against the live game.

## Tech

HTML, CSS, JavaScript · Node.js · Python, DuckDB · Supabase (Postgres, auth, storage) · GitHub Actions · Netlify (a Cloudflare Workers setup is ready in `wrangler.jsonc`) · Wikidata SPARQL, MediaWiki APIs · Claude API

---

© 2026 Yugo Yamamoto-Hodges. All rights reserved. The code is public to read. Please don't reuse it or the game without asking.
