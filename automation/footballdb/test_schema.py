import re
import sqlite3

import pytest

import db


@pytest.fixture
def con(tmp_path):
    c = db.create(str(tmp_path / "t.db"))
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript("""INSERT INTO countries (country_id, name) VALUES (1, 'Spain');
      INSERT INTO teams (team_id, name, search_name, team_type, sources) VALUES (10, 'Real Madrid', 'real madrid', 'club', 'W');
      INSERT INTO players (player_id, last_name, known_as, search_name, sources, n_sources) VALUES (100, 'Raúl', 'Raúl', 'raul', 'W', 1);""")
    return c


def test_every_table_and_index_builds(con):
    assert db.finish(con) == []
    want = db.schema_text().count("CREATE TABLE")
    assert len(db.tables()) == want
    n = con.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'").fetchone()[0]
    assert n == want


def test_ids_are_unique(con):
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO players (player_id, last_name, known_as, search_name, sources, n_sources) VALUES (100, 'X', 'X', 'x', 'W', 1)")


def test_a_player_needs_a_real_team(con):
    con.execute("INSERT INTO player_teams (player_id, team_id, sources, n_sources, confirmed) VALUES (100, 10, 'W', 1, 0)")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO player_teams (player_id, team_id, sources, n_sources, confirmed) VALUES (100, 11, 'W', 1, 0)")


def test_wrong_types_are_refused(con):
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE players SET height_cm = 'tall'")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE players SET date_of_birth = '1977'")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE players SET position = 'Winger'")


def test_views_answer(con):
    con.execute("INSERT INTO player_spells (player_id, spell_no, team_id, start_year, end_year, appearances, goals, sources) VALUES (100, 1, 10, 1994, 2010, 550, 228, 'W')")
    assert con.execute("SELECT career FROM player_cards").fetchone()[0] == "Real Madrid 1994–2010 550 (228)"


def test_the_smaller_edition_keeps_every_key():
    from load_postgres import DETAIL, SHORT, packed
    for s in (x.strip() for x in re.sub(r"--[^\n]*", "", db.schema_text()).split(";") if x.strip()):
        full, small = packed(s), packed(s, True)
        plain = lambda t: t.replace(" WITH (fillfactor = 100)", "")
        short = s.startswith("CREATE TABLE") and s.split()[2] in SHORT
        assert plain(full) == s and full.count("PRIMARY KEY") == s.count("PRIMARY KEY") == small.count("PRIMARY KEY") + short
        assert small.count("REFERENCES") == s.count("REFERENCES")
        if s.startswith("CREATE TABLE"):
            assert full.count("fillfactor") == s.count("PRIMARY KEY") + s.count("UNIQUE")
            lines = lambda t: {x.rstrip(" ,") for x in t.split("\n")}
            lost = lines(s) - lines(plain(small))
            assert all("wikipedia_title" in line or "transfermarkt_id" in line or short and "PRIMARY KEY" in line for line in lost)
    assert set(DETAIL) <= {t for t, _ in db.tables()}
