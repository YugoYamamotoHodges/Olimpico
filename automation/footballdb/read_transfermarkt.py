"""Step 3: boil the open Transfermarkt copy (2012 onward) down to one row per player, club and season.

usage: python read_transfermarkt.py transfermarkt-datasets.duckdb OUT.sqlite
Source: github.com/dcaribou/transfermarkt-datasets (CC0). It is read as a published data set; Transfermarkt's own site is not touched.
It adds what Wikipedia rarely has: assists, minutes, cup and European matches, shirt numbers, preferred foot, and who was in charge for each match.
"""
import os
import sqlite3
import sys

import duckdb

from titles import CALENDAR

# The copy sometimes files a player under the other side of a match: 329 appearances (mostly 2018-19: Eddie Nketiah "for" Bournemouth), and 370 whole benches or line-ups that were put
# on the home side because the home side had none (all of Benfica's substitutes "for" B-SAD on 2021-11-27). SIDES works out the right club for every player in every match: table seen.
# The copy gives every match a season, and three kinds of them are wrong: leagues that run from January to December stand one year early (the MLS of 2025 is "2024", so Rodrigo De Paul
# was in Inter Miami's squad a year before he came), the EFL Cup of 2023–24 is under 2022, and the Club World Cup of June 2025 belongs to the season that had just ended. The date decides.
SEASONS = [
    f"""CREATE TEMP TABLE played AS SELECT * REPLACE (CAST(CASE WHEN competition_id IN {CALENDAR} THEN year(date)
          WHEN competition_id IN ('CGB', 'UKRS') THEN CASE WHEN month(date) >= 7 THEN year(date) ELSE year(date) - 1 END
          WHEN competition_id = 'KLUB' THEN CASE WHEN month(date) >= 8 THEN year(date) ELSE year(date) - 1 END ELSE CAST(season AS INTEGER) END AS VARCHAR) AS season) FROM games""",
    f"CREATE TEMP TABLE calendar AS SELECT DISTINCT home_club_id AS club_id FROM games WHERE competition_id IN {CALENDAR}",
]
_OTHER = "CASE WHEN w.club_id = g.home_club_id THEN g.away_club_id ELSE g.home_club_id END"
_RIVAL = f"CASE WHEN count(DISTINCT {_OTHER}) = 1 THEN any_value({_OTHER}) END AS rival"        # the opponent, when all these matches were against one club: people.other_side() needs it
_SEASON = "CASE WHEN g.competition_id = 'KLUB' AND w.club_id IN (SELECT club_id FROM calendar) THEN CAST(year(g.date) AS VARCHAR) ELSE g.season END"
SIDES = [
    # what the two records of a match say: the list of appearances (ac) and the line-up (lc)
    """CREATE TEMP TABLE rec AS SELECT coalesce(a.game_id, l.game_id) AS game_id, coalesce(a.player_id, l.player_id) AS player_id, a.club AS ac, l.club AS lc, l.type, g.season, g.date,
         g.home_club_id AS home, g.away_club_id AS away
       FROM (SELECT game_id, player_id, any_value(player_club_id) AS club FROM appearances GROUP BY 1, 2) a
         FULL JOIN (SELECT game_id, player_id, any_value(club_id) AS club, min(type) AS type FROM game_lineups GROUP BY 1, 2) l ON a.game_id = l.game_id AND a.player_id = l.player_id
         JOIN played g ON g.game_id = coalesce(a.game_id, l.game_id)""",
    "CREATE TEMP TABLE told AS SELECT player_id, season, coalesce(ac, lc) AS club, count(*) AS n FROM rec WHERE ac IS NULL OR lc IS NULL OR ac = lc GROUP BY ALL",
    # the starters of a team, or its bench: how many play for this side that season, how many for the other one
    """CREATE TEMP TABLE block AS SELECT r.game_id, r.lc, r.type, count_if(r.ac IS NOT DISTINCT FROM r.lc OR coalesce(here.n, 0) > 1) AS good,
         count_if(coalesce(r.ac <> r.lc, coalesce(here.n, 0) <= 1 AND there.n IS NOT NULL)) AS bad
       FROM rec r LEFT JOIN told here ON here.player_id = r.player_id AND here.season = r.season AND here.club = r.lc
         LEFT JOIN told there ON there.player_id = r.player_id AND there.season = r.season AND there.club = CASE WHEN r.lc = r.home THEN r.away ELSE r.home END
       WHERE r.lc IS NOT NULL GROUP BY ALL""",
    # moved when most of them play for the other side; when the other side has none of its own and nobody can be placed, the line-up says nothing
    """CREATE TEMP TABLE moved AS SELECT r.game_id, r.player_id, r.ac, r.season, r.date, r.home, r.away,
         CASE WHEN b.bad > b.good AND (b.bad > 1 OR o.lc IS NULL) THEN CASE WHEN r.lc = r.home THEN r.away ELSE r.home END
              WHEN o.lc IS NULL AND b.bad = 0 AND b.good = 0 THEN NULL ELSE r.lc END AS lc
       FROM rec r LEFT JOIN block b ON b.game_id = r.game_id AND b.lc = r.lc AND b.type = r.type
         LEFT JOIN block o ON o.game_id = r.game_id AND o.lc <> r.lc AND o.type = r.type""",
    "CREATE TEMP TABLE told2 AS SELECT player_id, season, coalesce(lc, ac) AS club, count(*) AS n, min(date) AS first, max(date) AS last FROM moved GROUP BY ALL",
    # the line-up decides; without one, a lone match in the middle of his season with the other side belongs to the other side
    """CREATE TEMP TABLE seen AS SELECT m.game_id, m.player_id, coalesce(m.lc, CASE WHEN here.n = 1 AND there.first < m.date AND there.last > m.date THEN there.club ELSE m.ac END) AS club_id
       FROM moved m LEFT JOIN told2 here ON here.player_id = m.player_id AND here.season = m.season AND here.club = m.ac
         LEFT JOIN told2 there ON there.player_id = m.player_id AND there.season = m.season AND there.club = CASE WHEN m.ac = m.home THEN m.away ELSE m.home END""",
]
Q = {
    "players": """SELECT p.player_id, p.first_name, p.last_name, p.name, CAST(p.date_of_birth AS DATE)::VARCHAR AS dob, p.country_of_birth, p.city_of_birth, p.country_of_citizenship,
        p.position, p.sub_position, p.foot, TRY_CAST(p.height_in_cm AS INTEGER) AS height_cm, p.current_club_id, p.last_season, p.international_caps, p.international_goals, p.current_national_team_id,
        p.highest_market_value_in_eur AS top_value FROM players p""",
    # one row per player, club, season and competition
    "seasons": f"""SELECT a.player_id, w.club_id, {_SEASON} AS season, g.competition_id, count(*) AS apps, sum(a.goals)::INT AS goals, sum(a.assists)::INT AS assists, sum(a.minutes_played)::INT AS minutes,
        min(a.date)::VARCHAR AS first_date, max(a.date)::VARCHAR AS last_date, {_RIVAL} FROM appearances a JOIN seen w ON w.game_id = a.game_id AND w.player_id = a.player_id JOIN played g ON g.game_id = a.game_id GROUP BY ALL""",
    # named in a match squad (started or on the bench): membership even without an appearance, and the shirt number worn
    "squads": f"""SELECT l.player_id, any_value(l.player_name) AS player_name, w.club_id, {_SEASON} AS season, g.competition_type, TRY_CAST(l.number AS INTEGER) AS number, count(*) AS games,
        sum(CASE WHEN l.type = 'starting_lineup' THEN 1 ELSE 0 END)::INT AS starts, min(l.date)::VARCHAR AS first_date, max(l.date)::VARCHAR AS last_date, {_RIVAL}
        FROM game_lineups l JOIN seen w ON w.game_id = l.game_id AND w.player_id = l.player_id JOIN played g ON g.game_id = l.game_id WHERE w.club_id IS NOT NULL GROUP BY l.player_id, w.club_id, {_SEASON}, g.competition_type, TRY_CAST(l.number AS INTEGER)""",
    "transfers": """SELECT player_id, transfer_date::VARCHAR AS date, from_club_id, to_club_id, from_club_name, to_club_name, transfer_fee::DOUBLE AS fee FROM transfers""",
    "clubs": "SELECT club_id, name, domestic_competition_id, stadium_name, TRY_CAST(stadium_seats AS INTEGER) AS stadium_seats, coach_name, last_season FROM clubs",
    "competitions": "SELECT competition_id, competition_code, name, type, country_name, domestic_league_code FROM competitions",
    "national_teams": "SELECT national_team_id, name, country_name, confederation, coach_name FROM national_teams",
    # who was in charge, match by match
    "managers": """SELECT club_id, manager, min(date)::VARCHAR AS first_date, max(date)::VARCHAR AS last_date, count(*) AS games, sum(w)::INT AS won, sum(d)::INT AS drawn, sum(l)::INT AS lost, season FROM (
          SELECT home_club_id AS club_id, home_club_manager_name AS manager, date, season, CASE WHEN home_club_goals > away_club_goals THEN 1 ELSE 0 END w, CASE WHEN home_club_goals = away_club_goals THEN 1 ELSE 0 END d, CASE WHEN home_club_goals < away_club_goals THEN 1 ELSE 0 END l FROM played
          UNION ALL SELECT away_club_id, away_club_manager_name, date, season, CASE WHEN away_club_goals > home_club_goals THEN 1 ELSE 0 END, CASE WHEN home_club_goals = away_club_goals THEN 1 ELSE 0 END, CASE WHEN away_club_goals < home_club_goals THEN 1 ELSE 0 END FROM played)
        WHERE manager IS NOT NULL AND club_id IS NOT NULL GROUP BY club_id, manager, season""",
    # the ground used most for home games each season
    "grounds": """SELECT home_club_id AS club_id, season, stadium, count(*) AS games FROM played WHERE stadium IS NOT NULL AND competition_type = 'domestic_league' GROUP BY ALL""",
    # how much of each club's season the copy holds: league matches, other matches, and how many of each have a record of who played
    "club_seasons": """WITH has AS (SELECT DISTINCT game_id FROM appearances),
          both_sides AS (SELECT game_id, home_club_id AS club_id, season, competition_id, competition_type = 'domestic_league' AS league FROM played
                         UNION ALL SELECT game_id, away_club_id, season, competition_id, competition_type = 'domestic_league' FROM played)
        SELECT b.club_id, b.season, max(CASE WHEN b.league THEN b.competition_id END) AS league_id, count_if(b.league) AS league_games, count_if(b.league AND h.game_id IS NOT NULL) AS league_known,
          count_if(NOT b.league) AS other_games, count_if(NOT b.league AND h.game_id IS NOT NULL) AS other_known
        FROM both_sides b LEFT JOIN has h USING (game_id) WHERE b.club_id IS NOT NULL GROUP BY b.club_id, b.season""",
    # leagues and seasons with a full record of appearances: only these can give complete totals
    "coverage": """SELECT g.competition_id, g.season, count(DISTINCT g.game_id) AS games, count(DISTINCT a.game_id) AS games_with_appearances FROM played g LEFT JOIN appearances a USING (game_id) GROUP BY ALL""",
}


