from collections import Counter, defaultdict
from types import SimpleNamespace

from context import SIDE
from standings import final_places, read_standings, read_table_page
from test_leagues import Titles


def clubs(t):
    return [(c[0], c[1]) for c in t["clubs"]]


def test_the_table_of_one_league():
    """The order of the table, the places that are shared, and the marks behind a name."""
    r = read_standings("""{{Infobox football league season
| competition = [[La Liga|Primera División]]
| season = 1965–66
}}
==League table==
{{#invoke:sports table|main|style=WDL
|team1=ATM|name_ATM=[[Atlético Madrid]] {{small|(C)}}
|team2=RMA|name_RMA=[[Real Madrid CF|Real Madrid]]
|team3=ZAR|pos_ZAR=2|name_ZAR={{flagicon|ESP}} [[Real Zaragoza|Zaragoza]] (R)
|win_ATM=18|draw_ATM=8|loss_ATM=4
}}
===Results===
{{#invoke:sports results|main|team1=ATM|team2=RMA|team3=ZAR|name_ATM=Atlético|name_RMA=Real Madrid|name_ZAR=Zaragoza}}
""")
    assert [(t["kind"], t["doubt"]) for t in r] == [("table", 0), ("grid", 1)]
    assert r[0]["box"] == ["La Liga", "Primera División"]
    assert r[0]["clubs"] == [["Atlético Madrid", "Atlético Madrid", 1, None], ["Real Madrid CF", "Real Madrid", 2, None], ["Real Zaragoza", "Zaragoza", 2, None]]


def test_one_page_with_several_divisions():
    r = read_standings("""{{Infobox football league season | competition = [[The Football League]] | season = 1950–51}}
==First Division==
{{Infobox football league season | competition = [[Football League First Division|First Division]] }}
{{#invoke:Sports table|main|team_order=TOT, MUN, BLP
|name_TOT=[[Tottenham Hotspur F.C.|Tottenham Hotspur]]|name_MUN=[[Manchester United F.C.|Manchester United]]|name_BLP=[[Blackpool F.C.|Blackpool]]}}
==Third Division==
{{Infobox football league season | competition = Football League Third Division }}
{{#invoke:Sports table|main|team_order=NTG, NOR, REA|name_NTG=[[Nottingham Forest F.C.|Nottingham Forest]]|name_NOR=[[Norwich City F.C.|Norwich City]]|name_REA=Reading}}
""")
    assert [(t["at"], t["box"]) for t in r] == [(["First Division"], ["Football League First Division", "First Division"]), (["Third Division"], [None, "Football League Third Division"])]
    assert clubs(r[1])[-1] == (None, "Reading")


def test_a_list_of_clubs_and_what_is_no_list():
    """The grounds stand beside the clubs. Play-offs, top scorers and last year's relegated clubs say nothing about who was in the league."""
    r = read_standings("""{{Infobox football league season | competition = [[Serie A]] }}
==Teams==
===Stadiums and locations===
{| class="wikitable"
! Team !! Location !! Stadium !! Capacity
|-
| Atalanta || [[Bergamo]] || [[Stadio Atleti Azzurri d'Italia]] || 21,300
|-
| [[Bologna FC 1909|Bologna]] || [[Bologna]] || [[Stadio Renato Dall'Ara]] || 38,279
|-
| Cagliari || [[Cagliari]] || [[Sardegna Arena]] || 16,233
|}
==Relegation play-off==
{{#invoke:sports table|main|team1=A|team2=B|team3=C|name_A=[[US Lecce|Lecce]]|name_B=[[Calcio Como|Como]]|name_C=[[AC Monza|Monza]]}}
==Top goalscorers==
{| class="wikitable"
! Rank !! Player !! Club !! Goals
|-
| 1 || [[Fabio Quagliarella]] || [[UC Sampdoria|Sampdoria]] || 26
|-
| 2 || [[Duván Zapata]] || [[Atalanta BC|Atalanta]] || 23
|-
| 3 || [[Krzysztof Piątek]] || [[AC Milan|Milan]] || 22
|}
""")
    assert sorted((t["kind"], t["doubt"], len(t["clubs"])) for t in r) == [("list", 0, 3), ("table", 2, 3)]
    assert next(t for t in r if t["kind"] == "list")["clubs"][1] == ["Bologna FC 1909", "Bologna", None, "Stadio Renato Dall'Ara"]


