"""The career box, the season table and the match records of one man have to end up at the same clubs."""
import types
from collections import defaultdict

import pytest

from context import Context
from people import other_side, all_matches, colleges, Evidence, Issues, by_category, by_league, covers, in_his_years, namesake_abroad, one_club, second_team, split_states, two_to_one, with_state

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


def test_a_box_that_names_the_wrong_clubs():
    """Somebody typed Evian and RC Paris into Jonathan Clauss's box for his years at Raon-l'Étape and in Linx. His categories know Raon-l'Étape, and nobody knows the other two."""
    def both(listed, named=(), more=()):
        order = [spell(PLYMOUTH, "RC Paris", 2013, 2015, 62, 9), spell(CHARLTON, "Evian", 2015, 2016, 24, 1), *more]
        table = [season(UVA, "Tochigi City FC", 2013, 30, 4), season(UVA, "Tochigi City FC", 2014, 32, 5), season(BELENENSES, "C.F. Os Belenenses", 2015, 24, 1)]
        one_club(order, table, None, context(), listed, {*listed, *named})
        return [o["team"] for o in order[:2]], [x[1] for x in table]
    assert both({BELENENSES}) == ([UVA, BELENENSES], [UVA, UVA, BELENENSES])
    assert both({BELENENSES}, {PLYMOUTH}) == ([PLYMOUTH, BELENENSES], [PLYMOUTH, PLYMOUTH, BELENENSES])           # somebody knows this one: it stands
    assert both((), {BELENENSES}) == both(()) == ([PLYMOUTH, CHARLTON], [PLYMOUTH, PLYMOUTH, CHARLTON])
    assert both({BELENENSES}, more=[spell(BELENENSES, "Os Belenenses", 2018, 2019)])[0] == [PLYMOUTH, CHARLTON]   # the category speaks of his other years there
    order, table = [spell(CHARLTON, "Charlton Athletic", 2005, 2006, 18, 2)], [season(PLYMOUTH, "Charlton Athletic", 2005, 18, 2)]
    assert one_club(order, table, None, context(), {PLYMOUTH}, {PLYMOUTH}) == {PLYMOUTH: CHARLTON}                # what the reader sees here is Charlton


def test_the_club_that_was_in_that_league():
    """Fernando Aristeguieta's table has América de Cali in the Liga MX of 2021, and they play in Colombia: Puebla, as the box says. Ezequiel's box links the Cruzeiro of
    Porto Alegre, and the one of Belo Horizonte was in the Série A of 2019. PAS Hamedan are in the list of the Iranian league of 2007, PAS Tehran aren't any more."""
    def one(here, there, box="club", listed=(), name="Tochigi City FC"):
        c = context()
        c.fits, c.teams[PLYMOUTH]["box"] = lambda t, page, words, year: {UVA: here, PLYMOUTH: there}[t], box
        order, table = [spell(PLYMOUTH, "Puebla", 2021, 2022, 32, 9)], [season(UVA, name, 2021, 32, 9)]
        table[0][0].update(division_page=None, division="Liga MX")
        one_club(order, table, None, c, listed, listed)
        return {UVA: "table", PLYMOUTH: "box"}[order[0]["team"]] if order[0]["team"] == table[0][1] else "two clubs"
    assert one(0, 1) == one(0, None) == one(None, 1) == one(None, None) == one(1, 1) == one(1, None) == one(1, 2) == one(0, 0) == "box"
    assert one(1, 0) == one(2, None) == one(2, 1) == "table"
    assert one(1, None, box="name") == one(None, None, "name", {UVA}) == one(0, 0, listed={UVA}) == one(1, None, listed={UVA}) == "table" and one(None, None, "name") == "box"
    assert one(1, 1, listed={UVA, PLYMOUTH}) == "two clubs" and one(1, 1, listed={UVA, PLYMOUTH}, name="Plymouth Argyle") == "box"
    assert one(2, 0, name="Plymouth Argyle") == "box"                     # what the reader sees
    assert one(2, 0, listed={UVA, PLYMOUTH}) == "table"                   # Teemu Pukki: the same 29 matches for KTP in the box and for KooTeePee, who were in that league, in the table


def test_a_spell_that_has_rows_of_its_own():
    """Lee Wilkie's table calls Dundee "Dundee United" for the last four of his eight years there. Chris Doyle's table writes "F.C. United" once. Neither changes what the other rows say."""
    def one(name, *years, apps=111, goals=4):
        c = context()
        c.teams[CHARLTON]["match_names"].add("charlton")
        order = [spell(CHARLTON, "Charlton Athletic", 1998, 2006, apps, goals)]
        table = [season(CHARLTON, "Charlton Athletic", 1999, 23, 0), season(CHARLTON, "Charlton Athletic", 2000, 17, 0), *(season(PLYMOUTH, name, y, 35, 2) for y in years)]
        one_club(order, table, None, c, {CHARLTON}, {CHARLTON})
        assert order[0]["team"] == CHARLTON
        return {t for _, t in table[2:]}
    assert one("Charlton United", 2002, 2003) == {CHARLTON}                                    # 40 + 70 matches are the 111 of the box
    assert one("Charlton United", 2002) == one("Charlton United", 2002, 2003, apps=75) == {PLYMOUTH}
    assert one("Plymouth Argyle", 2002, 2003) == {PLYMOUTH}                                    # Subrata Paul's 18 for Jamshedpur aren't for NorthEast United
    assert one("Charlton", 2002) == {CHARLTON}
    assert one("Charlton", 2000, 2003) == {PLYMOUTH}                                           # a season at both: two clubs
    order, table = [spell(NEW, "Cesena", 2012, 2020, 50, 3)], [season(OLD, "Cesena", 2012, 30, 2), season(NEW, "Cesena", 2018, 20, 1)]
    one_club(order, table, None, context())
    assert order[0]["team"] == OLD and [t for _, t in table] == [OLD, NEW]                     # the spell began before the new club did


