"""The career box, the season table and the match records of one man have to end up at the same clubs."""
from collections import defaultdict

from context import Context
from people import covers, one_club

CHARLTON, PLYMOUTH, OLD, NEW, U21, UVA, SC, BELENENSES, BSAD = 1, 2, 3, 4, 5, 6, 7, 8, 9


class NoWikidata:
    f, d = {}, {}
    one = staticmethod(lambda i, prop: None)
    items = staticmethod(lambda i, prop: [])


def context():
    c = Context(lambda msg: None)
    c.wd = NoWikidata()
    for tid, title, kind, founded, dissolved, *names in [
        (CHARLTON, "Charlton Athletic F.C.", "club", 1905, None), (PLYMOUTH, "Plymouth Argyle F.C.", "club", 1886, None), (OLD, "AC Cesena", "club", 1940, 2018), (NEW, "Cesena FC", "club", 2018, None),
        (U21, "Charlton Athletic F.C. Under-21s", "reserve", None, None), (UVA, "Tochigi City FC", "club", 1947, None, "tochigi uva"), (SC, "Tochigi SC", "club", 1953, None),
        (BELENENSES, "C.F. Os Belenenses", "club", 1919, None), (BSAD, "B-SAD", "club", 2018, 2023, "belenenses sad")]:
        c.teams[tid] = {"id": tid, "title": title, "kind": kind, "country": 21, "page": {"name": title, "founded": f"{founded}-01-01" if founded else None, "dissolved": f"{dissolved}-01-01" if dissolved else None}, "box": "club",
                        "match_names": {c.fold(title), *names}}
    return c


def spell(team, shown, start, end, apps=None, goals=None):
    return {"team": team, "shown": shown, "start": start, "end": end, "open": False, "apps": apps, "goals": goals}


def season(team, name, start, apps=None, goals=None):
    return [{"name": name, "start": start, "league_apps": apps, "league_goals": goals}, team]


def test_link_that_goes_astray():
    order, table = [spell(CHARLTON, "Charlton Athletic", 2005, 2006, 18, 2)], [season(PLYMOUTH, "Charlton Athletic", 2005, 18, 2)]
    assert one_club(order, table, None, context()) == {PLYMOUTH: CHARLTON}
    assert table[0][1] == CHARLTON


def test_the_club_that_existed_that_year():
    order, table = [spell(OLD, "Cesena", 2019, 2021)], [season(NEW, "Cesena", 2019), season(NEW, "Cesena", 2020)]
    one_club(order, table, None, context())
    assert order[0]["team"] == NEW and table[0][1] == NEW
    order, table = [spell(OLD, "Cesena", 2012, 2014)], [season(NEW, "Cesena", 2012), season(NEW, "Cesena", 2013)]
    one_club(order, table, None, context())
    assert order[0]["team"] == OLD and table[0][1] == OLD


def test_two_clubs_stay_two():
    order, table = [spell(CHARLTON, "Charlton Athletic", 2015, 2017)], [season(U21, "Charlton Athletic U21", 2015, 3, 0), season(CHARLTON, "Charlton Athletic", 2016, 9, 0)]
    one_club(order, table, None, context())
    assert table[0][1] == U21                         # the second team is not the club
    order, table = [spell(SC, "Tochigi SC", 2009, 2010)], [season(SC, "Tochigi SC", 2009, 9, 0), season(SC, "Tochigi SC", 2010, 2, 0), season(UVA, "Tochigi Uva", 2010, 11, 1)]
    one_club(order, table, None, context())
    assert table[2][1] == UVA                         # the box forgot the loan


def test_one_number_two_clubs():
    c = context()
    c.tm_team, c.tm_year = {2423: BELENENSES}, {2423: {2016: BELENENSES, 2018: BSAD, 2019: BSAD}}
    assert [c.tm_club(2423, y) for y in (2010, 2017, 2019, 2025, None)] == [BELENENSES, BELENENSES, BSAD, BSAD, BELENENSES]
    tm = {"seasons": [{"club_id": 2423, "season": "2018", "apps": 20}, {"club_id": 2423, "season": "2019", "apps": 9}]}
    order = [spell(BELENENSES, "Belenenses", 2018, 2020)]
    one_club(order, [], tm, c)
    assert order[0]["team"] == BSAD
    order = [spell(BELENENSES, "Belenenses", 2016, 2020)]          # a spell across the split keeps the page's club
    one_club(order, [], {"seasons": [{"club_id": 2423, "season": "2016", "apps": 20}, *tm["seasons"]]}, c)
    assert order[0]["team"] == BELENENSES


def test_covers():
    assert covers({"start": 2006, "end": 2007, "open": False}, 2005) and not covers({"start": 2006, "end": 2007, "open": False}, 2004)
    assert covers({"start": 2006, "end": None, "open": True}, 2020) and not covers({"start": 2006, "end": None, "open": False}, 2008)
