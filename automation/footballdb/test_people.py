"""The career box, the season table and the match records of one man have to end up at the same clubs."""
import types
from collections import defaultdict

from context import Context
from people import all_matches, colleges, Evidence, Issues, by_category, by_league, covers, in_his_years, namesake_abroad, one_club, second_team, split_states, two_to_one, with_state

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


def spell(team, shown, start, end, apps=None, goals=None, loan=False):
    return {"team": team, "shown": shown, "start": start, "end": end, "open": False, "loan": loan, "apps": apps, "goals": goals}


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


def test_the_division_says_second_team():
    """Thibo Baeten's page: Club Brugge, 15 matches in the second division. That was Club NXT; he never played for Club Brugge."""
    c = context()
    c.placed = lambda t, page, words, year: (U21, 9) if t == CHARLTON and words == "League Two" else (t, 1)
    rows = lambda *years: [[{"name": "Charlton", "start": y, "league_apps": n, "league_goals": g, "apps": n, "division_page": None, "division": d}, CHARLTON] for y, n, g, d in years]
    order, table = [spell(CHARLTON, "Charlton Athletic", 2020, 2021, 15, 2)], rows((2020, 15, 2, "League Two"))
    second_team(order, table, c)
    assert table[0][1] == U21 and order[0]["team"] == U21                    # the box means the same fifteen matches
    order, table = [spell(CHARLTON, "Charlton Athletic", 2020, 2022, 4, 0)], rows((2020, 15, 2, "League Two"), (2021, 4, 0, "Premier League"))
    second_team(order, table, c)
    assert [t for _, t in table] == [U21, CHARLTON] and order[0]["team"] == CHARLTON
    order, table = [spell(U21, "Charlton U21", 2020, 2021, 15, 2), spell(CHARLTON, "Charlton Athletic", 2020, 2021, 0, 0)], rows((2020, 15, 2, "League Two"))
    second_team(order, table, c)
    assert [o["team"] for o in order] == [U21, CHARLTON]                     # the box tells the two apart
    order, table = [spell(CHARLTON, "Charlton Athletic", 2021, 2021, 15, 2, loan=True)], rows((2020, 15, 2, "League Two"))
    second_team(order, table, c)
    assert table[0][1] == order[0]["team"] == CHARLTON                       # nobody is lent to the second team: the division is wrong
    order, table = [spell(CHARLTON, "Côte Bleue", 2020, 2021, 15, 2)], rows((2020, 15, 2, "League Two"))
    table[0][0]["team"] = "FC Côte Bleue"
    second_team(order, table, c)
    assert table[0][1] == order[0]["team"] == CHARLTON                       # a club that later went into this one
    c.tm_team, c.tm_year = {5: CHARLTON}, {}
    order, table = [spell(CHARLTON, "Charlton Athletic", 2020, 2021, 15, 2)], rows((2020, 15, 2, "League Two"))
    second_team(order, table, c, {"seasons": [{"club_id": 5, "season": 2020, "apps": 1}]})
    assert table[0][1] == U21 and order[0]["team"] == CHARLTON               # fifteen for the second team, and the match records have one for the first


