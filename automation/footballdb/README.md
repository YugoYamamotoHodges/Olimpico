# The football database

One relational database of players, clubs, stadiums and managers, joined by ids. It is built by script from open data, so it can be rebuilt at any time and corrected by hand where a source is wrong.

## Build it on your own computer

You need [Python](https://www.python.org/downloads/) 3.11 or newer, about 8 GB of free disk and 8 GB of memory. On Windows that page offers the Python install manager: install it and open a new Command Prompt, then the lines below work.

```
cd automation/footballdb
python -m pip install -r requirements.txt
python run.py
```

If you already have a finished `football.db`, put it in a folder `football-data/` here first: the new edition then keeps every id.

It takes a few hours, most of it downloading. Stop it whenever you like and run the same command again: it carries on where it was. The result is `football-data/football.db`. To look inside, open it with [DB Browser for SQLite](https://sqlitebrowser.org/).

| command | what it does |
|---|---|
| `python run.py --fresh` | a new edition with the newest data (Wikipedia publishes a copy on the 1st and 20th of each month) |
| `python run.py --from build` | rebuild after editing `corrections.csv` (about 10 minutes) |
| `python check_prompts.py football-data/football.db prompts.json` | compare the database with prompts already played |
| `python load_postgres.py football-data/football.db` | copy it into Supabase, in a schema the public site can't read (about 830 MB) |
| `python load_postgres.py football-data/football.db --small` | the same in about 450 MB, for a free Supabase project. Give that project an organization of its own: the 500 MB of the free plan [count for a whole organization](https://supabase.com/docs/guides/platform/billing-on-supabase), and when they are passed every project in it can be restricted. Every list of players, managers, first teams, countries and stadiums stays complete, and so do the university teams. Left out: each season and each stay on its own, youth and second teams, leagues below the fourth level, assistants and the log of disagreements. From the second time on add `--drop-old`: two editions don't fit on a free project's [2 GB disk](https://supabase.com/docs/guides/platform/database-size). Supabase [pauses](https://supabase.com/kb/faqs/platform/free-project-pausing) a free project that gets too little use over a week, so `.github/workflows/football-db-awake.yml` asks it something four times a day; it needs the address as the secret `FOOTBALL_DATABASE_URL` |
| `python -m pytest -q` | the tests for the reading and comparing rules |

**The database, `prompts.json` and anything `check_prompts.py` prints contain answers. Never put them in this repository.** `football-data/` is in `.gitignore`.

## The tables

`schema.sql` holds every table with a comment on every column that needs one.

```
countries ─┬─ teams ──┬── team_stadiums ── stadiums ── stadium_names
           │          ├── team_seasons (league, final place and ground per season) ── competitions ── competition_levels
           │          └── team_names
           ├─ players ─┬─ player_teams    one row per player and team: THE table for "played for"
           │           ├─ player_spells   his career in order, loans included
           │           ├─ player_seasons  season by season: matches, goals, assists, minutes
           │           ├─ player_leagues  which leagues he played in
           │           ├─ player_shirt_numbers, player_positions, player_nationalities, player_names
           │           ├─ player_youth_spells   academies, kept apart on purpose, and universities (is_college)
           │           └─ tournament_squads     World Cups, Euros, Copa América …
           └─ managers ─┬─ manager_spells  head coaches only (managers.player_id links to players)
                        └─ staff_spells    assistants, youth coaches, directors
data_issues   every disagreement between sources, and which side was taken
corrections   what was put right by hand
```

**Ids** are Wikidata numbers: Lionel Messi is Q615, so his `player_id` is 615. Things that Wikidata doesn't have get a number above 1,000,000,000. An id never changes once given: each build looks at the one before.

**Old and new clubs**: many clubs folded and began again under the same name, and each has its own row, because their players, dates and grounds differ (AC Cesena until 2018, Cesena FC since). `teams.lineage_id` joins them: a question about Cesena should take every team with the same `lineage_id`.

**Countries** are football nations: England and Scotland are two, and a country that is gone (Yugoslavia, the Soviet Union) has its own row with `is_former` and a `successor_id`. A player's `nationality_id`, `birth_country_id` and a club's country are today's wherever a source names one: Oleg Blokhin won 112 caps for the Soviet Union (`national_team_id`) and is Ukrainian. `player_nationalities` lists every country he can be linked to.

**Leagues**: `competitions.kind` keeps men's leagues apart from Brazil's state championships, cups, youth and reserve leagues (women's, futsal and indoor leagues are left out). A league can change level: England's First Division was the top one until 1991–92 and the second one from 1992–93. `competition_levels` has the years and `player_leagues.level` the level at the time he played, so "played in the English top flight" is `country_id` of England, `kind = 'league'` and `level = 1`.

**Towns**: `teams.city` is the town a club is known by; `teams.metro_city` is the big city around it when that is another one (Anderlecht in Brussels). "Clubs from Brussels" are those where either is Brussels. Stadiums have the same two columns.

**Ready-made views**: `player_cards` (a career on one line), `team_players`, `team_managers`, `stadium_teams`, `season_squads`.

```sql
-- everyone who played for Cesena, before and after the restart
SELECT DISTINCT p.known_as FROM players p JOIN player_teams x USING (player_id) JOIN teams t USING (team_id)
WHERE t.lineage_id = (SELECT lineage_id FROM teams WHERE wikipedia_title = 'Cesena FC') AND x.has_played IS NOT FALSE;

-- everyone who surely played in the Scottish top flight in the 1990s, whatever the league was called
SELECT DISTINCT p.known_as FROM players p JOIN player_leagues x USING (player_id) JOIN competitions c ON c.competition_id = x.league_id JOIN countries n ON n.country_id = c.country_id
WHERE n.name = 'Scotland' AND c.kind = 'league' AND x.level = 1 AND x.certain AND x.first_season < 2000 AND x.last_season >= 1990;

-- every ground that was the home of a Premier League club
SELECT DISTINCT s.name FROM team_seasons x JOIN stadiums s USING (stadium_id) JOIN competitions c ON c.competition_id = x.league_id WHERE c.wikipedia_title = 'Premier League';

-- everyone who played for both Arsenal and Chelsea. Ask by id: there are four clubs called Arsenal, and two players called Glen Johnson
SELECT team_id, name, city, languages FROM teams WHERE name IN ('Arsenal', 'Chelsea') ORDER BY languages DESC;
SELECT player_id, player FROM team_players WHERE team_id = 9617 AND has_played IS NOT FALSE
INTERSECT
SELECT player_id, player FROM team_players WHERE team_id = 9616 AND has_played IS NOT FALSE;
```

### Columns that say how sure we are

| column | meaning |
|---|---|
| `sources` | one letter per source that says so: W infobox, S statistics table, C category, L list or squad page, D Wikidata, T Transfermarkt copy, H corrected by hand |
| `confirmed` | true when two independent records agree |
| `has_played` | true: at least one match. False: in the squad but never on the pitch. Empty: no source says |
| `stadiums.wikipedia_title` | empty when only the club's page names the ground: its name, town and capacity are known, nothing else |
| `player_leagues.sources` | S and T: a row of his own for that season. W: his years at a club that was in that league. C: Wikipedia lists him among the league's players |
| `team_seasons.stadium_id` | the ground of that season, from the league's list of teams, the club's season page or the match records. `team_stadiums.from_year` and `to_year` are empty when nobody says when a club came or left |
| `player_leagues.certain` | false when his club was in that league for only part of his time there and no table shows when he played |

An Olímpico answer should have all three: `confirmed`, `has_played` true, and a source that lists matches (S, L or T in `sources`). Look him up on one more site before it goes live. Everybody else in the list is good enough to accept.

## Where the data comes from

| source | licence | used for |
|---|---|---|
| [English Wikipedia](https://dumps.wikimedia.org), the official full copy | CC BY-SA 4.0 | careers, appearances, caps, squads, shirt numbers, stadiums, managers |
| [Wikidata](https://www.wikidata.org) | CC0 | ids, dates, a second record of every spell, and players who have no English Wikipedia page |
| [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) | CC0 | assists, minutes, cup matches and shirt numbers since 2012 |
| [reep](https://github.com/withqwerty/reep) | CC0 | which Transfermarkt number is which Wikidata number |

Sites whose terms forbid copying (FBref, Transfermarkt itself, Sofascore, FotMob) are not touched.

## How the sources are compared

* A club goes in when Wikipedia's career box or statistics table lists it, or a match record has him playing for it. A club that only Wikidata or a category names needs a second record; otherwise it is written to `data_issues`. A club's own list of players ("List of Sydney FC players") counts when it gives him matches and the years fit the rest of his career.
* Youth, reserve, guest, trial, wartime and indoor football never count as playing for the club.
* About one player in six has no page in the English Wikipedia. They come from the match records (since 2012), from Wikidata (men with at least one match for a club or country that has pages in six languages or more) and from the clubs' own lists of players ("List of Bury F.C. players (1–24 appearances)"). Their `players.wikipedia_title` is empty and most of their rows are not `confirmed`: good enough to accept as an answer, not to choose as an Olímpico.
* Two entries for one man become one when they were born on the same day, were at the same club and their names are only spelt differently ("Timur Nikolayev" and "Timur Nikolaev", "Nikos" and "Nikolaos", "Shin Kwang-hoon" and "Kwang-hoon Shin"), or when the full name and the club are the same and the birth dates differ by a slip. Twins stay two: their first names differ.
* Managers without a page come from the match records and from the clubs' own lists of managers. Where a list gives only a surname and no link ("Viviani"), nobody can tell who it is, and he is left out.
* A link that leads to the wrong club is put right when the years rule it out (a spell in 2005 can't be at a club founded in 2018), or when the page's own category and Wikidata agree on another club.
* A link can also lead to a club of the same name in another country: "Liverpool" on the page of a Uruguayan, "Independiente" on that of a Panamanian. The club of the other country is taken when the match records or the league in his statistics table say so, or when the page's category or Wikidata names it and his passport and other clubs fit it better. Each of these moves is in `data_issues`.
* A row of his statistics table that names a league his club wasn't in is about the second team: "Bayern Munich, Regionalliga" is Bayern Munich II. Which league a club was in comes from the tables on about 17,500 pages such as "1965–66 La Liga", from all its players' tables, its season pages and the match records together. A man on loan plays for the first team: there the league is the slip. Someone whose rows are all of that kind never played for the first team.
* Futsal and beach soccer teams of big clubs are not the club: Madjer never played for AS Roma, only for its beach soccer team. Where the first sentence of a page calls him a player of that game, a club counts only when a season table, a category, a list or a match record has him there too.
* Ages have to be possible: nobody is at a first team at ten, and the "Dante" who managed Sport Recife in 1956 isn't the defender born in 1983. Such years and jobs go, unless his own page says so.
* A category such as "FC St. Pauli II players" or "Celtic F.C. wartime guest players" says nothing about the first team.
* The league of a row also tells which club of a name is meant: "Mérida" in the La Liga of 1997 is CP Mérida, who stand in that table, not today's Mérida UD. The row moves when the linked club didn't exist then, when the name isn't one of its own, or when another source names the other club too.
* Which leagues a man played in: his own season rows say it. Without them his years at a club are laid over the club's leagues, and Wikipedia's lists ("La Liga players") say whether he did play in a season that is only half his.
* The Transfermarkt copy sometimes files a player under the opponent of the day. Where its list of appearances and its line-up of the same match differ, the line-up decides.
* The Transfermarkt copy files leagues that run from January to December (MLS, Brazil, Argentina, Norway, Sweden, Japan, Russia until 2011) and a few cups a year early. The date of the match decides the season.
* A list headed "Out on loan", "Transfers out" or "Left during the season" doesn't make someone part of that season's squad. He needs a match or a second list.
* `players.position_detail` gives the exact positions, each under one of 30 names (Centre-back, Left-back, Right-back, Full-back, Left winger, Striker and so on), although the sources write them in some 3,900 ways. They come from his page, else from Transfermarkt, else from Wikidata. It is empty when none of them says more than defender, midfielder or forward. Before the war a Centre half played in midfield.
* A goalkeeper who was also an outfield player is rare. A second position across that line needs his own page or two sources (`player_positions.sources`). `rank` 1 is his main position. One that only Wikidata gives (`D`) is good enough to accept, never for an Olímpico.
* Goals that a goalkeeper let in are not goals he scored. Some pages and Wikidata write them in the same column, and some statistics tables count clean sheets there. Those figures stay empty; real scorers such as José Luis Chilavert keep theirs.
* Jokes get written into Wikipedia: a few men had Real Madrid or Barcelona in their career box and nowhere else. A famous club that only the box names since 1960, and no other line of the page and no other source, is left out. So is a club whose own list names all its players but not him, and one whose line-ups since 2012 never had him. Each one is in `data_issues`.
* The same goes for national teams. When a country's list of internationals is complete for those years and he isn't in it, one source alone doesn't make him an international: it was nearly always the youth, student or Olympic team. Somebody who was called up but never played stays in, with `has_played` false. The Ukrainian side at the Spartakiads of 1956, 1979 and 1983 is not the national team, which began in 1992.
* Figures nobody can have (150 caps in three years, 99 matches and 99 goals at seven clubs) are dropped before the sources are compared.
* Many pages add up caps for Yugoslavia, Serbia and Montenegro and Serbia in one line. They are three teams here, told apart by the table of caps by year. `players.caps` is the total for a country and the one it took over from (Ulf Kirsten: 49 for East Germany and 51 for Germany make 100), as FIFA counts it. Where FIFA's list of men with 100 caps is ahead of his own page, its figure stands.
* A nationality comes from the national team, Wikidata, Transfermarkt or a category such as "English men's footballers", never from a club's category.
* A university or college team is kept in `player_youth_spells` with `is_college`, also when his page lists it among his youth clubs or only a category ("UCLA Bruins men's soccer players") names it. This goes for every country: for "US college soccer" ask for teams in the United States. Smaller colleges have no page, and then only the name is known.
* The birth date is the one most sources give: the career box, Wikidata, Transfermarkt, the page title and the page's own "1972 births" category each have a vote.
* The birth country is today's country of the town: Split is in Croatia, also for someone born there under Austria-Hungary. Where his page names only the town, or an empire that is gone, the other people born in that town decide. In the United States the state is added in the same way ("Brooklyn" becomes "Brooklyn, New York"), and "NJ" is written in full.
* `team_names` holds nicknames in their own language and in English, as the club's page gives them: "Les Lions Indomptables" and "The Indomitable Lions".
* Numbers come from the career box. When others disagree, the figure two sources share wins, and the clash is logged.
* The career box counts league matches only. Totals for all competitions (`all_appearances`) come from his season table, the match records, the club's own list of players or its page of records ("FC Porto records and statistics"). Each list is first compared with players whose figures are known, to learn whether it counts all matches or the league alone. A league's list of all-time top scorers fills league figures that nothing else gives. A table whose cup columns are blank gives no total. League and cups are added up: where the total of one season doesn't fit and nearly all others in that table do, it is a slip or out of date, and the sum takes its place.
* One figure that stands for several seasons ("49 matches, 2004–07") is not split: those seasons stay empty. A Brazilian state championship is not the league, though it counts in the total.
* `team_seasons.league_position` is the place in the league's final table, with the play-off rounds that go on from it. It stays empty for a season of two halves (Apertura and Clausura) and for one that is still going on. First in the table is not always champion: some leagues settle that in a play-off.
* `teams.league_id` is the league a club plays in now, empty for a club that has gone. Where the list of this season's clubs is complete, the list decides, not the box of a page nobody has changed for years ("Orduspor, Süper Lig").
* When a club stands in two tables of one season, the lower one is its second team's: the links for "St. Pauli II" often lead to FC St. Pauli.
* The shirt number in a career box belongs to the season in which he was last at the club, which for an old page isn't this one.
* A manager counts as head coach only if the club's own list of managers doesn't say otherwise. The match records have the last word: someone they name as the man in charge for three matches or more goes in, an assistant for eight or more. The same years at two clubs that share a name or a history are one job, at the club his own page names. He is either still there or has a last day, never both, and when a club has had another one since, he isn't there any more, whatever an old page says.
* A season is never put in a league before that league was founded or after it ended: a link to the Scottish Premier League (1998–2013) on a season of 1985 means the Premier Division. Words without a link ("First Division") mean what they meant on other pages of that country in those years. When neither helps, it is the league his club was in that year, if the level fits.
* A league of the same name abroad ("Ligue 1" of an Algerian club, linked to the French one) gives way to the league at home.
* Whether a side is a club, a second team, a youth team or a selection comes from its page, its categories and Wikidata together. A real club can be called an academy (Puskás Akadémia) and a second team can have a name of its own (Castilla), so the name alone never decides.
* Career dates run from the first to the last club. Beach soccer and university football don't count.
* Assists and minutes only exist from 2012–13 on, for the leagues in the Transfermarkt copy. Where nobody says, the field is empty: empty never means nought.
* A bare club name without a link ("Everton" on a Chilean's page) is only taken for the famous club when it fits the rest of his career. A name hardly anybody links ("Büki TK") means the one club of his countries that is called just that, if it existed that year. Otherwise the club stays a name of its own: a team without a `wikipedia_title` and with an id above 1,000,000,000.

## Correct something by hand

Add a line to `corrections.csv` (the top of `adjust.py` shows the format) and run `python run.py --from build`. Corrections win over every source and are applied again on every rebuild; one that no longer fits is reported, not guessed.

## The files

| step | files |
|---|---|
| 1 download | `get_dump.py` |
| 2 read the pages | `read_pages.py`, `pages.py` (career boxes, clubs, grounds), `tables.py` (season tables), `standings.py` (league tables), `squads.py`, `lists.py`, `wikitext.py`, `templates.py`, `names.py` |
| 3 match records | `read_transfermarkt.py` |
| 4 Wikidata | `list_ids.py`, `get_wikidata.py` |
| 5 compare and write | `build.py`, `context.py` (who is who), `teams.py`, `titles.py`, `people.py` (the rules for players), `totals.py` (figures from lists, records pages and top scorers), `coaches.py` (the rules for managers), `leagues.py` (the rules for leagues), `adjust.py`, `db.py`, `schema.sql` |