def test_the_rest_of_a_name_counts():
    """"Maccabi Kabilio Jaffa" isn't Maccabi Tel Aviv, whom many call "Maccabi", and "Tiro Federal BB" of the box isn't the Tiro Federal that its table links."""
    c = context()
    c.teams[CHARLTON]["match_names"].add("athletic")
    order, table = [spell(CHARLTON, "Charlton Athletic", 2013, 2016, 20, 2)], [season(PLYMOUTH, "Plymouth Athletic", 2014, 9, 1)]
    one_club(order, table, None, c, {CHARLTON}, {CHARLTON})
    assert table[0][1] == PLYMOUTH and order[0]["team"] == CHARLTON
    c = context()
    c.teams[UVA]["box"], c.fits = "name", lambda t, *_: 1 if t == PLYMOUTH else None
    c.teams[PLYMOUTH]["match_names"].add("plymouth")
    for shown, club in (("Plymouth BB", UVA), ("Plymouth", PLYMOUTH)):
        order, table = [spell(UVA, shown, 2013, 2014, 20, 2)], [season(PLYMOUTH, "Plymouth", 2013, 20, 2)]
        table[0][0].update(division_page=None, division="Torneo Argentino A")
        one_club(order, table, None, c)
        assert order[0]["team"] == table[0][1] == club
    order, table = [spell(PLYMOUTH, "Plymouth Argyle", None, 2018, 20, 0), spell(CHARLTON, "Plymouth", 2018, 2023, 20, 0)], [season(PLYMOUTH, "Plymouth Argyle", 2017, 20, 0)]
    one_club(order, table, None, context())
    assert [o["team"] for o in order] == [PLYMOUTH, CHARLTON] and table[0][1] == PLYMOUTH      # a spell without a first year


def test_a_row_of_the_season_table_stays_with_its_spell():
    """Jaume Doménech's table has Huracán Valencia in 2012-13 and Valencia in 2013-14, and his box Huracán in 2013 and Valencia from 2015 on: nobody meant one club. And two
    matches of the Seattle Sounders' under-23s aren't the club's."""
    c = context()
    c.fits = lambda t, page, words, year: 2 if t == PLYMOUTH else 0
    order, table = [spell(CHARLTON, "Plymouth Town", 2013, 2013, 2, 0), spell(PLYMOUTH, "Plymouth", 2015, 2025, 78, 0)], [season(CHARLTON, "Plymouth Town", 2012, 2, 0), season(PLYMOUTH, "Plymouth", 2013, 0, 0)]
    for r, _ in table:
        r.update(division_page=None, division="La Liga")
    one_club(order, table, None, c)
    assert [o["team"] for o in order] == [CHARLTON, PLYMOUTH] and table[1][1] == PLYMOUTH
    from teams import Countries
    c.countries = Countries()
    order, table = [spell(CHARLTON, "Plymouth", 2013, 2014, 0, 0)], [season(PLYMOUTH, "Plymouth U-23", 2013, 2, 0)]
    one_club(order, table, None, c)
    assert order[0]["team"] == CHARLTON and table[0][1] == PLYMOUTH


def test_more_words_than_the_club_has():
    """"MFK Košice" in 2018 is FC Košice, because FC VSS Košice had folded. "Hapoel Katamon Jerusalem" stays what it is. Butragueño's third season in Celaya links another club of that
    town, where nobody else knows him; Yokohama FC were in the second league that year, and the Marinos in the first."""
    c = context()
    c.teams[NEW]["match_names"].add("cesena")
    order, table = [spell(NEW, "FC Cesena", 2018, 2020, 30, 3)], [season(OLD, "MFK Cesena", 2019, 11, 3)]
    one_club(order, table, None, c, {OLD, NEW}, {OLD, NEW})
    assert order[0]["team"] == table[0][1] == NEW
    order, table = [spell(CHARLTON, "Charlton Athletic", 2018, 2020, 30, 3)], [season(PLYMOUTH, "Charlton Athletic Argyle", 2019, 11, 3)]
    one_club(order, table, None, c, {CHARLTON}, {CHARLTON})
    assert order[0]["team"] == CHARLTON and table[0][1] == PLYMOUTH
    for elsewhere, listed, club in ((None, {SC}, SC), (0, {SC}, UVA), (None, {SC, UVA}, UVA)):
        c.fits = lambda t, *_: 2 if t == UVA else elsewhere
        order, table = [spell(SC, "Tochigi SC", 1995, 1998, 91, 29)], [season(SC, "Tochigi SC", 1995, 30, 9), season(UVA, 'rowspan="2" Tochigi', 1997, 31, 10)]
        for r, _ in table:
            r.update(division_page=None, division="Liga MX")
        one_club(order, table, None, c, listed, {SC, UVA})
        assert order[0]["team"] == SC and table[1][1] == club


