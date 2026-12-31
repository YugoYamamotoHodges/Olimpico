# The football database

One relational database of players, clubs, stadiums and managers, joined by ids. It is built by script from open data, so it can be rebuilt at any time and corrected by hand where a source is wrong.

## Build it on your own computer

You need [Python 3.10 or newer](https://www.python.org/downloads/) (on Windows, tick "Add python.exe to PATH"), about 8 GB of free disk and 8 GB of memory.

```
cd automation/footballdb
pip install -r requirements.txt
python run.py
```

It takes a few hours, most of it downloading. Stop it whenever you like and run the same command again: it carries on where it was. The result is `football-data/football.db`. To look inside, open it with [DB Browser for SQLite](https://sqlitebrowser.org/).

| command | what it does |
|---|---|
| `python run.py --fresh` | a new edition with the newest data (Wikipedia publishes a copy on the 1st and 20th of each month) |
| `python run.py --from build` | rebuild after editing `corrections.csv` (about 10 minutes) |
| `python check_prompts.py football-data/football.db prompts.json` | compare the database with prompts already played |
| `python load_postgres.py football-data/football.db` | copy it into Supabase, in a schema the public site can't read |
| `python -m pytest -q` | the tests for the reading and comparing rules |

**The database, `prompts.json` and anything `check_prompts.py` prints contain answers. Never put them in this repository.** `football-data/` is in `.gitignore`.

## The tables

`schema.sql` holds every table with a comment on every column that needs one.

```
countries ─┬─ teams ──┬── team_stadiums ── stadiums ── stadium_names
           │          ├── team_seasons (league per season) ── competitions
           │          └── team_names
           ├─ players ─┬─ player_teams    one row per player and team: THE table for "played for"
           │           ├─ player_spells   his career in order, loans included
           │           ├─ player_seasons  season by season: matches, goals, assists, minutes
           │           ├─ player_leagues  which leagues he played in
           │           ├─ player_shirt_numbers, player_positions, player_nationalities, player_names
           │           ├─ player_youth_spells   academies and colleges, kept apart on purpose
           │           └─ tournament_squads     World Cups, Euros, Copa América …
           └─ managers ─┬─ manager_spells  head coaches only (managers.player_id links to players)
                        └─ staff_spells    assistants, youth coaches, directors
data_issues   every disagreement between sources, and which side was taken
corrections   what was put right by hand
```

**Ids** are Wikidata numbers: Lionel Messi is Q615, so his `player_id` is 615. Things that Wikidata doesn't have get a number above 10,000,000,000. An id never changes once given: each build looks at the one before.

**Ready-made views**: `player_cards` (a career on one line), `team_players`, `team_managers`, `stadium_teams`, `season_squads`.

```sql
-- everyone who played for both Arsenal and Chelsea
SELECT player FROM team_players WHERE team = 'Arsenal' AND has_played IS NOT FALSE
INTERSECT
SELECT player FROM team_players WHERE team = 'Chelsea' AND has_played IS NOT FALSE;
```

### Columns that say how sure we are

| column | meaning |
|---|---|
| `sources` | one letter per source that says so: W infobox, S statistics table, C category, L list or squad page, D Wikidata, T Transfermarkt copy, H corrected by hand |
| `confirmed` | true when two independent records agree. An Olímpico answer should have this |
| `has_played` | true: at least one match. False: in the squad but never on the pitch. Empty: no source says |
| `player_leagues.certain` | false when his club was in that league for only part of his time there and no table shows when he played |

## Where the data comes from

| source | licence | used for |
|---|---|---|
| [English Wikipedia](https://dumps.wikimedia.org), the official full copy | CC BY-SA 4.0 | careers, appearances, caps, squads, shirt numbers, stadiums, managers |
| [Wikidata](https://www.wikidata.org) | CC0 | ids, dates, a second record of every spell |
| [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) | CC0 | assists, minutes, cup matches and shirt numbers since 2012 |
| [reep](https://github.com/withqwerty/reep) | CC0 | which Transfermarkt number is which Wikidata number |

Sites whose terms forbid copying (FBref, Transfermarkt itself, Sofascore, FotMob) are not touched.

## How the sources are compared

* A club goes in when Wikipedia's career box or statistics table lists it, or a match record has him playing for it. A club that only Wikidata or a category names needs a second record; otherwise it is written to `data_issues`.
* Youth, reserve, guest, trial and wartime football never count as playing for the club.
* Numbers come from the career box. When others disagree, the figure two sources share wins, and the clash is logged.
* A manager counts as head coach only if the club's own list of managers doesn't say otherwise.
* A bare club name without a link ("Everton" on a Chilean's page) is only taken for the famous club when it fits the rest of his career.

## Correct something by hand

Add a line to `corrections.csv` (the top of `adjust.py` shows the format) and run `python run.py --from build`. Corrections win over every source and are applied again on every rebuild; one that no longer fits is reported, not guessed.

## The files

| step | files |
|---|---|
| 1 download | `get_dump.py` |
| 2 read the pages | `read_pages.py`, `pages.py` (career boxes, clubs, grounds), `tables.py` (season tables), `squads.py`, `lists.py`, `wikitext.py`, `templates.py`, `names.py` |
| 3 match records | `read_transfermarkt.py` |
| 4 Wikidata | `list_ids.py`, `get_wikidata.py` |
| 5 compare and write | `build.py`, `context.py` (who is who), `teams.py`, `titles.py`, `people.py` (the rules for players), `coaches.py` (the rules for managers), `adjust.py`, `db.py`, `schema.sql` |