def test_a_plain_table_and_a_list_with_bullets():
    r = read_standings("""{{Infobox football league season | competition = [[Allsvenskan]] }}
==Final table==
{| class="wikitable"
! Pos !! Team !! Pld !! W !! Pts
|-
| 1 || [[Örgryte IS]] || 22 || 15 || 34
|-
| 2 || [[IF Elfsborg]] || 22 || 13 || 32
|-
| 3 || [[Helsingborgs IF]] || 22 || 12 || 29
|}""")
    assert r[0]["kind"] == "table" and [c[2] for c in r[0]["clubs"]] == [1, 2, 3]
    r = read_standings("""{{Infobox football league season | competition = [[Latvian Higher League]] }}
==Participants==
*[[Rīgas FK]]
*[[Riga Vanderer|Rigas Vilki]]
*Olimpija – from Liepāja
==References==
*[https://www.rsssf.org RSSSF]""")
    assert clubs(r[0]) == [("Rīgas FK", "Rīgas FK"), ("Riga Vanderer", "Rigas Vilki"), (None, "Olimpija")]


def test_the_season_of_a_page():
    from build import season_of_page
    assert season_of_page("1965–66 La Liga") == (1965, "1965–66") and season_of_page("1999–2000 Serie A") == (1999, "1999–2000") and season_of_page("1990 Allsvenskan") == (1990, "1990")
    assert season_of_page("Primera División – Clausura 2001", "Apertura 2000") == (2000, "2000–01")
    assert season_of_page("2005 Torneo Finalización", "2005 Apertura") == (2005, "2005") and season_of_page("Serie A") == (None, None)


def table(box, *names, kind="table", doubt=0, at=("League table",)):
    return {"at": list(at), "box": box, "kind": kind, "doubt": doubt, "clubs": [[n, n, i, None] if n.endswith("F.C.") else [None, n, i, None] for i, n in enumerate(names, 1)]}


def builder(pages):
    """A builder that knows three English clubs, the second team of one of them, and three leagues."""
    from build import Builder
    b = Builder.__new__(Builder)
    number = {"Leeds United F.C.": 1, "Everton F.C.": 2, "Stoke City F.C.": 3, "Everton F.C. Reserves": 4, "Derby County F.C.": 5, "Burnley F.C.": 6, "Fulham F.C.": 7}
    teams = {i: {"country": 21, "kind": "reserve" if i == 4 else "club", "match_names": set()} for i in number.values()}
    b.ctx = SimpleNamespace(wd=SimpleNamespace(one=lambda i, prop: None), titles=Titles(), countries=SimpleNamespace(row={21: {"name": "England"}}), teams=teams, team_id=number.get, in_time=lambda t, year, end=None: t, sides={2: [4]}, side_of=lambda t, words: 4, is_side=lambda words, t: bool(SIDE.search(words)), name_of={v: k for k, v in number.items()}.get,
                            usual=lambda k, near, known, year=None: {"burnley": 6, "hampton": 7}.get(k), at_home=lambda *a: None, alike=lambda name, t: name == "Burnley", facts={"competition": pages})
    b.leagues, b.other_leagues = {"Football League First Division": 1, "English Football League": 3, "Lancashire League": 4, "Football League Second Division": 5}, {"Women's League"}
    b.systems, b.unnamed, b.league_kind, b.league_home = {3}, {}, dict.fromkeys(range(1, 6), "league"), dict.fromkeys(range(1, 6), 21)
    b.league_life = {1: (1888, 2003), 5: (1892, 2003)}
    b.league_levels = {1: [(1, 1888, 1991), (2, 1992, 2003)], 4: [(9, None, None)], 5: [(2, 1892, 1991)]}
    b.division_words, b.system_words, b.home_names = {("first division", 21): {1: {1950: 5}}, ("second division", 21): {5: {1950: 5}}}, {}, None
    b.league_titles, b.league_names, b.league_index, b.league_others = {}, {}, defaultdict(list), defaultdict(list)
    b.in_league = defaultdict(set)
    b.league_tables, b.league_grounds, b.club_leagues, b.same_year, b.out = defaultdict(dict), defaultdict(dict), defaultdict(Counter), defaultdict(list), defaultdict(list)
    return b


def page(title, *tables):
    return {"title": title, "fields": {}, "standings": list(tables)}


def test_which_league_a_club_was_in():
    """The box of each part of the page says which division it is, or else its heading does. A club without a link is found by its name when that can't mean another."""
    b = builder([page("1950–51 English Football League", table(["Football League First Division", "First Division"], "Leeds United F.C.", "Everton F.C.", "Burnley", "Hampton", "Derby County F.C.", "Fulham F.C.", at=["First Division"]),
                      table([None, "Football League Second Division"], "Stoke City F.C.", "Bury", "Nobody", at=["Second Division", "Table"]))])
    b.read_tables()
    assert dict(b.league_tables) == {(1, 1950): {1: ("1950–51", 1)}, (2, 1950): {1: ("1950–51", 2)}, (6, 1950): {1: ("1950–51", 3)}, (5, 1950): {1: ("1950–51", 5)}, (7, 1950): {1: ("1950–51", 6)}, (3, 1950): {5: ("1950–51", None)}}