def test_namesakes_and_slips_of_the_pen():
    c = context()
    def one(order, table, listed, named=(), fits=lambda t, *_: None):
        c.fits = fits
        for r, _ in table:
            r.update(division_page=None, division="Argentine Primera División")
        one_club(order, table, None, c, listed, {*listed, *named})
        return [o["team"] for o in order], [t for _, t in table]
    there = lambda t, *_: 2 if t == PLYMOUTH else 0
    c.teams[PLYMOUTH]["match_names"].add("river")
    c.teams[CHARLTON]["match_names"].add("river montevideo")
    # Giovanni González: all his years at River Plate Montevideo stand under River Plate of Argentina in the table, where he went much later
    assert one([spell(CHARLTON, "River Montevideo", 2014, 2017, 66, 3), spell(PLYMOUTH, "River", 2026, 2026, 1, 0)], [season(PLYMOUTH, "River", 2014, 30, 1), season(PLYMOUTH, "River", 2015, 36, 2)],
               {CHARLTON, PLYMOUTH}, fits=there) == ([CHARLTON, PLYMOUTH], [CHARLTON, CHARLTON])
    # Sebastián Ribas: the same, and he never was in Argentina; in one country the league tells (Gonzalo Jara at Oliveirense)
    for land, club in ((77, CHARLTON), (21, PLYMOUTH)):
        c.teams[CHARLTON]["country"] = land
        assert one([spell(CHARLTON, "River Montevideo", 2016, 2016, 10, 1)], [season(PLYMOUTH, "River", 2016, 10, 1)], {CHARLTON}, {PLYMOUTH}, there) == ([club], [club])
    c = context()
    # Paul Scholes: "Royston Town" in the box, "Royton Town" in the table, neither with a link
    c.teams[UVA] = {"id": UVA, "title": None, "label": "Plymouth Argile", "kind": "club", "country": 21, "page": None, "box": "name", "match_names": {"plymouth argile"}}
    for known, club in (((), UVA), ({PLYMOUTH}, PLYMOUTH)):
        assert one([spell(PLYMOUTH, "Plymouth Argyle", 2018, 2018, 2, 0)], [season(UVA, "Plymouth Argile", 2018, 2, 0)], known, fits=lambda t, *_: 0 if t == PLYMOUTH else None) == ([club], [club])
    # Jonathan Moya: "FC Angang" is Anyang in the second of his two spells there; the row before belongs to the first one
    c.teams[UVA].update(label="FC Xyz", match_names={"fc xyz"})
    assert one([spell(SC, "Tochigi SC", 2021, 2021, 28, 13), spell(SC, "Tochigi SC", 2022, 2023, 35, 14)], [season(SC, "Tochigi SC", 2021, 28, 13), season(UVA, "FC Xyz", 2022, 30, 9), season(UVA, "FC Xyz", 2023, 5, 5)],
               {SC}) == ([SC, SC], [SC, SC, SC])


def test_the_box_writes_one_club_twice():
    c = context()
    def one(order, table, listed, named=()):
        one_club(order, table, None, c, listed, {*listed, *named})
        return [o["team"] for o in order], [t for _, t in table]
    # Bogdan Țîru: nine years at Viitorul, which the box gives to Farul, his later club; the category knows both. With one spell only, each club has forgotten the other
    later = spell(PLYMOUTH, "Plymouth Argyle", 2024, 2026, 50, 2)
    assert one([spell(PLYMOUTH, "Plymouth Argyle", 2011, 2020, 151, 6), later], [season(CHARLTON, "Charlton Athletic", 2010, 100, 6), season(CHARLTON, "Charlton Athletic", 2019, 51, 0), season(PLYMOUTH, "Plymouth Argyle", 2024, 50, 2)],
               {PLYMOUTH, CHARLTON}) == ([CHARLTON, PLYMOUTH], [CHARLTON, CHARLTON, PLYMOUTH])
    assert one([spell(PLYMOUTH, "Plymouth Argyle", 2011, 2020, 151, 6)], [season(CHARLTON, "Charlton Athletic", 2010, 100, 6), season(CHARLTON, "Charlton Athletic", 2019, 51, 0)], {PLYMOUTH, CHARLTON}) == ([PLYMOUTH], [CHARLTON, CHARLTON])
    # Licá: half a season at Belenenses and then three years at B-SAD, which begin in the same year; the matches tell which spell these rows are
    assert one([spell(PLYMOUTH, "Plymouth Argyle", 2018, 2018, 14, 3), spell(PLYMOUTH, "Plymouth Argyle", 2018, 2020, 67, 18)], [season(CHARLTON, "Charlton Athletic", 2017, 14, 3), season(PLYMOUTH, "Plymouth Argyle", 2018, 34, 11), season(PLYMOUTH, "Plymouth Argyle", 2019, 33, 7)],
               {PLYMOUTH, CHARLTON}) == ([CHARLTON, PLYMOUTH], [CHARLTON, PLYMOUTH, PLYMOUTH])


def test_a_row_for_a_club_nobody_knows_him_at():
    c = context()
    def one(order, table, listed, named=()):
        one_club(order, table, None, c, listed, {*listed, *named})
        return [o["team"] for o in order], [t for _, t in table]
    # Lucas Mineiro: three games for Cerezo Osaka, which the table gives to Gamba Osaka. Few matches are enough when nobody else knows him at the club of the table
    for named, club in (((), PLYMOUTH), ({CHARLTON}, CHARLTON)):
        assert one([spell(PLYMOUTH, "Plymouth Argyle", 2020, 2020, 3, 0)], [season(CHARLTON, "Charlton Athletic", 2020, 3, 0)], {PLYMOUTH}, named) == ([PLYMOUTH], [club])
    assert one([spell(PLYMOUTH, "Plymouth Argyle", 2020, 2020, 3, 0)], [season(CHARLTON, "Charlton Athletic", 2020, 3, 0)], ()) == ([PLYMOUTH], [CHARLTON])      # nobody knows him at either
    # Kazune Kubota: 26 matches in the box and 25 in the table; with two or more between them, they are two clubs
    for apps, club in ((26, PLYMOUTH), (27, CHARLTON)):
        assert one([spell(PLYMOUTH, "Plymouth Argyle", 2019, 2019, apps, 0)], [season(CHARLTON, "Charlton Athletic", 2019, 25, 0)], {PLYMOUTH}) == ([PLYMOUTH], [club])
    # Topi Keskinen: "SavU" in the box and "Savilahden Urheilijat" in the table, neither with a page
    for t, name in ((UVA, "Savu"), (77, "Savilahden Urheilijat")):
        c.teams[t] = {"id": t, "title": None, "label": name, "kind": "club", "country": 21, "page": None, "box": "name", "match_names": {name.lower()}}
    assert one([spell(UVA, "SavU", 2020, 2020, 3, 0)], [season(77, "Savilahden Urheilijat", 2020, 3, 0)], ()) == ([UVA], [UVA])
    # Yuta Kinowaki: "Kyoto Shiko" has no page and plays in an amateur league; the box and a category say Kyoto Sanga. Nobody can tell, so both stay
    c.teams[77].update(label="Kyoto Shiko", match_names={"kyoto shiko"})
    c.fits = lambda t, *_: 0 if t == PLYMOUTH else None
    row = season(77, "Kyoto Shiko", 2015, 3, 1)
    row[0].update(division_page=None, division="Kansai Soccer League")
    assert one([spell(PLYMOUTH, "Plymouth Argyle", 2015, 2015, 3, 1)], [row], {PLYMOUTH}) == ([PLYMOUTH], [77])


