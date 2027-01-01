import lists
from people import Issues
from totals import below_the_league, from_caps, from_lists, from_records, from_scorers, what_it_counts


def row(pid, league, every=None, cover=None, years=(1980, 1988), **more):
    return {"player_id": pid, "team_id": 1, "first_year": years[0], "last_year": years[1], "is_current": False, "league_appearances": league, "league_goals": 10 if league else None, "all_appearances": every,
            "all_goals": None, "totals_cover": cover, "has_played": None, "sources": "WS", **more}


WHOLE = [row(i, 100 + i, 130 + i, "whole spell") for i in range(1, 9)]


def line(pid, apps, goals=20, years=(1980, 1988)):
    return f"P{pid}", {"apps": apps, "goals": goals, "start": years[0], "end": years[1]}


def test_what_a_list_counts():
    assert what_it_counts([(150, 120, 150)] * 6 + [(151, 120, 150)]) == "all"
    assert what_it_counts([(120, 120, 150)] * 6) == "league"
    assert what_it_counts([(150, 120, 150)] * 4) is None                                            # too short to tell
    assert what_it_counts([(12, 120, 150)] * 30 + [(150, 120, 150)] * 6) is None                     # caps won while at the club
    assert what_it_counts([(150, 120, 150)] * 6 + [(120, 120, 150)] * 6) is None


def test_the_total_comes_from_the_list_of_the_club():
    rahn, still, back, more = row(50, 227), row(51, 90, is_current=True), row(52, 80, years=(1980, 1999)), row(53, 200)
    rows = WHOLE + [rahn, still, back, more]
    people = [line(i, 130 + i) for i in range(1, 9)] + [line(50, 286, 112), line(51, 95), line(52, 99), line(53, 150)]
    rows.append(lawrenson := row(54, 152, 152, "whole spell", years=(1977, 1981)))                  # not a single cup match in four years
    people.append(line(54, 174, 12, (1977, 1981)))
    done = from_lists([("List of Borussia Mönchengladbach players", 2024, 1, people)], rows, {f"P{i}": i for i in range(60)}, set(), Issues())
    assert (rahn["league_appearances"], rahn["all_appearances"], rahn["all_goals"], rahn["totals_cover"], rahn["sources"]) == (227, 286, 112, "whole spell", "WSL")
    assert still["all_appearances"] is None                     # he is still there, and the list may be old
    assert back["all_appearances"] is None                      # he came back later: the list has only his first stay
    assert more["all_appearances"] is None                      # fewer than his league matches
    assert lawrenson["all_appearances"] == 174
    assert done["totals filled"] == 1 and done["totals put right"] == 1 and done["same"] == 8


def test_goals_let_in_are_no_goals():
    keeper = row(50, 200, league_goals=0)
    from_lists([("List of X players", 2024, 1, [line(i, 130 + i) for i in range(1, 9)] + [line(50, 240, 300)])], WHOLE + [keeper], {f"P{i}": i for i in range(60)}, {50}, Issues())
    assert keeper["all_appearances"] == 240 and keeper["all_goals"] is None


def test_a_league_list_fills_the_league():
    gap = row(50, None)
    from_lists([("List of X players", 2024, 1, [line(i, 100 + i) for i in range(1, 9)] + [line(50, 88, 19)])], WHOLE + [gap], {f"P{i}": i for i in range(60)}, set(), Issues())
    assert (gap["league_appearances"], gap["league_goals"], gap["all_appearances"]) == (88, 19, None)


