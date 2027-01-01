"""Numbers that must not change, and corrections made by hand."""
import pytest

import adjust
import db

PEOPLE = """INSERT INTO countries (country_id, name) VALUES (1, 'Spain');
  INSERT INTO teams (team_id, name, search_name, team_type, sources) VALUES (10, 'Real Madrid', 'real madrid', 'club', 'W'), (11, 'Spain', 'spain', 'national', 'W');"""


def player(con, pid, name, title=None, born=None, tm=None, wd=None):
    con.execute("INSERT INTO players (player_id, last_name, known_as, search_name, wikipedia_title, date_of_birth, transfermarkt_id, wikidata_id, national_team_id, caps, sources, n_sources) VALUES (?,?,?,?,?,?,?,?,11,5,'W',1)", (pid, name, name, name.lower(), title, born, tm, wd))
    con.execute("INSERT INTO player_teams (player_id, team_id, league_appearances, sources, n_sources, confirmed) VALUES (?, 10, 7, 'W', 1, 0), (?, 11, 5, 'W', 1, 0)", (pid, pid))


@pytest.fixture
def make(tmp_path):
    def _make(name):
        con = db.create(str(tmp_path / name))
        con.executescript(PEOPLE)
        return con
    return _make


def test_ids_from_the_previous_build_are_kept(make, tmp_path):
    old = make("old.db")
    player(old, 10_000_000_055, "Ana", "Ana (footballer)", "1990-01-01")       # had no Wikidata number then
    player(old, 20_000_000_009, "Ben", None, "1991-01-01", tm=9)              # was known only to Transfermarkt
    player(old, 300, "Carl", "Carl", "1970-01-01")
    old.commit()
    old.close()
    new = make("new.db")
    player(new, 777, "Ana", "Ana (footballer)", "1990-01-01", wd="Q777")
    player(new, 888, "Ben", "Ben", "1991-01-01", tm=9)
    player(new, 999, "Carl", "Carl", "1999-01-01")                           # another man now has this page title
    assert adjust.keep_ids(new, str(tmp_path / "old.db"))["players"] == 2
    assert {r[0] for r in new.execute("SELECT player_id FROM players")} == {10_000_000_055, 20_000_000_009, 999}
    assert {r[0] for r in new.execute("SELECT player_id FROM player_teams")} == {10_000_000_055, 20_000_000_009, 999}
    assert new.execute("SELECT wikidata_id FROM players WHERE player_id = 10000000055").fetchone()[0] == "Q777"
    assert db.finish(new) == []


def test_corrections(make, tmp_path):
    con = make("c.db")
    player(con, 100, "Raul", born="1977-06-26")
    f = tmp_path / "corrections.csv"
    f.write_text("\ufefftable_name,row_key,field,value,reason,made_on\n"
                 "players,100,date_of_birth,1977-06-27,club site,2027-01-03\n"
                 "player_teams,100/11,league_appearances,102,federation,2027-01-03\n"
                 "player_teams,100/10,DELETE,,trial only,2027-01-03\n"
                 "team_stadiums,10/5,ADD,from_year=1947,club site,2027-01-03\n"
                 "players,100,shoe_size,44,x,2027-01-03\n"
                 "players,101,known_as,X,x,2027-01-03\n"
                 "players,100,date_of_birth,27/06/1977,x,2027-01-03\n"
                 "players,100,known_as,Raúl,,2027-01-03\n", encoding="utf8")
    con.execute("INSERT INTO stadiums (stadium_id, name, search_name, sources) VALUES (5, 'Bernabéu', 'bernabeu', 'W')")
    bad = adjust.corrections(con, str(f))
    assert [b.split(":")[0].split(" ")[1] for b in bad] == ["6", "7", "8", "9"]
    assert con.execute("SELECT date_of_birth, caps, known_as, sources FROM players").fetchone() == ("1977-06-27", 102, "Raul", "WH")
    assert con.execute("SELECT team_id, league_appearances, sources FROM player_teams").fetchall() == [(11, 102, "WH")]
    assert con.execute("SELECT from_year, sources, n_sources FROM team_stadiums").fetchone() == (1947, "H", 1)
    assert con.execute("SELECT count(*) FROM corrections").fetchone()[0] == 4
    assert db.finish(con) == []


def test_no_file_means_no_corrections(make):
    assert adjust.corrections(make("n.db"), None) == []


def test_short_ids():
    from titles import NO_WIKIDATA, ONLY_A_NAME, ONLY_TRANSFERMARKT, ShortIds, name_id
    a, b = name_id("Anytown Rovers"), name_id("Othertown United")
    clash = a + ShortIds.SPAN if a + ShortIds.SPAN < ONLY_A_NAME + 9_000_000_000 else a - ShortIds.SPAN       # lands on the same short number
    s = ShortIds([a, b, clash])
    assert s(615) == 615 and s(None) is None
    assert s(NO_WIKIDATA + 84723) == 1_000_084_723 and s(ONLY_TRANSFERMARKT + 28003) == 1_200_028_003
    got = {s(a), s(b), s(clash)}
    assert len(got) == 3 and all(1_500_000_000 <= x < 2 ** 31 for x in got)
    assert ShortIds([clash, b, a])(a) == s(a)             # the order they come in makes no difference


def test_a_season_put_right_by_hand(tmp_path):
    """The league of a club's season is read early: the leagues of its players come from it."""
    path = tmp_path / "corrections.csv"
    path.write_text("table_name,row_key,field,value,reason,made_on\nteam_seasons,427446/1965,league_id,77,the list means the club of Quito,2027-01-01\nteam_seasons,740637/1998,DELETE,,another Santa Clara,2027-01-01\n"
                    "team_seasons,5/2022–23,league_id,,another Salamanca,2027-01-01\nteams,5,league_id,3,x,2027-01-01\nteam_seasons,5/2021–22,stadium_id,3,x,2027-01-01\n", encoding="utf-8")
    assert adjust.season_leagues(str(path)) == {(427446, "1965"): 77, (740637, "1998"): None, (5, "2022–23"): None}
    assert adjust.season_leagues(None) == {}