def test_university_teams():
    """Half of the pages list a university among the youth clubs. The categories tell which, and what the box leaves out."""
    c = context()
    c.cat_team = {"UCLA Bruins men's soccer players": 77}
    c.teams[77] = {"kind": "college", "match_names": set()}
    row = lambda name, college=False, team=None: {"team": team, "name": name, "start": None, "end": None, "college": college}
    told = lambda youth, *cats: colleges(youth, {"cats": list(cats)}, c) or {y["name"]: (y["college"], y["team"]) for y in youth}
    assert told([row("Athens Drive"), row("Lees-McRae College"), row("NC State Wolfpack")], "American men's soccer players", "NC State Wolfpack men's soccer players") == {"Athens Drive": (False, None), "Lees-McRae College": (True, None), "NC State Wolfpack": (True, None)}
    assert told([row("Boston Bolts")], "Boston College Eagles men's soccer players") == {"Boston Bolts": (False, None), "Boston College Eagles": (True, None)}
    assert told([row("University of California, Los Angeles")], "UCLA Bruins men's soccer players") == {"University of California, Los Angeles": (True, 77)}
    assert told([row("UCLA"), row("Virginia Tech"), row("Virginia")], "Virginia Cavaliers men's soccer players", "Virginia Tech Hokies men's soccer players", "UCLA Bruins men's soccer players") == {"UCLA": (True, 77), "Virginia Tech": (True, None), "Virginia": (True, None)}
    assert told([row("Clongowes Wood College"), row("Korea University"), row("Suwon Technical High School", True), row("Charlton Athletic", False, CHARLTON)], "Irish men's footballers", "Irish expatriate men's footballers") \
        == {"Clongowes Wood College": (False, None), "Korea University": (True, None), "Suwon Technical High School": (False, None), "Charlton Athletic": (False, CHARLTON)}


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
    """[[Bristol Rovers F.C.|Bristol]] on the page of someone whom category and Wikidata know at Bristol City."""
    c = context()
    ROVERS, CITY = 21, 22
    for tid, title, founded in ((ROVERS, "Al-Oruba SC", 1959), (CITY, "Al-Orouba SC", 1970)):
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": 21, "page": {"name": title, "founded": f"{founded}-01-01", "dissolved": None}, "box": "club", "match_names": {c.fold(title)}}
    c.cat_team = {"Al-Orouba SC players": CITY, "Charlton Athletic F.C. players": CHARLTON}
    page = {"cats": ["Al-Orouba SC players"]}
    wd = {"P54": [(CITY, "2006-01-01", "2010-01-01")]}
    order = [spell(ROVERS, "Al-Oruba", 2006, 2010)]
    two_to_one(order, [], page, wd, c)
    assert order[0]["team"] == CITY
    order = [spell(ROVERS, "Al-Oruba", 2006, 2010)]
    two_to_one(order, [], {"cats": []}, wd, c)                       # one against one: the page stands
    assert order[0]["team"] == ROVERS
    order = [spell(PLYMOUTH, "Plymouth Argyle", 2006, 2010)]         # another club altogether, which existed: the page stands
    two_to_one(order, [], page, wd, c)
    assert order[0]["team"] == PLYMOUTH
    c.teams[CITY]["country"] = 30                                    # a club of that name abroad is for namesake_abroad() to decide
    order = [spell(ROVERS, "Al-Oruba", 2006, 2010)]
    two_to_one(order, [], page, wd, c)
    assert order[0]["team"] == ROVERS