def test_a_page_of_records():
    """"List of FC Porto records and statistics": the last column of "Most appearances" holds all matches with the goals in brackets, and nobody has to say so."""
    page = {"t": "List of FC Porto records and statistics", "x": """== Players ==
=== Most appearances ===
{| class="wikitable"
! Rank !! Name !! Years !! League !! Total
|-
""" + "|-\n".join(f"| {k} || [[Man {k}]] || 1981–1990 || {200 + k} ({k}) || {300 + k} ({2 * k})\n" for k in range(1, 9)) + "|}"}
    got = lists.read_club_records(page)
    assert got["team"] == "FC Porto" and got["tables"][0]["rows"][0] == {"title": "Man 1", "start": 1981, "end": 1990, "figures": {"0": 1, "3": 201, "3b": 1, "4": 301, "4b": 2}}
    tables = [[(q["title"], q) for q in t["rows"]] for t in got["tables"]]
    year = (1981, 1990)
    rows = [row(k, 200 + k, 300 + k, "whole spell", year, league_goals=k) for k in range(1, 7)] + [row(k, 200 + k, years=year, league_goals=k) for k in (7, 8)]
    for r in rows[:6]:
        r["all_goals"] = 2 * r["player_id"]
    done = from_records([(page["t"], 2026, 1, tables)], rows, {f"Man {k}": k for k in range(1, 9)}, {8}, Issues())
    assert [(r["all_appearances"], r["all_goals"], r["totals_cover"]) for r in rows[6:]] == [(307, 14, "whole spell"), (308, None, "whole spell")]       # a goalkeeper's figure may be goals let in
    assert done["totals filled"] == 2 and done["goals filled"] == 1 and done["different"] == 0
    few = [row(k, 200 + k, 300 + k, "whole spell", year) for k in range(1, 4)] + [row(7, 207, years=year)]
    from_records([(page["t"], 2026, 1, tables)], few, {f"Man {k}": k for k in range(1, 9)}, set(), Issues())
    assert few[3]["all_appearances"] is None           # three known men are not enough to tell


def test_no_total_below_the_league():
    """Karim Benyamina's box gives 26 league goals at Viktoria Berlin, his season table 25 in all."""
    rows = [{"player_id": i, "team_id": 9, "league_appearances": la, "league_goals": lg, "all_appearances": a, "all_goals": g, "totals_cover": "whole spell"}
            for i, (la, lg, a, g) in enumerate([(54, 26, 54, 25), (20, 3, 18, 3), (20, 3, 25, 3), (20, 3, None, None), (None, None, 18, 0)])]
    issues = Issues()
    assert below_the_league(rows, issues) == 2 == len(issues.rows)
    assert [(r["all_appearances"], r["all_goals"], r["totals_cover"]) for r in rows[:3]] == [(54, None, "whole spell"), (None, None, None), (25, 3, "whole spell")]


def test_men_with_100_caps():
    """Christopher Katongo's own page has 97 caps, FIFA's list 102. Ulf Kirsten won 49 of his 100 for East Germany."""
    men = [{"player_id": i, "wikipedia_title": f"P{i}", "national_team_id": 1, "caps": n} for i, n in ((1, 97), (2, 100), (3, 130))]
    rows = [row(1, 97), row(2, 51), row(3, 130)]
    assert from_caps({"P1": 102, "P2": 101, "P3": 121}, men, rows, Issues()) == 2
    assert [m["caps"] for m in men] == [102, 101, 130] and [r["league_appearances"] for r in rows] == [102, 51, 130]


def test_scorers_of_a_league():
    page = {"t": "List of Eredivisie top scorers", "x": """{| class="wikitable"
! Rank !! Player !! Goals !! Apps !! Club(s) (goals/apps)
|-
| 9 || {{flagicon|NED}} [[Leo van Veen]] || 174 || 511 || {{nowrap|[[FC Utrecht|Utrecht]] (160/468)}}, {{nowrap|'''[[AFC Ajax|Ajax]]''' (14/43)}}
|}"""}
    got = lists.read_scorer_list(page)["rows"]
    assert got == [{"title": "Leo van Veen", "clubs": [("FC Utrecht", 160, 468), ("AFC Ajax", 14, 43)]}]
    assert lists.read_scorer_list({**page, "t": "List of UEFA Champions League top scorers"}) is None            # those are no league matches
    empty, known = row(1, None), {**row(1, 50), "team_id": 2}
    from_scorers([("List of Eredivisie top scorers", "P1", [(1, 160, 468), (2, 14, 43), (3, 1, 1)])], [empty, known], {"P1": 1}, set(), Issues())
    assert (empty["league_appearances"], empty["league_goals"], empty["sources"]) == (468, 160, "WSL") and known["league_appearances"] == 50


