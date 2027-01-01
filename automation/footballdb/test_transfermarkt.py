"""Players filed under the wrong side of a match in the Transfermarkt copy."""
import duckdb

from read_transfermarkt import SEASONS, SIDES

BOURNEMOUTH, ARSENAL, BSAD, BENFICA, WIGAN, CHELSEA = 1, 2, 3, 4, 5, 6


def right_clubs(games, apps, lines):
    con = duckdb.connect()
    con.execute("CREATE TABLE games (game_id INT, season VARCHAR, date DATE, home_club_id INT, away_club_id INT, competition_id VARCHAR DEFAULT 'GB1')")
    con.execute("CREATE TABLE appearances (game_id INT, player_id INT, player_club_id INT)")
    con.execute("CREATE TABLE game_lineups (game_id INT, player_id INT, club_id INT, type VARCHAR)")
    for table, rows in (("games (game_id, season, date, home_club_id, away_club_id)", games), ("appearances", apps), ("game_lineups", lines)):
        con.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(rows[0]))})", rows)
    for sql in SEASONS + SIDES:
        con.execute(sql)
    return {(g, p): c for g, p, c in con.execute("SELECT game_id, player_id, club_id FROM seen").fetchall()}


def test_right_side():
    games = [(1, 2018, "2018-09-01", ARSENAL, CHELSEA), (2, 2018, "2018-11-25", BOURNEMOUTH, ARSENAL), (3, 2018, "2018-12-30", ARSENAL, WIGAN),
             (4, 2021, "2021-11-27", BSAD, BENFICA), (5, 2021, "2021-12-03", BENFICA, CHELSEA),
             (6, 2012, "2012-08-19", WIGAN, CHELSEA), (7, 2012, "2012-09-22", CHELSEA, ARSENAL), (8, 2018, "2018-12-05", ARSENAL, WIGAN)]
    nketiah, moses, blanco, starter = 10, 20, 30, 40
    bench = [50, 51, 52]
    apps = [(1, nketiah, ARSENAL), (2, nketiah, BOURNEMOUTH), (3, nketiah, ARSENAL),            # the line-up of match 2 says Arsenal
            (1, blanco, ARSENAL), (8, blanco, WIGAN), (3, blanco, ARSENAL),                      # no line-up, but his season runs on at Arsenal
            (6, moses, WIGAN), (7, moses, CHELSEA),                                              # he did play for Wigan first, then moved
            (4, starter, BSAD)]
    lines = [(2, nketiah, ARSENAL, "substitutes"), (4, starter, BSAD, "starting_lineup")] + [(4, p, BSAD, "substitutes") for p in bench] + [(5, p, BENFICA, "substitutes") for p in bench[:2]]
    club = right_clubs(games, apps, lines)
    assert club[2, nketiah] == ARSENAL
    assert club[8, blanco] == ARSENAL
    assert club[6, moses] == WIGAN
    assert [club[4, p] for p in bench] == [BENFICA] * 3 and club[4, starter] == BSAD                # the third one has no other match, but sits on the same bench


def test_lone_bench_of_strangers():
    games = [(1, 2018, "2018-09-01", BSAD, BENFICA)]
    both = [(1, 60, BSAD, "starting_lineup"), (1, 61, BENFICA, "starting_lineup")]
    club = right_clubs(games, [(1, 60, BSAD)], both + [(1, 62, BSAD, "substitutes")])
    assert club[1, 60] == BSAD and club[1, 61] == BENFICA
    assert club[1, 62] is None                                                                      # nobody knows whose bench it is


def test_the_date_decides_the_season():
    """De Paul stood in Inter Miami's squad of 2024, a year before he came, and Kovačić in Manchester City's treble season, which ended before he came."""
    con = duckdb.connect()
    con.execute("CREATE TABLE games (game_id INT, competition_id VARCHAR, season VARCHAR, date DATE, home_club_id INT, away_club_id INT)")
    con.executemany("INSERT INTO games VALUES (?, ?, ?, ?, 1, 2)", [(1, "MLS1", "2024", "2025-08-11"), (2, "MLS1", "2025", "2026-02-22"), (3, "CGB", "2022", "2023-09-27"), (4, "CGB", "2022", "2024-02-25"), (5, "CGB", "2025", "2025-09-24"),
                                                                    (6, "KLUB", "2025", "2025-06-18"), (7, "KLUB", "2025", "2025-07-09"), (8, "KLUB", "2023", "2023-12-19"), (9, "KLUB", "2022", "2023-02-07"), (10, "GB1", "2019", "2020-07-20"), (11, "GB1", "2022", "2022-08-06")])
    for sql in SEASONS:
        con.execute(sql)
    assert dict(con.execute("SELECT game_id, season FROM played").fetchall()) == {1: "2025", 2: "2026", 3: "2023", 4: "2023", 5: "2025", 6: "2024", 7: "2024", 8: "2023", 9: "2022", 10: "2019", 11: "2022"}
