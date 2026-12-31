"""Step 3: boil the open Transfermarkt copy (2012 onward) down to one row per player, club and season.

usage: python read_transfermarkt.py transfermarkt-datasets.duckdb OUT.sqlite
Source: github.com/dcaribou/transfermarkt-datasets (CC0). It is read as a published data set; Transfermarkt's own site is not touched.
It adds what Wikipedia rarely has: assists, minutes, cup and European matches, shirt numbers, preferred foot, and who was in charge for each match.
"""
import os
import sqlite3
import sys

import duckdb

Q = {
    "players": """SELECT p.player_id, p.first_name, p.last_name, p.name, CAST(p.date_of_birth AS DATE)::VARCHAR AS dob, p.country_of_birth, p.city_of_birth, p.country_of_citizenship,
        p.position, p.sub_position, p.foot, TRY_CAST(p.height_in_cm AS INTEGER) AS height_cm, p.current_club_id, p.last_season, p.international_caps, p.international_goals, p.current_national_team_id,
        p.highest_market_value_in_eur AS top_value FROM players p""",
    # one row per player, club, season and competition
    "seasons": """SELECT a.player_id, a.player_club_id AS club_id, g.season, g.competition_id, count(*) AS apps, sum(a.goals)::INT AS goals, sum(a.assists)::INT AS assists, sum(a.minutes_played)::INT AS minutes,
        min(a.date)::VARCHAR AS first_date, max(a.date)::VARCHAR AS last_date FROM appearances a JOIN games g USING (game_id) GROUP BY ALL""",
    # named in a match squad (started or on the bench): membership even without an appearance, and the shirt number worn
    "squads": """SELECT l.player_id, any_value(l.player_name) AS player_name, l.club_id, g.season, g.competition_type, TRY_CAST(l.number AS INTEGER) AS number, count(*) AS games,
        sum(CASE WHEN l.type = 'starting_lineup' THEN 1 ELSE 0 END)::INT AS starts, min(l.date)::VARCHAR AS first_date, max(l.date)::VARCHAR AS last_date
        FROM game_lineups l JOIN games g USING (game_id) GROUP BY l.player_id, l.club_id, g.season, g.competition_type, TRY_CAST(l.number AS INTEGER)""",
    "transfers": """SELECT player_id, transfer_date::VARCHAR AS date, from_club_id, to_club_id, from_club_name, to_club_name, transfer_fee::DOUBLE AS fee FROM transfers""",
    "clubs": "SELECT club_id, name, domestic_competition_id, stadium_name, TRY_CAST(stadium_seats AS INTEGER) AS stadium_seats, coach_name, last_season FROM clubs",
    "competitions": "SELECT competition_id, competition_code, name, type, country_name, domestic_league_code FROM competitions",
    "national_teams": "SELECT national_team_id, name, country_name, confederation, coach_name FROM national_teams",
    # who was in charge, match by match
    "managers": """SELECT club_id, manager, min(date)::VARCHAR AS first_date, max(date)::VARCHAR AS last_date, count(*) AS games, sum(w)::INT AS won, sum(d)::INT AS drawn, sum(l)::INT AS lost, season FROM (
          SELECT home_club_id AS club_id, home_club_manager_name AS manager, date, season, CASE WHEN home_club_goals > away_club_goals THEN 1 ELSE 0 END w, CASE WHEN home_club_goals = away_club_goals THEN 1 ELSE 0 END d, CASE WHEN home_club_goals < away_club_goals THEN 1 ELSE 0 END l FROM games
          UNION ALL SELECT away_club_id, away_club_manager_name, date, season, CASE WHEN away_club_goals > home_club_goals THEN 1 ELSE 0 END, CASE WHEN home_club_goals = away_club_goals THEN 1 ELSE 0 END, CASE WHEN away_club_goals < home_club_goals THEN 1 ELSE 0 END FROM games)
        WHERE manager IS NOT NULL AND club_id IS NOT NULL GROUP BY club_id, manager, season""",
    # the ground used most for home games each season
    "grounds": """SELECT home_club_id AS club_id, season, stadium, count(*) AS games FROM games WHERE stadium IS NOT NULL AND competition_type = 'domestic_league' GROUP BY ALL""",
    # how much of each club's season the copy holds: league matches, other matches, and how many of each have a record of who played
    "club_seasons": """WITH has AS (SELECT DISTINCT game_id FROM appearances),
          both_sides AS (SELECT game_id, home_club_id AS club_id, season, competition_id, competition_type = 'domestic_league' AS league FROM games
                         UNION ALL SELECT game_id, away_club_id, season, competition_id, competition_type = 'domestic_league' FROM games)
        SELECT b.club_id, b.season, max(CASE WHEN b.league THEN b.competition_id END) AS league_id, count_if(b.league) AS league_games, count_if(b.league AND h.game_id IS NOT NULL) AS league_known,
          count_if(NOT b.league) AS other_games, count_if(NOT b.league AND h.game_id IS NOT NULL) AS other_known
        FROM both_sides b LEFT JOIN has h USING (game_id) WHERE b.club_id IS NOT NULL GROUP BY b.club_id, b.season""",
    # leagues and seasons with a full record of appearances: only these can give complete totals
    "coverage": """SELECT g.competition_id, g.season, count(DISTINCT g.game_id) AS games, count(DISTINCT a.game_id) AS games_with_appearances FROM games g LEFT JOIN appearances a USING (game_id) GROUP BY ALL""",
}


def main(src, dst):
    if os.path.exists(dst):
        os.remove(dst)
    con, out = duckdb.connect(src, read_only=True), sqlite3.connect(dst)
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