def test_players_known_only_from_the_clubs_list():
    """ "List of Bury F.C. players (1–24 appearances)": most of them have no page. One of them links to the singer of the Beach Boys; he is the Brian Wilson we have."""
    from collections import defaultdict
    from types import SimpleNamespace
    from build import Builder
    row = lambda pid, a, b, team=9: {"player_id": pid, "team_id": team, "first_year": a, "last_year": b, "is_current": False, "has_played": None, "confirmed": False, "sources": "D", "n_sources": 1, "league_appearances": None, "all_appearances": None}
    man = lambda pid, name: {"player_id": pid, "known_as": name, "full_name": None, "first_name": None, "last_name": name}
    b, people = Builder.__new__(Builder), []
    b.out = defaultdict(list, player_teams=[row(1, 2014, 2018), row(2, 1900, 1902), row(3, 1950, 1951), row(4, 1951, 1952), row(5, 1990, 1991, team=8)],
                        players=[man(1, "Brian Wilson"), man(2, "Jack Smith"), man(3, "Tom Hall"), man(4, "Tom Hall"), man(5, "Jim Poole")], player_names=[(1, "Brian J. Wilson")])
    listed = lambda name, a, b, title=None: {"title": title, "name": name, "start": a, "end": b, "apps": 12, "goals": 1}
    b.ctx = SimpleNamespace(lineage={8: 9}, known_by={}, listed={}, teams={9: {"country": 1}}, countries=SimpleNamespace(row={1: {"name": "Brazil"}}), strangers=[(people, 9, q) for q in (
        listed("Brian Wilson", 2014, 2018, "Brian Wilson"), listed("Jack Smith", 1965, 1966), listed("Jack Smith", 1966, 1969), listed("Jack Smith", 1907, 1908), listed("Tom Hall", 1951, 1951), listed("J. Poole", 1990, 1991), listed("Jim Poole", 1990, 1991), listed("Cerezo", 1994, 1996, "Ivanir dos Santos"))])
    made = []
    b.person = lambda pid, p, wd, n: made.append((b.ctx.known_by[pid], b.ctx.listed[pid][0][1]["start"]))
    ids = b.only_on_a_list()
    assert made == [("Jack Smith", 1965), ("Cerezo", 1994)]                  # not the Jack Smith of 1907: our Jack Smith left in 1902, one of the two has his years wrong
    assert [q["name"] for who, q in people if who in (1, 5)] == ["Brian Wilson", "J. Poole", "Jim Poole"] and {1, 5} < ids and len(ids) == 4
    assert b.out["player_teams"][0]["confirmed"] and b.out["player_teams"][0]["sources"] == "LD"
    assert len({who for who, q in people if q["name"] == "Jack Smith"}) == 1                     # 1965–1966 and 1966–1969 are two stays of one man
    assert [name for _, name in b.out["player_names"]] == ["Brian J. Wilson", "J. Poole", "Ivanir dos Santos"]


def test_twice_in_a_list_with_one_link():
    """Only the first of his two spells carries the link; neither figure is his total."""
    r = {"player_id": 1, "team_id": 9, "first_year": 1990, "last_year": 1996, "is_current": False, "league_appearances": None, "league_goals": None, "all_appearances": None, "all_goals": None, "totals_cover": None, "sources": "D", "n_sources": 1}
    others = [({**r, "player_id": i, "league_appearances": 10 * i, "all_appearances": 12 * i, "totals_cover": "whole spell"}, (i, {"apps": 12 * i, "goals": None, "start": 1990, "end": 1996})) for i in range(2, 12)]
    people = [("Jim Poole", {"apps": 50, "goals": 3, "start": 1990, "end": 1992}), (1, {"apps": 9, "goals": 0, "start": 1995, "end": 1996})] + [q for _, q in others]
    from_lists([("List of Foo F.C. players", 2026, 9, people)], [r] + [o for o, _ in others], {"Jim Poole": 1, **{i: i for i in range(1, 12)}}, set(), Issues())
    assert r["all_appearances"] is None