def test_a_match_filed_under_the_other_side():
    c = context()
    c.tm_team = {1: CHARLTON, 2: PLYMOUTH}
    def row(club, date, apps=1, rival=None):
        return {"club_id": club, "season": int(date[:4]) - (date[5:7] < "07"), "apps": apps, "first_date": date, "last_date": date, "rival": rival}
    def out(rows, order=(), known=(), moves=(), squads=()):
        return other_side({"seasons": rows, "squads": list(squads), "moves": [{"to_club_id": a, "from_club_id": b} for a, b in moves]}, order, set(known), c)
    here = spell(PLYMOUTH, "Plymouth Argyle", 2019, 2020, 31, 1)
    salisu = [row(1, "2019-01-09", rival=2), row(2, "2019-01-15", rival=1)]
    assert out(salisu, [here], {PLYMOUTH}) == {1}
    # somebody else knows him there, a transfer leads there, he played there more often, or against others too
    assert out(salisu, [here], {PLYMOUTH, CHARLTON}) == out(salisu, [here], {PLYMOUTH}, [(1, 9)]) == out([row(1, "2019-01-09", 3, 2)], [here], {PLYMOUTH}) == out([row(1, "2019-01-09", 2)], [here], {PLYMOUTH}) == set()
    # his page has him elsewhere before and after: a namesake. Not when the other club's second team was his
    renato = [row(1, "2013-02-17", rival=5)]
    flamengo = spell(PLYMOUTH, "Plymouth Argyle", 2012, 2015, 40, 3)
    assert out(renato, [flamengo], {PLYMOUTH}) == {1} and out(renato, [spell(PLYMOUTH, "Plymouth Argyle", 2012, 2013, 40, 3)], {PLYMOUTH}) == {1}
    assert out(renato, [spell(PLYMOUTH, "Plymouth Argyle", 2013, 2015, 40, 3)], {PLYMOUTH}) == set()                # he may have come there from this one
    c.teams[UVA]["parent"] = CHARLTON
    assert out(renato, [flamengo], {PLYMOUTH, UVA}) == set()
    # nobody has a page for him: the matches before and after tell, and one of them alone doesn't
    assert out([row(2, "2018-11-01"), row(1, "2018-12-01", rival=2), row(2, "2019-02-01")]) == {1} and out([row(2, "2018-11-01"), row(1, "2018-12-01", rival=2)]) == set()
    # only on the bench: the same, but never because of a namesake
    assert out([], [here], {PLYMOUTH}, squads=[row(1, "2019-01-09", None, 2)]) == {1} and out([], [flamengo], {PLYMOUTH}, squads=[row(1, "2013-02-17", None, 5)]) == set()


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
    assert [c.tm_club(2423, y) for y in (2010, 2017, 2019, 2025, None)] == [BELENENSES, BELENENSES, BSAD, BELENENSES, BELENENSES]         # B-SAD lived from 2018 to 2024
    tm = {"seasons": [{"club_id": 2423, "season": "2018", "apps": 20}, {"club_id": 2423, "season": "2019", "apps": 9}]}
    order = [spell(BELENENSES, "Belenenses", 2018, 2020)]
    one_club(order, [], tm, c)
    assert order[0]["team"] == BSAD
    half = {"seasons": [{"club_id": 2423, "season": "2017", "apps": 14}, *tm["seasons"]]}
    order = [spell(BELENENSES, "Belenenses", 2018, 2018), spell(BSAD, "B-SAD", 2018, 2020)]                # Licá came in January and stayed when the club split
    one_club(order, [], half, c)
    assert [o["team"] for o in order] == [BELENENSES, BSAD]
    order = [spell(BELENENSES, "Belenenses", 2016, 2018), spell(BELENENSES, "Belenenses", 2018, 2020)]
    one_club(order, [], half, c)
    assert [o["team"] for o in order] == [BELENENSES, BSAD]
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


def test_wikidata_positions_mean_what_their_names_say():
    """The centre-back was read as a forward: Sergio Ramos and Paolo Maldini stood among the forwards of Spain and Italy."""
    from pages import positions
    from people import WD_POSITION
    names = {"Q201330": "goalkeeper", "Q336286": "defender", "Q268258": "centre-back", "Q90173132": "full-back", "Q193592": "midfielder", "Q280658": "forward"}      # as Wikidata had them on 1 January 2027
    assert set(names) == set(WD_POSITION)
    for q, name in names.items():
        assert positions(name)[0] == WD_POSITION[q], name