def test_a_second_team_in_a_low_league():
    """"Everton" in the Lancashire League while Everton play in the First Division: their reserves. Play-offs and women's leagues don't count."""
    b = builder([page("1950–51 Football League First Division", table(None, "Everton F.C.", "Leeds United F.C.", "Stoke City F.C."), table(None, "Burnley F.C.", "Fulham F.C.", "Derby County F.C.", doubt=2)),
                 page("1950–51 Lancashire League", table(["Lancashire League", ""], "Everton F.C.", "Bury", "Nobody")), page("1950–51 Women's League", table(None, "Derby County F.C.", "Fulham F.C.", "Burnley F.C."))])
    b.read_tables()
    assert {k: list(v) for k, v in b.league_tables.items() if v} == {(2, 1950): [1], (1, 1950): [1], (3, 1950): [1], (4, 1950): [4]}
    b.league_tables.clear()
    b.ctx.teams[4]["page"] = {"founded": "1984-07-01"}                                     # the reserves of today didn't exist yet
    b.read_tables()
    assert {k: list(v) for k, v in b.league_tables.items() if v} == {(2, 1950): [1], (1, 1950): [1], (3, 1950): [1]}


def test_first_and_second_team_on_one_page():
    """"Everton II" of the second division links to Everton's page, as Everton of the first division do. Both were there (Southampton in the Southern League of 1904–05)."""
    second = table(["Football League First Division", "First Division"], "Derby County F.C.", "Everton F.C.", "Fulham F.C.", at=["First Division", "Table"])
    second["clubs"][1][1] = "Everton II"
    b = builder([page("1950–51 English Football League", table(["Football League First Division", "First Division"], "Leeds United F.C.", "Stoke City F.C.", "Everton F.C.", at=["First Division", "Table"]), second)])
    b.read_tables()
    assert list(b.league_tables[2, 1950]) == list(b.league_tables[4, 1950]) == [1]


def test_the_box_of_another_section():
    """New Zealand's clubs play in three leagues first and then in the "Championship phase". The last box above its table is the one of the Southern League."""
    from build import stray_box
    box = ["Lancashire League", "Lancashire League"]
    first, final = table(box, "Leeds United F.C.", "Stoke City F.C.", at=["Qualifying leagues", "1950 Lancashire League", "Table"]), table(box, "Everton F.C.", "Leeds United F.C.", "Derby County F.C.", "Fulham F.C.", at=["Championship phase", "League table"])
    assert [stray_box(t, [first, final]) for t in (first, final)] == [False, True]
    assert not stray_box(table(box, "Everton F.C."), [table(box, "Everton F.C.")]) and not stray_box(table([None, None], "Everton F.C."), [first])
    b = builder([page("1950 Football League First Division", first, final)])
    b.read_tables()
    assert b.league_tables[2, 1950] == {1: ("1950", 1)} and b.league_tables[1, 1950][1] == ("1950", 2)


def test_a_system_with_one_division():
    """The Football Conference had one division until 2004. Its clubs stand in that division, not in "the system"."""
    b = builder([page("1950–51 English Football League", table(None, "Leeds United F.C.", "Stoke City F.C.", "Everton F.C.")), page("1890–91 English Football League", table(None, "Leeds United F.C.", "Stoke City F.C.", "Everton F.C."))])
    b.read_tables()
    assert list(b.league_tables[1, 1890]) == [1] and list(b.league_tables[1, 1950]) == [3]


def test_a_list_that_means_the_second_team():
    """Singapore's second league lists "Lion City Sailors" for their second team. Ten players' pages have the club in the first league."""
    from build import above_the_list
    b = builder([])
    assert above_the_list(5, 1950, Counter({1: 10}), b) == 1
    assert above_the_list(5, 1950, Counter({1: 3}), b) is None and above_the_list(5, 1950, Counter({1: 6, 5: 4}), b) is None and above_the_list(1, 1950, Counter({5: 10}), b) is None
    assert above_the_list(5, 1950, Counter(), b) is None


