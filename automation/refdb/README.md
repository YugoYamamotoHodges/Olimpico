# Olímpico reference database

A cleaned, multi-source list of who played for each club and national team the autopilot uses (`teams.json`).

```
pip install duckdb
python3 refdb/test_clean.py            # cleaning rules, offline
python3 refdb/build.py --out out       # all teams (about 30-40 min); --only Q9617,Q30 for a few
```

## Sources

| code | source | licence / terms | gives |
|---|---|---|---|
| wd | Wikidata | CC0 | every "member of sports team" statement, appearances, years |
| wp | English Wikipedia categories | CC BY-SA | "Arsenal F.C. players", "England men's international footballers" |
| tm | transfermarkt-datasets (GitHub, weekly) | repo marked CC0; data scraped from Transfermarkt, which doesn't license it | appearances from about 2012, transfers |
| of | openfootball | public domain | clubs in each top-5 league, each season since 2010–11 |
| icons | fifauteam.com per-edition Icon pages | robots.txt allows crawling; one page per edition, once a week | every Icon card, FIFA 18 to the current EA Sports FC (`icons.py`) |
| fd | football-data.org free tier | free; requires the line "Football data provided by the Football-Data.org API" on the site | current squads (only with `FOOTBALL_DATA_KEY`) |

Left out on purpose: fut.gg (terms forbid automated access), FBref / Sports Reference (terms forbid building sites or tools on scraped data), Transfermarkt's own site, WhoScored, Sofascore, FotMob.

People are matched across sources by id, not by name: Wikipedia titles → Wikidata items, Transfermarkt player ids → Wikidata's Transfermarkt id (P2446). A name match is used only as a last resort, within one team, when it's unique.

Icon names ("Z Zidane", "van der Sar") are matched to Wikipedia articles about footballers; among the articles that fit, the best-known footballer wins (by Wikidata sitelinks). A few ambiguous names are pinned in `icons.OVERRIDE`. Only each page's main table is read: the pages also list rumoured "Testing" Icons. Anything unmatched is logged, not guessed.

## Cleaning

- **Nulls**: records with no id, or no usable name, are dropped.
- **Duplicates**: the same person from several sources (or several Wikidata statements) is merged into one record; two spells at one club become one membership, appearances added up.
- **Errors**: women listed on men's teams and non-footballers backed by one source are dropped. Flagged (kept, not answer-ready): 0 appearances on Wikidata with no other source (usually academy-only), a Transfermarkt transfer with no game, start year after end year.
- **Conflicts**: a Transfermarkt id attached to two Wikidata items is logged and kept apart.

Every rule's count and examples go into `report.md` and the `clean_log` table.

## Output (`refdb.sqlite`)

`teams`, `people`, `memberships` (sources, number of sources, appearances per source, years, flags, answer_ready), `league_seasons`, `clean_log`, and a view `answers` = answer-ready memberships with names.