def test_a_second_position_as_goalkeeper_needs_more_than_one_remark():
    from people import doubtful_keeper
    assert doubtful_keeper(["Midfielder", "Goalkeeper", "Forward"], {"Midfielder": "WCT", "Goalkeeper": "D", "Forward": "D"}) == ["Goalkeeper"]      # Enzo Pérez
    assert doubtful_keeper(["Goalkeeper", "Forward"], {"Goalkeeper": "WCD", "Forward": "CD"}) == []                                                    # Jorge Campos
    assert doubtful_keeper(["Goalkeeper", "Forward"], {"Goalkeeper": "WCD", "Forward": "W"}) == []
    assert doubtful_keeper(["Goalkeeper", "Defender"], {"Goalkeeper": "WDT", "Defender": "C"}) == ["Defender"]
    assert doubtful_keeper(["Defender", "Midfielder"], {"Defender": "WCD", "Midfielder": "D"}) == []


def figures(**rows):
    """Evidence as career() gives it: W=[(team, matches, goals)], D=[...]."""
    from people import Evidence
    ev = {}
    for src, x in rows.items():
        for team, apps, goals in x:
            e = ev.setdefault(team, Evidence(team))
            e.src.add(src)
            (e.spells if src == "W" else e.wd).append({"apps": apps, "goals": goals})
    return ev


def goals_after(pos, born=1960, **rows):
    from people import Issues, clean_goals
    ev = figures(**rows)
    clean_goals(ev, pos, born, 1, Issues())
    return [s["goals"] for e in ev.values() for s in e.spells + e.wd]


def test_goals_let_in_are_not_goals_scored():
    assert goals_after("Goalkeeper", D=[(1, 79, 92), (2, 1, 4), (3, 5, 0), (4, 20, 9)]) == [None, None, 0, None]                 # Stefano Visi: only Wikidata says so
    assert goals_after("Goalkeeper", D=[(1, 34, 1), (2, 235, 13)]) == [1, 13]                                                  # nobody lets in so few: Kjell Kaspersen and Philippe Vande Walle did score
    assert goals_after(None, D=[(1, 178, 172), (2, 30, 12), (3, 115, 121)]) == [None] * 3                                       # Giacomo Zunico: nobody says what he played, the figures do
    assert goals_after(None, D=[(1, 120, 40), (2, 30, 12)]) == [40, 12]                                                       # a forward without a position
    assert goals_after("Goalkeeper", W=[(1, 20, 11), (2, 112, 1), (3, 16, 7)]) == [11, 1, 7]                                   # René Higuita did
    assert goals_after("Goalkeeper", W=[(1, 266, 36), (2, 122, 0)], D=[(1, 266, 36)]) == [36, None, 0]                         # so did José Luis Chilavert
    assert goals_after("Goalkeeper", W=[(1, 50, 41)]) == [None]
    assert goals_after(None, D=[(1, 92, 99), (2, 210, 0)]) == [None, 0]                                                         # Bruno Fornasaro


def test_clean_sheets_are_not_goals():
    from people import Issues, clean_goals
    def after(box, table):
        ev = figures(W=[(1, 90, box)])
        ev[1].seasons += [{"league_apps": 30, "league_goals": a, "apps": 35, "goals": b} for a, b in table]
        clean_goals(ev, "Goalkeeper", 1969, 1, Issues())
        return [(r["league_goals"], r["goals"]) for r in ev[1].seasons]
    assert after(0, [(0, 10), (0, 15), (0, 5)]) == [(0, None)] * 3                # Shaka Hislop at Newcastle United and West Ham United
    assert after(12, [(5, 6), (4, 4), (3, 4)]) == [(5, 6), (4, 4), (3, 4)]        # Rogério Ceni


def test_goals_nobody_can_have_scored():
    assert goals_after("Midfielder", 1983, W=[(1, 106, 194), (2, 37, 1)]) == [None, 1]                                          # Rosinei at Corinthians: two figures in one
    assert goals_after("Forward", 1940, W=[(1, 583, 569)]) == [569]                                                           # Pelé
    assert goals_after("Forward", 1981, W=[(1, 239, 490)]) == [None]
    assert goals_after("Midfielder", 1892, W=[(1, 142, 150)]) == [150]                                                        # before the war a midfielder could
    assert goals_after("Defender", 1981, W=[(1, 99, 99), (2, 99, 99), (3, 99, 99), (4, 12, 1)]) == [None, None, None, 1]        # somebody filled in the box


def judged(known=10, seasons={}, apps=37, quiet=True, start=2014, end=2016, more=None, listed=(), fame=3, unlinked={}, no_page={}, still=False, shown=None):
    import types
    from people import Evidence, Issues, judge
    ctx = types.SimpleNamespace(teams={1: {"kind": "club", "known": known, "match_names": {"a"}}}, tm_season=seasons, tm_caps={}, on_tm=set(), all_listed=set(listed), unlinked=unlinked, no_page=no_page, today="2026-12-01",
                                named=lambda name, t: name.lower() in ctx.teams[t]["match_names"])
    e = Evidence(1)
    e.src |= {"W", *(more or ())}
    e.spells.append({"team": 1, "start": start, "end": end, "open": still, "loan": False, "apps": apps, "goals": 0, "note": None, "shown": shown, **({"quiet": True} if quiet else {})})
    return [r["has_played"] for r in judge(1, {"title": "Dom Sullivan (footballer)", "senior": e.spells, "national": []}, {1: e}, ctx, Issues(), fame=fame)]