def test_a_table_without_league_figures():
    """Héctor Chumpitaz's table lists his seasons but no matches, and a new signing's table still says 0. Their career boxes count the matches."""
    from build import Places
    b = builder([])
    b.out["competitions"] = [{"competition_id": i, "kind": "league"} for i in (1, 4, 5)]
    b.out["team_seasons"] = [(1, f"{y}–{y - 1899}", y, 1 if y < 1953 else 5, None, None, "L") for y in range(1950, 1956)]
    row = lambda pid, y, la, a, lg=None, t=1: (pid, t, f"{y}–{y - 1899}", y, lg, la, None, a, None, None, None, "S")
    b.out["player_seasons"] = [row(11, 1951, None, None), row(11, 1952, None, 30), row(12, 1951, 0, 2), row(13, 1951, 0, 3), row(13, 1950, 20, 22), row(14, 1951, None, None, 4, 2), row(15, 1951, None, 0)]
    spell = lambda pid, t, a, z, apps: (pid, 1, t, a, z, None, None, 0, 0, apps, None, None, "W")
    b.out["player_spells"] = [spell(11, 1, 1951, 1953, 60), spell(12, 1, 1951, 1952, 26), spell(13, 1, 1950, 1952, 20), spell(14, 2, 1951, 1952, 9), spell(15, 1, 1951, 1952, None)]
    b.out["player_teams"] = [{"player_id": p, "team_id": 2 if p == 14 else 1, "has_played": True} for p in range(11, 16)]
    b.out["league_cats"] = []
    places = Places.__new__(Places)
    places.b, places.ctx, places.out = b, b.ctx, b.out
    places.player_leagues()
    got = {(r[0], r[1]): r[2:4] for r in b.out["player_leagues"]}
    assert got[11, 1] == (1950, 1952) and got[12, 1] == (1950, 1952)
    assert got[13, 1] == (1950, 1950)                                  # his other season has the matches, so 0 is 0
    assert got[14, 4] == (1951, 1951) and not any(p == 15 for p, _ in got)


def test_a_category_of_a_league_in_groups():
    """Koen Casteels is among the "Regionalliga players", and his club was in the Regionalliga Süd: that is the one, not a league of its own."""
    from build import Places
    b = builder([])
    b.leagues.update({"Regionalliga": 8, "Regionalliga Süd": 9}), b.league_levels.update({8: [(4, None, None)], 9: [(4, None, None)]}), b.league_kind.update({8: "league", 9: "league"})
    b.out["competitions"] = [{"competition_id": i, "kind": "league"} for i in (1, 5, 8, 9)]
    b.out["team_seasons"] = [(1, f"{y}–{y - 1899}", y, 9 if y < 1953 else 5, None, None, "L") for y in range(1950, 1956)]
    b.out["player_spells"] = [(pid, 1, 1, a, z, None, None, 0, 0, 20, None, None, "W") for pid, a, z in ((11, 1950, 1952), (12, 1954, 1955))]
    b.out["player_seasons"], b.out["league_cats"] = [], [(11, 8), (12, 8)]
    b.out["player_teams"] = [{"player_id": p, "team_id": 1, "has_played": True} for p in (11, 12)]
    places = Places.__new__(Places)
    places.b, places.ctx, places.out = b, b.ctx, b.out
    places.player_leagues()
    got = {(pid, lg): (sure, src) for pid, lg, a, z, level, n, sure, src in b.out["player_leagues"]}
    assert got[11, 9] == (1, "WC") and (11, 8) not in got
    assert (12, 9) not in got