def main(src, dst):
    if os.path.exists(dst):
        os.remove(dst)
    con, out = duckdb.connect(src, read_only=True), sqlite3.connect(dst)
    for sql in SEASONS + SIDES:
        con.execute(sql)
    print("match records moved to the right side: {:,} appearances, {:,} places in a line-up".format(
        con.execute("SELECT count(*) FROM appearances a JOIN seen w ON w.game_id = a.game_id AND w.player_id = a.player_id WHERE w.club_id <> a.player_club_id").fetchone()[0],
        con.execute("SELECT count(*) FROM game_lineups l JOIN seen w ON w.game_id = l.game_id AND w.player_id = l.player_id WHERE w.club_id <> l.club_id").fetchone()[0]))
    for name, sql in Q.items():
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        out.execute(f"CREATE TABLE {name} ({', '.join(cols)})")
        n = 0
        while rows := cur.fetchmany(50000):
            out.executemany(f"INSERT INTO {name} VALUES ({','.join('?' * len(cols))})", rows)
            n += len(rows)
        print(f"{name}: {n:,}")
    for t in ("seasons", "squads", "transfers"):
        out.execute(f"CREATE INDEX ix_{t} ON {t}(player_id)")
    out.commit()


if __name__ == "__main__":
    main(*sys.argv[1:3])