def test_a_club_that_only_the_career_box_names():
    """Nicolás Vikonis never played for Real Madrid, nor Nathan Taylor for Barcelona: somebody changed their pages."""
    all_there = {(1, y): "all" for y in range(2013, 2017)}
    assert judged() == [True]                                          # an ordinary club: most such rows are right
    assert judged(known=150) == []                                     # a famous one, and the page's text doesn't name it
    assert judged(known=150, quiet=False) == [True]
    assert judged(known=150, more="C") == [True]                       # a category or another source does
    assert judged(known=150, start=1923, end=1928) == [True]           # Billy Armfield of Aston Villa: short pages about old players leave things out
    assert judged(known=150, apps=None) == [False]                     # he was there, in the youth team or the reserves
    assert judged(seasons=all_there) == []                             # every line-up of those years is known, and he is in none
    assert judged(listed=[(1, 2014)]) == [] and judged(listed=[(1, 2014)], more="D") == [True]      # Manchester United's list has everybody, but no Tony Hall
    assert judged(listed=[(1, 2014)], unlinked={1: {"sullivan"}}) == [True]                       # Manchester City's list calls him Dominic, without a link
    assert judged(listed=[(1, 2014)], unlinked={1: {"dom sullivan"}}) == [True] and judged(listed=[(1, 2014)], unlinked={1: {"john sullivan"}}) == []       # the link there leads to a namesake
    assert judged(seasons=all_there, more="C") == [True]               # the line-ups miss a few men (Sergio Agüero at Barcelona)
    assert judged(seasons=all_there, quiet=False) == [] and judged(seasons=all_there, quiet=False, fame=52) == [True]      # Nacer Chadli did come back to Standard Liège
    assert judged(seasons=all_there, apps=None) == [False]             # in the squad, never on the pitch
    assert judged(seasons={(1, y): "all" for y in range(2011, 2017)}, start=2012, end=2013) == [True]      # he may have played in the spring of 2012, before the records begin
    assert judged(known=150, start=1983, end=1983, apps=1, no_page={1: [("Dominic Sullivan", 1983)]}) == [True]           # the list has him in that year
    assert judged(known=150, start=1983, end=1983, apps=1, no_page={1: [("Dominic Sullivan", 1951), ("Con Sullivan", 1983)]}) == []


def test_a_debut_after_the_match_records_end():
    """Javison Idele has been Atalanta's since 2025 and played his first match in October 2026; the copy of the line-ups ends in July."""
    from people import NOW
    all_there = {(1, y): "all" for y in range(2013, NOW)}
    now = dict(seasons=all_there, start=NOW - 1, end=None, still=True)
    assert judged(**now, quiet=False, apps=1) == [True] and judged(**now, quiet=False, apps=0) == [False]
    assert judged(**now, quiet=False, apps=60) == []                   # too many for one autumn
    assert judged(**now, apps=1) == []                                 # the text of his page doesn't name the club
    assert judged(**now, quiet=False, apps=8, shown="A") == [True] and judged(**now, quiet=False, apps=8, shown="Young Reds A") == []       # Wilkims Ochieng's box links Antwerp's young side to the first team


def test_a_club_written_over_another():
    """Somebody changed Puebla to Real Madrid in the career box of Nicolás Vikonis. His page is still in the category of Puebla's players."""
    import types
    from people import Evidence, Issues, judge
    club = lambda name, known=10: {"kind": "club", "known": known, "match_names": {name}}
    ctx = types.SimpleNamespace(teams={1: club("real madrid", 150), 2: club("puebla"), 3: club("necaxa")}, tm_season={}, tm_caps={}, on_tm=set(), all_listed=set(), unlinked={}, no_page={}, today="2026-12-01")
    def clubs(*named, apps=79):
        ev = {1: Evidence(1), **{t: Evidence(t) for t in named}}
        ev[1].src.add("W")
        ev[1].spells.append({"team": 1, "start": 2018, "end": 2020, "open": False, "loan": False, "apps": apps, "goals": 0, "note": None, "quiet": True})
        for t in named:
            ev[t].src.add("C")
        return [(r["team_id"], r["has_played"]) for r in judge(1, {"title": "Nicolás Vikonis", "senior": ev[1].spells, "national": []}, ev, ctx, Issues(), fame=10)]
    assert clubs(2) == [(2, None)] and clubs() == []
    assert clubs(2, 3) == []                                           # two such clubs: nobody can tell
    assert clubs(2, apps=None) == [(1, False)]                         # nothing wrong in the box: a category alone isn't enough


def test_exact_positions():
    from pages import roles
    assert roles("Left back/CB") == ["Left-back", "Centre-back"] and roles("Centre-Back") == roles("central defender") == roles("Center back") == ["Centre-back"]
    assert roles("Defender, midfielder") == roles("Goalkeeper") == roles(None) == []
    assert roles("Left/right-back, winger") == ["Left-back", "Right-back", "Winger"] and roles("Right and left winger") == ["Right winger", "Left winger"]
    assert roles("Left wing-back") == ["Left wing-back"] and roles("Wing half, inside-left") == ["Wing half", "Inside left"] and roles("Left half") == ["Left half"]
    assert roles("[[Midfielder#Defensive midfielder|Defensive midfielder]]") == ["Defensive midfielder"] and roles("Central Midfield") == ["Central midfielder"] and roles("Attacking Midfield") == ["Attacking midfielder"]
    assert roles("Centre-Forward") == roles("Striker") == roles("ST") == ["Striker"] and roles("Second striker, striker") == ["Second striker", "Striker"]
    assert roles("Goalkeeper, winger", ["Goalkeeper"]) == [] and roles("Full-back", ["Defender"]) == ["Full-back"] and roles("Winger", ["Midfielder"]) == ["Winger"]


def test_caps_nobody_can_have():
    import types
    from people import Evidence, Issues, judge
    ctx = types.SimpleNamespace(teams={1: {"kind": "national", "match_names": set()}}, tm_season={}, tm_caps={}, on_tm=set(), all_listed=set(), today="2026-12-01")
    def caps(n, a, b):
        e = Evidence(1)
        e.src |= {"W", "C"}
        e.spells.append({"team": 1, "start": a, "end": b, "open": False, "loan": False, "apps": n, "goals": 0, "note": None})
        return judge(1, {"senior": [], "national": e.spells}, {1: e}, ctx, Issues())[0]["league_appearances"]
    assert caps(234, 2005, 2012) is None                               # Neville Stanton of Guyana
    assert caps(137, 1976, 1990) == 137 and caps(50, 1993, 1994) == 50