def test_players_leagues():
    """What a season table shows, what the dates allow, and what Wikipedia's lists of a league's players settle."""
    from build import Places
    b = builder([])
    b.out["competitions"] = [{"competition_id": i, "kind": "league"} for i in (1, 4, 5)]
    b.out["team_seasons"] = [(1, "1950–51", 1950, 5, None, "L"), (1, "1951–52", 1951, 1, None, "L"), (1, "1952–53", 1952, 1, None, "L"), (1, "1953–54", 1953, 5, None, "L"), (2, "1960–61", 1960, 1, None, "L")]
    #                          player, no, club, from, to, exact from, exact to, now, loan, matches, goals, note, source
    spell = lambda pid, t, a, z, apps: (pid, 1, t, a, z, None, None, 0, 0, apps, None, None, "W")
    b.out["player_spells"] = [spell(11, 1, 1951, 1953, 40), spell(12, 1, 1951, 1953, 40), spell(13, 2, 1957, 1959, 70), spell(14, 3, 1957, 1959, 70)]
    b.out["player_seasons"] = [(15, 1, "1950–51", 1950, None, 3, 0, 3, 0, None, None, "S")]
    b.out["player_spells"] += [spell(16, 1, 1951, 1953, 40), spell(17, 1, 1951, 1953, 40)]
    b.out["player_teams"] = [{"player_id": i, "team_id": t, "has_played": did} for i, t, did in ((11, 1, True), (12, 1, True), (13, 2, None), (14, 3, True), (15, 1, True), (16, 1, False))]
    b.out["player_spells"] += [(*spell(i, 2, 1960, 1960, 4)[:11], note, "W") for i, note in ((18, "guest"), (19, "guest"), (20, "indoor"))]
    b.out["league_cats"] = [(12, 1), (12, 5), (13, 1), (14, 5), (15, 5), (18, 1), (20, 1)]
    places = Places.__new__(Places)
    places.b, places.ctx, places.out = b, b.ctx, b.out
    places.player_leagues()
    got = {(pid, lg): (a, z, sure, src) for pid, lg, a, z, level, n, sure, src in b.out["player_leagues"]}
    assert got[11, 1] == (1951, 1952, 0, "W") and (11, 5) not in got                       # he may have come in January 1951, when the club was in the Second Division …
    assert got[12, 1] == (1951, 1952, 1, "WC") and got[12, 5] == (1950, 1953, 1, "WC")     # … and for this one Wikipedia says so
    assert got[18, 1][2:] == (1, "WC") and (19, 1) not in got and (20, 1) not in got       # a guest counts when Wikipedia lists him under the league's players; an indoor team isn't in it
    assert got[13, 1] == (1956, 1959, 1, "C")                                              # nobody knows Everton's league in those years, but it was in the First Division later
    assert got[14, 5] == (1956, 1959, 1, "C")
    assert got[15, 5] == (1950, 1950, 1, "SC")
    assert not any(pid in (16, 17) for pid, _ in got)                                     # on the bench only; and a club that was left out as a joke or a beach soccer team


def test_the_heading_names_the_league():
    """Swiss pages have two boxes at the top, one for each division. "Nord" on a page of the Regionalliga means the Regionalliga Nord."""
    r = read_standings("""{{Infobox football league season | competition = [[Swiss Super League|Nationalliga A]] | season = 1997–98}}
{{Infobox football league season | competition = [[Swiss Challenge League|Nationalliga B]] | season = 1997–98}}
==Nationalliga A==
===Table===
{{#invoke:sports table|main|team1=A|team2=B|team3=C|name_A=[[Grasshoppers]]|name_B=[[Servette FC]]|name_C=[[FC Sion]]}}
==Nationalliga B==
===Table===
{{#invoke:sports table|main|team1=A|team2=B|team3=C|name_A=[[FC Lugano]]|name_B=[[FC Solothurn]]|name_C=[[FC Baden]]}}
""")
    assert [t["box"][0] for t in r] == ["Swiss Super League", "Swiss Challenge League"]
    b = builder([])
    b.leagues.update({"Football League Third Division North": 8, "Football League Fourth Division": 9})
    b.league_kind.update({8: "league", 9: "league"}), b.league_home.update({8: 21, 9: 21})
    b.league_levels.update({8: [(3, 1921, 1957)], 9: [(4, 1958, 1991)]}), b.league_life.update({8: (1921, 1957), 9: (1958, 1991)})
    b.ctx.titles.names = {"English Football League": ["Football League"]}
    assert b.table_league({"at": ["Third Division North (North)", "League table"], "box": ["English Football League", "English Football League"]}, 3, {"football league": 3}, 1950) == (8, "heading")      # "Regionalliga Nord (North)"
    t = lambda *at, box=None: {"at": list(at), "box": box}
    called = {"football league": 3}
    assert b.table_league(t("Third Division North", "Results"), 3, called, 1950) == (8, "heading")
    assert b.table_league(t("Fourth Division", "Table", box=[None, "Football League Fourth Division"]), 3, called, 1966) == (9, "heading")
    assert b.table_league(t("Third Division North"), 3, called, 1966) == (3, "page")              # it was gone by then
    assert b.table_league(t("Locations", box=["Lancashire League", "Lancashire League"]), 3, called, 1966) == (4, "box")
    assert b.table_league(t("First Division"), 4, {"lancashire league": 4}, 1950) == (4, "page")   # the first division of this small league, not England's


def test_a_move_shows_in_the_seasons():
    """Ground 1 until 1991, ground 2 from 1992. Nobody knows when they left ground 2: nine seasons are missing. They may have been at ground 1 long before 1990."""
    from build import moved
    homes = [(1990, 1), (1991, 1), (1992, 2), (2001, 2), (2010, 3), (2011, 3)]
    assert [moved(homes, g) for g in (1, 2, 3, 4)] == [(None, 1992), (1992, None), (None, None), (None, None)]
    assert moved([], 1) == (None, None)


