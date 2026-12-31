"""Looks for things in a finished database that can't be right.

usage: python audit.py football.db [--show 10]

Each check prints how many rows it caught and some examples. A few catches are normal (old football was odd); a sudden jump after a rebuild means something broke.
"""
import argparse
import sys

import db

CHECKS = [
    ("the same person twice (same name and birth date, different ids)", """
        SELECT a.known_as || ' ' || a.date_of_birth || ': ' || a.player_id || ' and ' || b.player_id FROM players a JOIN players b ON a.search_name = b.search_name AND a.date_of_birth = b.date_of_birth AND a.player_id < b.player_id AND a.dob_precision = 'day' AND b.dob_precision = 'day'
        ORDER BY max(a.languages, b.languages) DESC"""),
    ("the same club twice (same name and country)", """
        SELECT a.name || ', ' || coalesce(c.name, '?') || ': ' || a.team_id || ' and ' || b.team_id FROM teams a JOIN teams b ON a.search_name = b.search_name AND a.country_id = b.country_id AND a.team_id < b.team_id AND a.team_type = 'club' AND b.team_type = 'club' LEFT JOIN countries c ON c.country_id = a.country_id
        ORDER BY max(a.languages, b.languages) DESC"""),
    ("a senior spell before the age of 13 or after 55", """
        SELECT p.known_as || ', born ' || substr(p.date_of_birth, 1, 4) || ': ' || t.name || ' ' || s.start_year FROM player_spells s JOIN players p USING (player_id) JOIN teams t USING (team_id)
        WHERE p.date_of_birth IS NOT NULL AND s.start_year IS NOT NULL AND s.start_year - substr(p.date_of_birth, 1, 4) NOT BETWEEN 13 AND 55 ORDER BY p.languages DESC"""),
    ("a spell that starts after the player died", """
        SELECT p.known_as || ', died ' || p.date_of_death || ': ' || t.name || ' ' || s.start_year FROM player_spells s JOIN players p USING (player_id) JOIN teams t USING (team_id)
        WHERE p.date_of_death IS NOT NULL AND s.start_year > substr(p.date_of_death, 1, 4) ORDER BY p.languages DESC"""),
    ("played for a club more than a year before it was founded", """
        SELECT p.known_as || ': ' || t.name || ' from ' || pt.first_year || ', founded ' || substr(t.founded, 1, 4) FROM player_teams pt JOIN players p USING (player_id) JOIN teams t USING (team_id)
        WHERE t.team_type = 'club' AND t.founded IS NOT NULL AND pt.first_year < substr(t.founded, 1, 4) - 1 ORDER BY t.languages DESC, p.languages DESC"""),
    ("more goals than three a match", """
        SELECT p.known_as || ': ' || t.name || ' ' || pt.league_appearances || ' matches, ' || pt.league_goals || ' goals' FROM player_teams pt JOIN players p USING (player_id) JOIN teams t USING (team_id)
        WHERE pt.league_goals > 3 * pt.league_appearances AND pt.league_goals > 3 ORDER BY p.languages DESC"""),
    ("more than 60 league matches a year at one club", """
        SELECT p.known_as || ': ' || t.name || ' ' || pt.first_year || '–' || pt.last_year || ', ' || pt.league_appearances || ' matches' FROM player_teams pt JOIN players p USING (player_id) JOIN teams t USING (team_id)
        WHERE pt.spells = 1 AND pt.league_appearances > 60 * (pt.last_year - pt.first_year + 1) ORDER BY p.languages DESC"""),
    ("two permanent managers of one club for more than a year at the same time", """
        SELECT t.name || ': ' || m.known_as || ' and ' || n.known_as || ', ' || max(a.start_date, b.start_date) FROM manager_spells a JOIN manager_spells b ON a.team_id = b.team_id AND a.manager_id < b.manager_id AND a.role = 'manager' AND b.role = 'manager'
          AND julianday(min(coalesce(a.end_date, date('now')), coalesce(b.end_date, date('now')))) - julianday(max(a.start_date, b.start_date)) > 400 AND (a.is_current OR a.end_date IS NOT NULL) AND (b.is_current OR b.end_date IS NOT NULL)
        JOIN managers m ON m.manager_id = a.manager_id JOIN managers n ON n.manager_id = b.manager_id JOIN teams t ON t.team_id = a.team_id WHERE t.team_type = 'club' ORDER BY t.languages DESC"""),
    ("a well-known club with no country", "SELECT name || ' (' || languages || ' languages)' FROM teams WHERE team_type = 'club' AND country_id IS NULL AND languages >= 5 ORDER BY languages DESC"),
    ("a well-known club with no stadium", "SELECT name || ' (' || languages || ' languages)' FROM teams WHERE team_type = 'club' AND stadium_id IS NULL AND is_active AND languages >= 20 ORDER BY languages DESC"),
    ("a well-known club with fewer than 100 players", """
        SELECT t.name || ': ' || count(pt.player_id) FROM teams t LEFT JOIN player_teams pt USING (team_id) WHERE t.team_type = 'club' AND t.languages >= 30 GROUP BY t.team_id HAVING count(pt.player_id) < 100 ORDER BY t.languages DESC"""),
    ("a well-known player with no club, no position or no birth date", """
        SELECT known_as || ' (' || languages || ' languages)' FROM players p WHERE languages >= 25 AND (position IS NULL OR date_of_birth IS NULL OR NOT EXISTS (SELECT 1 FROM player_teams x WHERE x.player_id = p.player_id)) ORDER BY languages DESC"""),
    ("a well-known player or manager without a nationality", """
        SELECT known_as || ' (' || languages || ' languages), born in ' || coalesce(birth_place, '?') FROM (SELECT known_as, languages, birth_place, nationality_id FROM players UNION SELECT known_as, languages, birth_place, nationality_id FROM managers)
        WHERE nationality_id IS NULL AND languages >= 15 ORDER BY languages DESC"""),
    ("a full international whose nationality is none of the countries he played for", """
        SELECT p.known_as || ', ' || c.name || ': ' || t.name FROM players p JOIN countries c ON c.country_id = p.nationality_id JOIN teams t ON t.team_id = p.national_team_id JOIN countries n ON n.country_id = t.country_id
        WHERE p.nationality_id <> t.country_id AND NOT n.is_former AND NOT EXISTS (SELECT 1 FROM player_teams pt JOIN teams x USING (team_id) WHERE pt.player_id = p.player_id AND x.team_type = 'national' AND x.country_id = p.nationality_id) ORDER BY p.languages DESC"""),
    ("a club known only by its name with 25 players or more (is it really a club?)", """
        SELECT t.name || ': ' || count(*) FROM teams t JOIN player_teams pt USING (team_id) WHERE t.team_id >= 1500000000 AND t.team_type = 'club' GROUP BY t.team_id HAVING count(*) >= 25 ORDER BY count(*) DESC"""),
    ("a stadium that opens after it closes, or holds more than 150,000", "SELECT name || ' ' || coalesce(opened, '') || '–' || coalesce(closed, '') || ', ' || coalesce(capacity, '') FROM stadiums WHERE closed < opened OR capacity > 150000"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--show", type=int, default=5)
    a = ap.parse_args()
    con = db.read_only(a.db)
    for name, sql in CHECKS:
        rows = [r[0] for r in con.execute(sql)]
        print(f"{len(rows):6,}  {name}")
        for r in rows[: a.show]:
            print("           ", r)


if __name__ == "__main__":
    sys.exit(main())