def test_a_guest_in_the_war():
    """Eddie Hapgood played for Chelsea as a guest in 1944. His career box doesn't say so, but a category does."""
    import types
    from people import Evidence, Issues, judge
    ctx = types.SimpleNamespace(teams={1: {"kind": "club", "title": "Chelsea F.C.", "match_names": {"chelsea"}}}, tm_season={}, tm_caps={}, on_tm=set(), all_listed=set(), unlinked={}, no_page={}, today="2026-12-01")
    def there(start, cats, more=""):
        e = Evidence(1)
        e.src |= {"W", *more}
        e.spells.append({"team": 1, "start": start, "end": start, "open": False, "loan": False, "apps": 2, "goals": 0, "note": None})
        return bool(judge(1, {"title": "Eddie Hapgood", "senior": e.spells, "national": [], "cats": cats}, {1: e}, ctx, Issues()))
    guest = ["English men's footballers", "Chelsea F.C. wartime guest players"]
    assert not there(1944, guest) and not there(None, guest) and there(1944, ["Arsenal F.C. wartime guest players"]) and there(1944, [])
    assert there(1936, guest) and there(1944, guest, "C")              # he was also there in peace


@pytest.mark.parametrize("lead, game", [
    ("João Victor Saraiva (born 22 January 1977), better known as Madjer, is a Portuguese retired beach soccer player. He played football for fun.", "beach soccer"),
    ("Alessandro Rosa Vieira (born 8 June 1977), known as Falcão, is a Brazilian retired professional futsal player, often regarded as the greatest.", "futsal"),
    ("Michal Belej is a Czech futsal player and former footballer who plays for Tango Brno.", None),
    ("Omar Fonstad el Ghaouti is a Norwegian futsal player and football striker who plays for Råde.", None),
    ("Éric Cantona (born 24 May 1966) is a French actor and former professional footballer. He later played beach soccer.", None),
    ("", None), (None, None)])
def test_players_of_a_smaller_game(lead, game):
    from people import small_game
    assert small_game({"lead": lead}) == game and small_game(None) is None


def test_a_big_clubs_futsal_team_is_not_the_club():
    """Madjer played beach soccer for Roma, and Falcão futsal for Atlético Mineiro. Falcão's half a year at São Paulo was football: the club's own category has him."""
    import types
    from people import Evidence, Issues, judge
    teams = {i: {"kind": kind, "title": title, "match_names": {title.lower()}} for i, kind, title in ((1, "club", "AS Roma"), (2, "club", "São Paulo FC"), (3, "other", "Sporting CP (futsal)"), (4, "national", "Brazil national football team"))}
    ctx = types.SimpleNamespace(teams=teams, tm_season={}, tm_caps={}, on_tm=set(), all_listed=set(), unlinked={}, no_page={}, today="2026-12-01")
    def clubs(lead, src, note=None):
        ev = {}
        for t, marks in src.items():
            ev[t] = e = Evidence(t)
            e.src |= set(marks)
            e.spells.append({"team": t, "start": 2010, "end": 2011, "open": False, "loan": False, "apps": 30, "goals": 3, "note": note})
        rows = judge(1, {"title": "X", "lead": lead, "senior": [s for e in ev.values() for s in e.spells], "national": [], "cats": []}, ev, ctx, Issues())
        return {r["team_id"] for r in rows}, {t: e.spells[0]["note"] for t, e in ev.items()}
    futsal, both = "He is a Brazilian futsal player.", "He is a Brazilian futsal player and footballer."
    assert clubs(futsal, {1: "WD", 2: "WCD", 3: "W", 4: "W"}) == ({2, 3}, {1: "futsal", 2: None, 3: None, 4: "futsal"})
    assert clubs(both, {1: "WD", 2: "WCD", 3: "W"})[0] == {1, 2, 3}
    assert clubs(futsal, {1: "W", 2: "WC", 4: "WC"})[0] == {1, 2, 4}                        # a footballer first, whatever his page calls him
    assert clubs(both, {1: "W"}, "beach soccer")[0] == set()                                # "AS Roma (beach soccer)" in his box
    assert clubs(both, {1: "WD"}, "res.")[0] == clubs(both, {1: "W"}, "B team")[0] == set()  # Marcin Adamski, on trial with Ipswich Town's reserves
    assert clubs(both, {1: "WSCD"}, "res.")[0] == clubs(both, {1: "WD"}, "army")[0] == clubs(both, {1: "W"}, "amateur")[0] == {1}


@pytest.mark.parametrize("box, sure", [
    ([(128, 16), (42, 0), (19, 2), (46, 7), (2, 1)], True),                                 # Christian Patiño, a forward whose page calls him a goalkeeper
    ([(200, 0), (100, 1)], False), ([(80, 95), (60, 70)], False), ([(None, None)], False), ([], False)])
def test_goals_no_goalkeeper_scores(box, sure):
    from people import scores_too_often
    assert scores_too_often({"senior": [{"apps": a, "goals": g} for a, g in box], "national": None}) == sure