def test_another_club_of_that_name():
    b = builder([page("1950–51 Football League First Division", table(None, *[f"{n} F.C." for n in ("Leeds United", "Everton", "Stoke City", "Derby County", "Burnley", "Fulham")]))])
    b.ctx.teams.update({1: {"country": 21, "kind": "club", "match_names": {"leeds"}}, 8: {"country": 21, "kind": "club", "match_names": {"leeds"}}})
    b.ctx.teams.update({i: {"country": 21, "kind": "club", "match_names": set()} for i in (2, 3, 5, 6, 7)})
    b.read_tables()
    assert b.homonym(8, "Leeds", "Football League First Division", "First Division", 1950) == 1
    assert b.homonym(1, "Leeds", "Football League First Division", "First Division", 1950) is None        # it is there itself
    assert b.homonym(8, "Leeds", "Lancashire League", "", 1950) is None and b.homonym(8, "Bradford", "Football League First Division", "", 1950) is None


def standing(*clubs, at="League table", **more):
    return {"at": [at], "clubs": [[c, i] for i, c in enumerate(clubs, 1)], **more}


def test_final_places_come_from_the_whole_table():
    six = standing(*"abcdef")
    assert final_places([six], [six], set("abcdef")) == dict(zip("abcdef", range(1, 7)))
    assert final_places([standing(*"fedcba", at="Attacking Play table"), six], [], set("abcdef"))["a"] == 1
    assert final_places([standing(*"badcfe", at="Regular season"), standing(*"abcdef", at="Final table")], [], set("abcdef"))["a"] == 1
    assert final_places([standing(*"abc", at="Eastern Conference"), standing(*"def", at="Western Conference")], [], set("abcdef")) == {}
    assert final_places([standing(*"abc", at="Eastern Conference"), standing(*"def", at="Western Conference"), standing(*"adbecf", at="Overall table")], [], set("abcdef"))["d"] == 2


def test_a_year_with_two_champions_has_no_final_places():
    assert final_places([standing(*"abcdef", at="Apertura"), standing(*"badcfe", at="Clausura"), standing(*"abdcfe", at="Aggregate table")], [], set("abcdef")) == {}
    assert final_places([standing(*"abcdef", at="First stage"), standing(*"badcfe", at="Second stage")], [], set("abcdef")) == {}


def test_the_round_for_the_title_decides():
    """Belgium 2022–23: Genk won the regular season and Antwerp the play-off of the first four."""
    main, top, rest = standing("genk", "union", "antwerp", "brugge", "gent", "standard", "westerlo", "cercle", at="Regular season"), standing("antwerp", "genk", "union", "brugge", at="Play-off I"), standing("gent", "cercle", "standard", "westerlo", at="Play-off II")
    got = final_places([main], [main, top, rest], {c for c, _ in main["clubs"]})
    assert got == {"antwerp": 1, "genk": 2, "union": 3, "brugge": 4, "gent": 5, "cercle": 6, "standard": 7, "westerlo": 8}
    europe = {"at": ["Teams in Europe"], "clubs": [["brugge", None], ["genk", None], ["union", None], ["antwerp", None]]}         # by the alphabet, without places
    assert final_places([main], [europe], {c for c, _ in main["clubs"]})["genk"] == 1
    group = standing("brugge", "genk", "cercle", at="Group A")                                        # no block of the table: a group of its own
    assert final_places([main], [group], {c for c, _ in main["clubs"]})["genk"] == 1


def test_a_season_that_splits_after_the_first_stage():
    """Ukraine 2016–17: two rounds of all twelve, then the first six and the last six among themselves."""
    first, top, rest = standing(*"abcdefgh", at="First stage"), standing(*"badc", at="Championship round"), standing(*"hefg", at="Relegation round")
    everyone = set("abcdefgh")
    assert final_places([first, top, rest], [first, top, rest], everyone) == {"b": 1, "a": 2, "d": 3, "c": 4, "h": 5, "e": 6, "f": 7, "g": 8}
    assert final_places([first], [first], everyone) == {} == final_places([first, standing(*"badcfehg", at="Second stage")], [], everyone)       # how it ended isn't known; two champions
    assert final_places([first, standing(*"badcfehg", at="Overall table")], [], everyone)["b"] == 1


def test_the_first_of_two_divisions():
    """The Southern League of 1904–05: Southampton third of Division One, their second team in Division Two. Two first divisions side by side have no order."""
    one, two = [["A", 1], ["B", 2], ["C", 3], ["D", 4]], [["a", 1], ["E", 2], ["b", 3], ["F", 4]]
    both = lambda x, y: final_places([{"at": [x, "Table"], "clubs": one}, {"at": [y, "Table"], "clubs": two}], [], set("ABCDEFab"))
    assert both("Division One", "Division Two") == {"A": 1, "B": 2, "C": 3, "D": 4} == both("First Division", "Second Division")
    assert both("Division One", "Division One East") == both("Eastern Division", "Western Division") == both("First stage", "Second half") == {}