def test_is_a_row_of_the_list_about_him():
    from build import one_stay
    r = lambda a, b, league=None, every=None: {"first_year": a, "last_year": b, "is_current": False, "league_appearances": league, "all_appearances": every}
    q = lambda a, b, apps=None: {"start": a, "end": b, "apps": apps}
    assert one_stay(r(1973, 1977, 122), q(1973, 1977, 135), True, 1956)                                # Dave Syrett, David Syrett
    assert one_stay(r(1981, 1992), q(1984, 1992, 188), True, 1964) and one_stay(r(2003, 2004, 13), q(None, None, 13), True, 1977)
    assert one_stay(r(1983, 1999, 65), q(1997, 2000, 7), True, 1966) is False                          # Sigurður Jónsson, Sigurður Örn Jónsson
    assert one_stay(r(1902, 1902), q(1924, 1924), True, 1881) is False and one_stay(r(None, 1925, 0), q(1903, 1905, 8), False, 1904) is False
    assert one_stay(r(1909, 1909, 1), q(1909, 1909, 1), False, 1885) and one_stay(r(1981, 1987, 80), q(1981, 1981), False, 1963) is None      # "D Coupe"; "Carlos" of Santos may be Toninho Carlos
    assert one_stay(r(None, None), q(None, None), False, None) is None and one_stay(r(None, None), q(None, None), True, None)


def test_wikidata_mixes_up_two_men_of_one_name():
    from build import mixed_up
    people = {1: "Masato Nakayama", 2: "Masato Nakayama", 3: "Omar Tena", 4: "Alfredo Omar Tena", 5: "Danilo", 6: "Danilo Sacramento", 7: "Matteo Rossi", 8: "Matteo Rossi", 9: "Xabi Prieto"}
    def row(pid, team, first, last, apps, goals, src):
        return {"player_id": pid, "team_id": team, "first_year": first, "last_year": last, "league_appearances": apps, "league_goals": goals, "sources": src}
    rows = [row(1, 50, 2025, None, None, None, "D"), row(1, 51, 2024, 2024, None, None, "D"), row(2, 50, 2025, None, 24, 0, "WC"),     # born in 2001 and in 1992: Nara Club is the second one's
            row(3, 52, 2009, 2011, 7, 0, "D"), row(4, 52, 2009, 2011, 7, 0, "WCD"),                                                   # one man, two entries
            row(5, 53, 2012, 2012, None, None, "D"), row(6, 53, 2012, 2012, 32, 4, "WCD"),                                            # one word in common and no figures: perhaps two men
            row(7, 54, 1991, 1994, 84, 1, "D"), row(8, 54, 1991, 1994, 84, 1, "W"), row(7, 55, 1989, 1990, 12, 0, "D"), row(8, 55, 1989, 1990, 12, 0, "WC"),
            row(7, 56, 1982, 1990, 3, 0, "D"), row(8, 56, None, None, 3, 0, "WC"),                                                    # two clubs in common: so is the third, where one has no years
            row(9, 50, 2025, None, 24, 0, "D")]                                                                                       # another name
    out = {"players": [{"player_id": i, "known_as": x} for i, x in people.items()], "player_teams": rows, "managers": [{"player_id": None}], "player_spells": [(r["player_id"], 1, r["team_id"]) for r in rows],
           "player_seasons": [], "player_shirt_numbers": [(1, 50, "2025", 7)], "player_names": [("Tena", 3), ("Tena", 4)], "player_nationalities": [(3, 9), (4, 9)], "player_positions": [], "player_youth_spells": [(7, 1)]}
    assert mixed_up(out) == (5, 2)
    assert [r["player_id"] for r in out["players"]] == [1, 2, 4, 5, 6, 8, 9]
    assert [(r["player_id"], r["team_id"]) for r in out["player_teams"]] == [(i, t) for i, _, t in out["player_spells"]] == [(1, 51), (2, 50), (4, 52), (5, 53), (6, 53), (8, 54), (8, 55), (8, 56), (9, 50)]
    assert not out["player_shirt_numbers"] and not out["player_youth_spells"] and out["player_nationalities"] == [(4, 9)]
