"""The career box, the season table and the match records of one man have to end up at the same clubs."""
import types
from collections import defaultdict

from context import Context
from people import Evidence, Issues, by_category, covers, one_club, split_states, two_to_one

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


def test_two_sources_against_a_link():
    c = context()
    QATAR, OMAN = 21, 22
    for tid, title, founded in ((QATAR, "Al-Oruba SC", 1959), (OMAN, "Al-Orouba SC", 1970)):
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": tid, "page": {"name": title, "founded": f"{founded}-01-01", "dissolved": None}, "box": "club", "match_names": {c.fold(title)}}
    c.cat_team = {"Al-Orouba SC players": OMAN, "Charlton Athletic F.C. players": CHARLTON}
    page = {"cats": ["Al-Orouba SC players"]}
    wd = {"P54": [(OMAN, "2006-01-01", "2010-01-01")]}
    order = [spell(QATAR, "Al-Oruba", 2006, 2010)]
    two_to_one(order, [], page, wd, c)
    assert order[0]["team"] == OMAN
    order = [spell(QATAR, "Al-Oruba", 2006, 2010)]
    two_to_one(order, [], {"cats": []}, wd, c)                       # one against one: the page stands
    assert order[0]["team"] == QATAR
    order = [spell(PLYMOUTH, "Plymouth Argyle", 2006, 2010)]         # another club altogether, which existed: the page stands
    two_to_one(order, [], page, wd, c)
    assert order[0]["team"] == PLYMOUTH


def test_the_page_category_names_the_older_club():
    c = context()
    RED_BULL, ATLETICO, SAMARINDA, BALI = 31, 32, 33, 34
    for tid, title, name, founded, dissolved in ((RED_BULL, "Red Bull Bragantino", "Red Bull Bragantino", 1928, None), (ATLETICO, "Clube Atlético Bragantino", "Bragantino", 1928, 2020),
                                                 (SAMARINDA, "Putra Samarinda F.C.", "Putra Samarinda", 1989, 2014), (BALI, "Bali United F.C.", "Bali United", 2015, None)):
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": 9, "page": {"name": name, "founded": f"{founded}-01-01", "dissolved": dissolved and f"{dissolved}-01-01"}, "box": "club",
                        "match_names": {c.fold(title), c.fold(name)}}
    c.cat_team = {"Clube Atlético Bragantino players": ATLETICO, "Red Bull Bragantino players": RED_BULL}
    order = [spell(RED_BULL, "Bragantino", 2004, 2006), spell(RED_BULL, "Bragantino", 2021, 2023)]
    by_category(order, [], {"cats": ["Clube Atlético Bragantino players"]}, c)
    assert [o["team"] for o in order] == [ATLETICO, RED_BULL]
    order = [spell(RED_BULL, "Bragantino", 2004, 2006)]
    by_category(order, [], {"cats": ["Red Bull Bragantino players"]}, c)                    # the page is sure of its club
    assert order[0]["team"] == RED_BULL
    c.heirs = {BALI: (SAMARINDA, 1993, 2014)}                                              # what sixty other pages showed
    assert c.in_time(BALI, 2009, 2011) == SAMARINDA and c.in_time(BALI, 2016, 2018) == BALI


def test_covers():
    assert covers({"start": 2006, "end": 2007, "open": False}, 2005) and not covers({"start": 2006, "end": 2007, "open": False}, 2004)
    assert covers({"start": 2006, "end": None, "open": True}, 2020) and not covers({"start": 2006, "end": None, "open": False}, 2008)


def states(lines, caps=(), named=()):
    """split_states() for a player with these lines (team, start, end, apps, goals), this table of caps by year {team: {year: apps}} and these mentions in lists."""
    names = {1: "Yugoslavia", 2: "Serbia and Montenegro", 3: "Serbia", 4: "Montenegro"}
    ctx = types.SimpleNamespace(states={1: (1920, 1992), 2: (1993, 2006), 3: (2006, 9999), 4: (2007, 9999)}, teams={t: {"country": t} for t in names}, countries=types.SimpleNamespace(row={t: {"name": n} for t, n in names.items()}), name_of=names.get)
    order = [{"team": t, "start": a, "end": b, "open": b is None, "apps": n, "goals": g} for t, a, b, n, g in lines]
    ev = {}
    for t in {x[0] for x in lines} | set(dict(caps)) | set(named):
        ev[t] = Evidence(t)
        ev[t].src = ({"W"} if any(x[0] == t for x in lines) else set()) | ({"L"} if t in named else set())
        ev[t].caps = [{"year": y, "apps": n, "goals": 0} for y, n in dict(caps).get(t, {}).items()]
    rows = [{"team_id": t, "sources": "W", "is_current": False, "league_appearances": sum(x[3] or 0 for x in lines if x[0] == t), "has_played": True} for t in sorted(ev)]
    split_states(rows, ev, order, ctx, 7, Issues())
    return {names[r["team_id"]]: (r["league_appearances"], r.get("first_year"), r.get("last_year")) for r in rows}


def test_caps_belong_to_the_team_of_their_year():
    one = {3: {y: 10 for y in range(1995, 2004)} | {2004: 11, 2008: 1}}
    assert states([(3, 1994, 2008, 102, 37)], one) == {"Serbia": (1, 2008, 2008), "Serbia and Montenegro": (101, 1995, 2004)}                 # Savo Milošević
    assert states([(1, 1988, 1991, 9, 1)]) == {"Yugoslavia": (9, None, None)}                                                             # nothing to split: the row stays as it was
    assert states([(3, 1994, 2008, 102, 37)])["Serbia"][0] is None                                                                          # without a table nobody knows how many were for whom
    assert states([(3, 1999, 2004, 20, 1)]) == {"Serbia and Montenegro": (20, 1999, 2004)}                                                # the page says Serbia, the years say otherwise
    assert states([(3, 1999, 2004, 20, 1)], named={3})["Serbia"] == (None, None, None)                                                       # and a list names him too


def test_montenegro_is_not_serbia():
    assert states([(4, 2008, 2015, 30, 8)]) == {"Montenegro": (30, None, None)}                                                             # Dejan Damjanović
    assert states([(4, 2007, None, 36, 2)]) == {"Montenegro": (36, None, None)}
    assert states([(2, 2005, 2006, 3, 0), (4, 2007, 2017, 46, 17)]) == {"Serbia and Montenegro": (3, None, None), "Montenegro": (46, None, None)}          # Mirko Vučinić
    assert states([(3, 2007, 2010, 5, 0)]) == {"Serbia": (5, None, None)}


def test_the_country_for_sport_gives_way_to_the_categories():
    from build import country_for_sport
    assert country_for_sport([142], [262]) == []                    # Ahmed Ben Bella: France in Wikidata, "Algerian men's footballers" on his page
    assert country_for_sport([142], [142, 262]) == [142]
    assert country_for_sport([142], []) == [142]
    assert country_for_sport([142, 262], []) == []                  # two of them say nothing


def test_the_town_of_birth_in_wikidata():
    from build import birth_town
    assert [birth_town({"f": {"birth_place": [x]}}) for x in ("Fredrikstad Municipality", "City of Leeds", "Municipality of Maribor", "Mexico City")] == ["Fredrikstad", "Leeds", "Maribor", "Mexico City"]
    assert birth_town(None) is None