def test_a_season_that_is_not_over():
    now = standing(*"abcdef", complete=False)
    assert final_places([now], [], set("abcdef"), running=True) == {} == final_places([standing(*"abcdef")], [], set("abcdef"), running=True)
    assert final_places([now], [], set("abcdef"))["f"] == 6                                           # "update=8 May 2011" on a season of years ago
    assert final_places([standing(*"abcdef", complete=True)], [], set("abcdef"), running=True)["f"] == 6


def test_a_table_in_a_template_of_its_own():
    page = read_standings("{{Infobox football league season | competition = [[Serie A]] }}\n==League table==\n{{2024–25 Serie A table}}\n==Results==\nsee {{Cite web|title=2024 table}}")
    assert [(t["at"], t["kind"], t["template"], t["clubs"]) for t in page] == [(["League table"], "table", "2024–25 Serie A table", [])]
    text = "{{#invoke:Sports table|main|style=WDL|update=complete\n|team1=NAP|team2=INT|team3=ATA\n|name_NAP=[[SSC Napoli|Napoli]]|name_INT=[[Inter Milan]]|name_ATA=[[Atalanta BC|Atalanta]]}}"
    (t,) = read_table_page({"t": "Template:2024–25 Serie A table", "x": text})
    assert t["complete"] is True and [c[:3] for c in t["clubs"]] == [["SSC Napoli", "Napoli", 1], ["Inter Milan", "Inter Milan", 2], ["Atalanta BC", "Atalanta", 3]]
    assert read_table_page({"t": "Template:2024–25 Serie A table/doc", "x": text}) is None and read_table_page({"t": "Template:Serie A", "x": "{{Navbox}}"}) is None


def test_two_seasons_that_began_in_one_year():
    """Spain's league had a season in the first half of 1929 and another from that autumn on. The players' tables and the league's own pages may write the year differently."""
    from build import Places
    b = builder([page("1950 Football League First Division", table(None, "Everton F.C.", "Leeds United F.C.", "Burnley F.C.", "Derby County F.C.")),
                 page("1950–51 Football League First Division", table(None, "Burnley F.C.", "Everton F.C.", "Fulham F.C.", "Derby County F.C."))])
    b.read_tables()
    b.tm_comp, b.tm, b.ctx.team_seasons, b.ctx.line = {}, SimpleNamespace(execute=lambda q: []), {}, {}
    b.out["player_seasons"], b.out["team_seasons"] = [], []
    places = Places(b)
    places.season_ground = {}
    for t in b.ctx.teams.values():
        t["page"] = None
    places.team_seasons()
    places.both_seasons()
    got = {(b.ctx.name_of(r[0]).split()[0], r[1]): r[4] for r in b.out["team_seasons"]}
    assert got == {("Everton", "1950"): 1, ("Leeds", "1950"): 2, ("Burnley", "1950"): 3, ("Derby", "1950"): 4, ("Burnley", "1950–51"): 1, ("Everton", "1950–51"): 2, ("Fulham", "1950–51"): 3, ("Derby", "1950–51"): 4}
    assert {r[2] for r in b.out["team_seasons"]} == {1950}
    b.out["team_seasons"] = [r for r in b.out["team_seasons"] if r[1] == "1950"]
    burnley, everton = (next(t for t in b.ctx.teams if b.ctx.name_of(t).startswith(x)) for x in ("Burnley", "Everton"))
    places.by_hand = {(everton, "1950–51"): None}                                         # corrections.csv: that table means another Everton
    places.both_seasons()
    got = {r[0]: r[3:5] for r in b.out["team_seasons"] if r[1] == "1950–51"}
    assert got[everton] == (None, None) and got[burnley][1] == 1