def test_a_club_of_the_same_name_in_another_country():
    """Francisco Silva's page links "Liverpool" to the club in England; he is a Uruguayan whose other clubs are in Montevideo."""
    c = context()
    ENGLAND, URUGUAY, PANAMA, ARGENTINA, SPAIN, PORTUGAL, ANDORRA = 21, 77, 804, 414, 29, 45, 228
    c.countries = types.SimpleNamespace(row={n: {"name": str(n)} for n in (ENGLAND, URUGUAY, PANAMA, ARGENTINA, SPAIN, PORTUGAL, ANDORRA)})
    clubs = {"Liverpool F.C.": (41, ENGLAND, 1892), "Liverpool F.C. (Montevideo)": (42, URUGUAY, 1915), "Danubio F.C.": (43, URUGUAY, 1932), "Club Atlético Independiente": (44, ARGENTINA, 1905), "C.A. Independiente (Panama)": (45, PANAMA, 1982),
             "C.D. Nacional": (46, PORTUGAL, 1910), "Everton F.C.": (47, ENGLAND, 1878), "FC Andorra": (48, ANDORRA, 1942), "Andorra CF": (49, SPAIN, 1957), "Nacional de Madrid": (50, SPAIN, 1924)}
    for title, (tid, land, founded) in clubs.items():
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": land, "page": {"name": title.split(" (")[0], "founded": f"{founded}-01-01", "dissolved": None}, "box": "club", "match_names": {c.fold(title.split(" (")[0])}}
    c.teams[46]["match_names"].add("nacional")
    c.cat_team = {"Liverpool F.C. (Montevideo) players": 42, "Liverpool F.C. players": 41, "C.A. Independiente (Panama) players": 45, "C.D. Nacional players": 46, "Andorra CF players": 49}

    def moved(team, shown, cats, nations, others=(), wd=None, tm=None):
        order = [spell(t, c.teams[t]["title"], 2003, 2005) for t in others] + [spell(team, shown, 2006, 2008)]
        namesake_abroad(order, [], {"title": "X", "cats": cats}, wd, tm, c, nations)
        return order[-1]["team"]
    assert moved(41, "Liverpool", ["Liverpool F.C. (Montevideo) players"], {URUGUAY}, [43]) == 42
    assert moved(41, "Liverpool", ["Liverpool F.C. players", "Liverpool F.C. (Montevideo) players"], {URUGUAY}, [43]) == 41          # he may have played for both
    assert moved(41, "Liverpool", ["Liverpool F.C. (Montevideo) players"], {ENGLAND}, [47]) == 41                                # an Englishman of Everton: the category is the slip
    assert moved(44, "Independiente", ["C.A. Independiente (Panama) players"], {PANAMA}) == 45
    assert moved(50, "Nacional de Madrid", ["C.D. Nacional players"], {PORTUGAL}) == 50                                          # the words don't fit the other club
    assert moved(41, "Liverpool", [], {URUGUAY}, [43]) == 41                                                                     # nothing names the other one
    assert moved(41, "Liverpool", [], {URUGUAY}, [43], wd={"P54": [(42, "2006-01-01", None)]}) == 42


def test_the_league_in_the_table_tells_the_country():
    c = context()
    c.countries = types.SimpleNamespace(row={21: {"name": "England"}, 77: {"name": "Uruguay"}})
    for tid, title, land in ((41, "Liverpool F.C.", 21), (42, "Liverpool F.C. (Montevideo)", 77)):
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": land, "page": {"name": "Liverpool", "founded": "1900-01-01", "dissolved": None}, "box": "club", "match_names": {"liverpool"}}
        c.labels.add("liverpool", [tid])
    c.league_land = lambda page, year, team: {"Uruguayan Primera División": 77}.get(page)
    for league, want in (("Uruguayan Primera División", 42), ("Premier League", 41), (None, 41)):
        order, table = [spell(41, "Liverpool", 2006, 2008)], [[{"name": "Liverpool", "start": 2007, "division_page": league}, 41]]
        namesake_abroad(order, table, {"title": "X", "cats": []}, None, None, c, {21})
        assert order[0]["team"] == table[0][1] == want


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


def test_the_league_tells_which_club_of_that_name():
    """Dmitri Radchenko's rows link to Mérida UD; in the La Liga of 1997 it was CP Mérida."""
    c = context()
    MERIDA, CP_MERIDA, SAO_PAULO_RS, SAO_PAULO = 61, 62, 63, 64
    for tid, title, name, founded in ((MERIDA, "Mérida UD", "Mérida", 2000), (CP_MERIDA, "CP Mérida", "Mérida", 1912), (SAO_PAULO_RS, "Sport Club São Paulo", "São Paulo", 1908), (SAO_PAULO, "São Paulo FC", "São Paulo", 1930)):
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": 9, "page": {"name": name, "founded": f"{founded}-01-01", "dissolved": None}, "box": "club", "match_names": {c.fold(title), c.fold(name)}}
    c.homonym = lambda team, name, page, words, year: {(MERIDA, "La Liga"): CP_MERIDA, (SAO_PAULO_RS, "Série A"): SAO_PAULO}.get((team, words))
    row = lambda team, name, year, words: [{"name": name, "start": year, "division_page": None, "division": words, "league_apps": 10, "apps": 10}, team]
    order, table = [spell(MERIDA, "Mérida", 1997, 1998)], [row(MERIDA, "Mérida", 1997, "La Liga")]
    by_league(order, table, {"cats": []}, None, None, c)
    assert order[0]["team"] == table[0][1] == CP_MERIDA                       # the linked club was founded in 2000
    order, table = [spell(SAO_PAULO_RS, "São Paulo", 2018, 2018)], [row(SAO_PAULO_RS, "São Paulo", 2018, "Série A")]
    by_league(order, table, {"cats": []}, None, None, c)
    assert order[0]["team"] == table[0][1] == SAO_PAULO_RS                    # both existed, and nothing else names São Paulo FC: it was the Série A of his state
    c.cat_team = {"São Paulo FC players": SAO_PAULO}
    by_league(order, table, {"cats": ["São Paulo FC players"]}, None, None, c)
    assert order[0]["team"] == table[0][1] == SAO_PAULO


def test_a_man_in_the_list_of_a_club():
    """"List of Sydney FC players" has Cameron Watson with one match in 2007, which his own page leaves out. The George Tulloch of St Johnstone is somebody else."""
    box = {7: Evidence(7), 8: Evidence(8)}
    box[7].spells = [spell("A", "A", 2006, 2007), spell("B", "B", 2007, 2009)]
    stay = lambda a, b, n=5: [{"start": a, "end": b, "apps": n}]
    assert in_his_years(stay(2007, 2007, 1), box, 8, 1987)
    assert not in_his_years(stay(1979, 1983, 107), box, 8, 1938) and not in_his_years(stay(2015, 2016), box, 8, 1987)          # another man; years after his last club
    box[7].spells = [spell("A", "A", 2000, 2010)]
    assert not in_his_years(stay(2002, 2006), box, 8, 1980) and in_his_years(stay(2002, 2002), box, 8, 1980)                    # he was elsewhere all that time; a loan his page forgot
    box[7].spells = [spell("A", "Oxford", 1988, 1994), spell("B", "B", 1995, 2001)]
    assert not in_his_years(stay(1988, 1996), box, 8, 1964)     # Gary Smart of Bath City is not the one of Oxford United


def test_all_matches_of_a_man_who_came_back():
    """Montella at Sampdoria, 1996–1999 and 2007–08: his rows have the 96 league matches of the career box, so nothing is missing though the years between are."""
    e = Evidence(1)
    row = lambda year, league, apps, goals: {"start": year, "league_apps": league, "league_goals": None, "apps": apps, "goals": goals, "assists": None}
    e.seasons = [row(1996, 28, 30, 24), row(1997, 33, 39, 21), row(1998, 22, 29, 16), row(2007, 13, 18, 5)]
    assert all_matches(e, 96, False) == (116, 66, "whole spell")
    assert all_matches(e, None, False) == (116, 66, "part of it")
    assert all_matches(e, None, True) == (116, 66, "whole spell")
    assert all_matches(e, 180, True) == (116, 66, "part of it")                                       # the box knows of more
    e.totals = [{"league_apps": 180, "apps": 211, "goals": 80}]
    assert all_matches(e, 180, False) == (211, 80, "whole spell")
    e.seasons[0]["apps"], e.totals = None, []
    assert all_matches(e, 96, True, 90, False) == (90, None, "part of it")
    assert all_matches(Evidence(1), 10, False) == (None, None, None)


def test_a_state_for_every_birth_place_in_the_united_states():
    """Players whose page says only "Brooklyn" were not among those born in New York."""
    known = {"brooklyn": "New York", "new york": "New York"}.get
    new = lambda place: with_state(place, known)[0]
    assert new("Petersburg, NJ, United States") == "Petersburg, New Jersey, United States"
    assert new("Flushing, N.Y., US") == "Flushing, New York, US"
    assert new("Gainesville, FL") == "Gainesville, Florida"
    assert new("Brooklyn") == "Brooklyn, New York"
    assert new("Brooklyn, United States") == "Brooklyn, New York, United States"
    assert new("Newark") == "Newark"                                          # nobody can tell which
    assert new("New York, U.S.") == "New York, New York, U.S." or new("New York, U.S.") == "New York, U.S."
    assert new("Washington, D.C., United States") == "Washington, D.C., United States"
    assert new("United States") == "United States"
    assert new("California") == "California" and new("Texas, United States") == "Texas, United States"
    assert with_state("Teaneck, New Jersey, United States")[1:] == ("teaneck", "New Jersey")
    assert with_state("Washington, Pennsylvania, U.S.")[1:] == ("washington", "Pennsylvania")