def test_a_university_that_the_page_only_names():
    """Kosuke Kimura of Japan played for the "Western Illinois Leathernecks", without a link. Trinity College may be the one in Dublin."""
    from build import join_colleges
    from titles import ONLY_A_NAME
    team = lambda kind, title, country, label=None: {"kind": kind, "title": title, "country": country, "label": label}
    teams = {1: team("college", "Western Illinois Leathernecks men's soccer", 30), 2: team("college", "Trinity College soccer", 30), 3: team("club", None, None, "Towson Tigers"), ONLY_A_NAME + 5: team("club", None, None, "Trinity College"),
             ONLY_A_NAME + 6: team("college", None, None, "Hosei University"), 7: team("club", "Hosei University F.C.", 17), 8: team("college", "Durham University A", 1), 9: team("college", "Durham University A football", 1)}
    spell = lambda pid, name, college=1, t=None: (pid, 1, t, name, 2003, 2006, college)
    rows = [spell(100, "Western Illinois Leathernecks"), spell(100, "Trinity College"), spell(200, "Trinity College"), spell(100, "Hosei University"), spell(100, "Hosei University", 0), spell(300, "Durham University A"), spell(200, "Elsewhere Eagles")]
    assert join_colleges(teams, lambda t: teams[t]["title"] or teams[t]["label"], rows, {100: 17, 200: 30, 300: 1}) == 3
    assert [r[2] for r in rows] == [1, None, 2, ONLY_A_NAME + 6, None, None, None]
    assert teams[3]["kind"] == "club" and teams[ONLY_A_NAME + 5]["kind"] == "college"


def test_ages_that_cannot_be():
    """Wikidata lists boys of Athletic Bilbao's academy from the day they joined at ten, and coaches as if they played at 46. A player who started at 8 has a slip in his years."""
    from people import Evidence, Issues, judge
    ctx = types.SimpleNamespace(teams={1: {"kind": "club", "title": "Athletic Bilbao", "match_names": {"athletic bilbao"}}}, tm_season={}, tm_caps={}, on_tm=set(), all_listed=set(), unlinked={}, no_page={}, today="2026-12-01")
    def row(born, start, src="D", apps=None, end=None, box=None, listed=None):
        e = Evidence(1)
        e.src |= set(src)
        if "D" in src:
            e.wd.append({"start": start, "end": end, "apps": apps, "goals": None, "start_date": None, "end_date": None, "loan": False})
        if box:
            e.spells.append({"team": 1, "start": box, "end": None, "open": False, "loan": False, "apps": 20, "goals": 0, "note": None})
        return next(iter(judge(1, {"title": "X", "senior": e.spells, "national": [], "cats": []} if box else None, {1: e}, ctx, Issues(), born=born)), None)
    assert row(1993, 2003) is None and row(1969, 2016) is None and row(1993, 2007, end=2011) is None
    assert row(1887, 1897, end=1921)["first_year"] is None                                 # Josef Glaser was at Freiburger FC from boyhood until he was 34
    assert row(1993, 2003, "CD") and row(1993, 2011) and row(1969, 2016, apps=1) and row(1975, 2016)["first_year"] == 2016
    assert row(1990, 2008, "WD", box=1998)["first_year"] == 2008 and row(1990, None, "W", box=1998)["first_year"] is None and row(1990, None, "W", box=2006)["first_year"] == 2006


def test_the_season_of_the_number_in_the_box():
    """Mattia Cassani's page still gives him Bari's 15, and he stopped in 2018. Ronaldinho, 46, did take Ravenna's 10 in 2026."""
    from build import number_from
    from titles import NOW
    page = lambda update=None: {"ts": f"{NOW}-10-30T05:45:11Z", "club_update": update}
    row = lambda first, last: {"first_year": first, "last_year": last}
    assert number_from(row(2016, 2018), page(), 1983) == "2018-03-01" and number_from(row(2020, NOW), page(), 1990) == f"{NOW}-03-01"
    assert number_from(row(NOW, NOW), page(), 1990)[:7] == f"{NOW}-10" and number_from(row(2022, None), page("2024-05-01"), 1999)[:7] == f"{NOW}-10"
    assert number_from(row(2005, None), page("2011-03-15"), 1970) == "2011-03-15" and number_from(row(2005, None), page(), 1970) is None
    assert number_from(row(NOW, None), page(f"{NOW}-11-15"), 1980)[:7] == f"{NOW}-10"


def test_internationals_that_only_one_source_names():
    """Brazil's student team at the Universiade, Italy's under-21s and men who were only called up stand on some pages as if they had played for the national team."""
    import types
    from people import Evidence, Issues, judge
    def played(src, apps, year=2017, listed=(), team="Brazil", box=True, unlinked={}, kind="national"):
        ctx = types.SimpleNamespace(teams={1: {"kind": kind, "title": f"{team} national football team", "match_names": set()}}, tm_season={}, tm_caps={}, on_tm=set(), all_listed=set(listed), unlinked=unlinked, no_page={}, today="2026-12-01")
        e = Evidence(1)
        e.src |= set(src)
        row = {"team": 1, "start": year, "end": year, "open": False, "loan": False, "apps": apps, "goals": 0, "note": None}
        (e.spells if "W" in src else e.wd).append(row)
        rows = judge(1, {"title": "Dudu Pacheco", "senior": [{}], "national": e.spells} if box else None, {1: e}, ctx, Issues())
        return rows[0]["has_played"] if rows else "not there"
    assert played("W", 5, listed=[(1, 2017)]) == "not there"           # everybody else of those years is in the country's list
    assert played("WC", 5, listed=[(1, 2017)]) is played("W", 5, year=2022, listed=[(1, 2017)]) is played("W", 5, listed=[(1, 2017)], unlinked={1: {"pacheco"}}) is True
    assert played("D", 1, listed=[(1, 2017)]) is True                  # Ramiro of Brazil
    assert played("W", None, listed=[(1, 2017)]) is played("W", 0) is False                     # called up, never on the pitch
    assert played("W", None) is None                                   # Hassan Hamdy of Egypt: his page doesn't say how often
    assert played("D", None) is False                                  # Steve Holland of England: his own page would say so
    assert played("D", None, box=False) is None                        # Gunnar Rydberg of Sweden, who has no page
    assert played("D", None, kind="national youth") is None            # pages often leave the youth teams out
    assert played("WD", 4, year=1956, team="Ukraine") == "not there" and played("WD", 4, year=1992, team="Ukraine") is True     # the Ukrainian side at the Spartakiad