def test_seasons_from_january_to_december():
    """La Liga's first season was called 1929. Counting every Spanish club as one that plays from January to December would give a player who left on relegation the league below as well."""
    from build import Places, calendar_seasons
    one_year = calendar_seasons({1: {1929: "1929", 1930: "1930–31", 1996: "1996–97", 1997: "1997–98"}, 2: {2009: "2009", 2010: "2010", 2011: "2011–12"}})
    assert [one_year(1, y) for y in (1928, 1929, 1930, 1996, 2020)] == [True, True, False, False, False]
    assert [one_year(2, y) for y in (1990, 2010, 2011, 2012)] == [True, True, False, False] and not one_year(3, 2000)
    b = builder([])
    b.out["competitions"] = [{"competition_id": i, "kind": "league"} for i in (1, 4, 5)]
    b.out["team_seasons"] = [(1, "1929", 1929, 1, None, "L"), (1, "1995–96", 1995, 1, None, "L"), (1, "1996–97", 1996, 1, None, "L"), (1, "1997–98", 1997, 5, None, "L"),
                             (2, "1995", 1995, 1, None, "L"), (2, "1996", 1996, 1, None, "L"), (2, "1997", 1997, 5, None, "L")]
    b.out["player_spells"] = [(pid, 1, t, 1995, 1997, None, None, 0, 0, apps, None, None, "W") for pid, t, apps in ((11, 1, 70), (12, 2, 100))]
    b.out["player_teams"] = [{"player_id": 11, "team_id": 1, "has_played": True}, {"player_id": 12, "team_id": 2, "has_played": True}]
    b.out["player_seasons"], b.out["league_cats"] = [], []
    places = Places.__new__(Places)
    places.b, places.ctx, places.out = b, b.ctx, b.out
    places.player_leagues()
    assert sorted(r[:4] for r in b.out["player_leagues"]) == [(11, 1, 1995, 1996), (12, 1, 1995, 1996), (12, 5, 1997, 1997)]


def test_the_league_a_club_plays_in_now():
    """Orduspor's box still says Süper Lig, Fortaleza's is ahead of the list, and a club that has gone plays nowhere."""
    from build import leagues_now
    from titles import SEASON_NOW as Y
    autumn, year = f"{Y}–{(Y + 1) % 100:02d}", str(Y)
    club = lambda tid, lg, active=1, kind="club": {"team_id": tid, "league_id": lg, "is_active": active, "team_type": kind}
    seasons = [(t, autumn, Y, 1, None, None, "L") for t in range(10, 28)] + [(t, year, Y, 2, None, None, "WL") for t in range(30, 50)] + [(t, year, Y, 3, None, None, "L") for t in range(50, 70)]
    seasons += [(t, f"{Y - 1}–{Y % 100:02d}", Y - 1, 4, None, None, "L") for t in range(70, 90)] + [(t, autumn, Y, 4, None, None, "L") for t in range(70, 79)]
    teams = [club(10, 1), club(11, None), club(12, 9), club(90, 1), club(91, 1, 0), club(50, 2), club(51, 3), club(92, 2), club(89, 4), club(93, 8), club(94, 1, 1, "reserve"), club(95, 1, 1, "other")]
    assert leagues_now(teams, seasons, {1: 1, 2: 1, 3: 2, 4: 1}) == 7
    assert {r["team_id"]: r["league_id"] for r in teams} == {10: 1, 11: 1, 12: 1, 90: None, 91: None, 50: 2, 51: 3, 92: None, 89: 4, 93: 8, 94: None, 95: None}


def test_seasons_of_a_clubs_second_team():
    """FC St. Pauli stand in the second league of 1999–2000 and, by a link for their second team, in the third. A place in the lower table alone is their own."""
    from build import of_the_second_team, second_teams
    at = {"A": ("2007–08", 18), "B": ("2007–08", 21), "C": ("2007–08", None), "D": ("2007", 2)}
    assert second_teams({"A": 1, "B": 2}, at) == ([], ["B"]) and second_teams({"A": 1, "C": 2}, at) == ([], ["C"]) and second_teams({"C": 1, "B": 2}, at) == ([], [])
    assert second_teams({"A": 1, "D": 2}, at) == ([], []) and second_teams({"A": 1, "B": 3}, at) == (["B"], []) and second_teams({"A": 2, "B": None}, at) == (["B"], [])
    assert second_teams({"A": None, "B": None}, at) == ([], []) and second_teams({"A": 5, "B": None}, at) == ([], []) and second_teams({}, at) == ([], [])
    first = {(7, y): ("MX", 1) for y in (2005, 2006, 2007)}
    labels = defaultdict(Counter, {("MX", 2006): Counter({"2006": 18}), ("AR", 2016): Counter({"2016": 30, "2016–17": 30})})
    assert of_the_second_team((7, "2006–07", 2006, "B", 3, None, "L"), first, labels, 2)
    assert not of_the_second_team((7, "2006–07", 2005, "B", 3, None, "L"), first, labels, 2)          # nobody knows where it was in 2004
    assert not of_the_second_team((8, "2016–17", 2016, "N", 2, None, "L"), {(8, y): ("AR", 1) for y in (2015, 2016, 2017)}, labels, 2)
