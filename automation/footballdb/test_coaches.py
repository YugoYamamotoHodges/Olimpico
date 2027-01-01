"""One job of a manager is one row, at the right club, with every source that knows of it."""
from coaches import managing
from people import Issues
from test_people import context

OLD, NEW, OTHER, SPORTS, LIKE = 3, 4, 2, 21, 22                       # AC Cesena (1940-2018), Cesena FC (2018-), Plymouth Argyle, a whole sports club and its football team


def ctx():
    c = context()
    c.managed_lists, c.head_coach_of, c.tm_managers, c.tm_league, c.current_manager, c.shown = {}, {}, {}, {}, {}, {}
    c.line = {OLD: {OLD: (1940, 2018), NEW: (2018, 9999)}, NEW: {OLD: (1940, 2018), NEW: (2018, 9999)}}
    c.not_on_list = lambda *a: False
    for i, title in (SPORTS, "Olympiacos CFP"), (LIKE, "Olympiacos F.C."):
        c.teams[i] = {**c.teams[OTHER], "id": i, "title": title, "page": {**c.teams[OTHER]["page"], "name": title, "founded": None}, "match_names": {"olympiacos"}}
    c.resolve = lambda title, name, local, around, **k: (int(title), "link")
    c.link_id = lambda title, name, note=None: int(title)
    return c


def box(team, start, end, role="manager"):
    return {"team": str(team), "name": "x", "start": start, "end": end, "open": end is None, "role": role, "note": ""}


def listed(start, end, **more):
    return {"start": start, "end": end, "open": end is None, "from": None, "from_precision": None, "to": None, "to_precision": None, "played": None, "won": None, "drawn": None, "lost": None, **more}


def record(team, a, b, played=None):
    return {"team": str(team), "name": "x", "from": a, "from_precision": "day", "to": b, "to_precision": "day" if b else None, "open": b is None, "note": "", "played": played, "won": None, "drawn": None, "lost": None}


def jobs(c, managed, table=(), lists=()):
    c.managed_lists = {"Man": list(lists)}
    heads, staff = managing({"managed": managed, "manager_record": list(table), "known_as": "Man"}, 1, "Man", None, c, Issues(), {})
    return [(s["team"], s["from"], s["to"], "".join(sorted(s["src"]))) for s in heads]


def test_the_new_clubs_list_names_the_managers_of_the_old_one():
    """Marcello Lippi managed AC Cesena; the list on Cesena FC's page has him too."""
    assert jobs(ctx(), [box(OLD, 1989, 1991)], lists=[(NEW, listed(1989, 1991))]) == [(OLD, "1989-01-01", "1991-01-01", "LW")]


def test_a_manager_known_only_from_that_list():
    assert jobs(ctx(), [], lists=[(NEW, listed(1989, 1991))]) == [(OLD, "1989-01-01", "1991-01-01", "L")]
    assert jobs(ctx(), [], lists=[(NEW, listed(2019, 2020))]) == [(NEW, "2019-01-01", "2020-01-01", "L")]


def test_the_table_links_the_sports_club():
    """Zico at Olympiacos: the box means the football team, his table links Olympiacos CFP."""
    assert jobs(ctx(), [box(LIKE, 2009, 2010)], [record(SPORTS, "2009-09-20", "2010-01-19")]) == [(LIKE, "2009-09-20", "2010-01-19", "SW")]


def test_two_jobs_stay_two():
    assert len(jobs(ctx(), [box(OLD, 1989, 1991)], lists=[(OTHER, listed(1989, 1991))])) == 2          # no name in common
    assert len(jobs(ctx(), [box(LIKE, 2009, 2010)], [record(SPORTS, "2014-09-20", "2016-01-19")])) == 2   # other years


def test_twice_in_one_year():
    """Lucarelli left Ternana in June 2023 and came back in July: two rows in the box, two in the table."""
    assert jobs(ctx(), [box(NEW, 2023, 2023), box(NEW, 2023, 2023)], [record(NEW, "2023-02-27", "2023-06-21"), record(NEW, "2023-07-02", "2023-11-08")]) \
        == [(NEW, "2023-02-27", "2023-06-21", "SW"), (NEW, "2023-07-02", "2023-11-08", "SW")]


def current(managed, wikidata, club_says=None, copied="2026-12-01", today="2026-12-31"):
    import coaches
    c = ctx()
    c.dump_date, c.current_manager = copied, {OTHER: club_says} if club_says else {}
    before, coaches.TODAY = coaches.TODAY, today
    try:
        heads, _ = managing({"managed": managed, "manager_record": [], "known_as": "Man"}, 1, "Man", {"P6087": [(OTHER, *x, "Q3246315", "normal") for x in wikidata], "f": {}}, c, Issues(), {})
    finally:
        coaches.TODAY = before
    return [(s["to"], bool(s["current"])) for s in heads]


def test_a_manager_who_is_still_there_has_no_last_day():
    assert current([box(OTHER, 2011, None)], [("2011-12-23T00:00:00Z", "2024-01-06T00:00:00Z")], {1}) == [(None, True)]               # Diego Simeone: his page and the club's page agree
    assert current([box(OTHER, 2026, None)], [("2026-06-16T00:00:00Z", "2029-06-30T00:00:00Z")]) == [(None, True)]                    # the end of his contract


def test_a_manager_who_left_after_the_copy_of_wikipedia_was_made():
    assert current([box(OTHER, 2026, None)], [("2026-06-17T00:00:00Z", "2026-12-15T00:00:00Z")], {1}) == [("2026-12-15", False)]


def test_a_page_nobody_has_looked_after():
    assert current([box(OTHER, 2012, None)], [("2012-08-21T00:00:00Z", "2012-09-22T00:00:00Z")]) == [("2012-09-22", False)]


def test_a_club_that_is_only_spelt_differently():
    """'Bangu AC' without a link is Bangu Atlético Clube, whose list of managers has him in the same years."""
    from coaches import only_spelt_differently
    from titles import ONLY_A_NAME
    c = ctx()
    for i, title in (31, "Bangu Atlético Clube"), (32, "Esporte Clube São Bento"), (ONLY_A_NAME + 1, "Bangu AC"), (ONLY_A_NAME + 2, "São Bento-SC"), (ONLY_A_NAME + 3, "Yeni Bangu"):
        c.teams[i] = {**c.teams[OTHER], "id": i, "title": title, "page": None}
    c.name_of = lambda i: c.teams[i]["title"]
    assert [only_spelt_differently(c, ONLY_A_NAME + a, b) for a, b in ((1, 31), (2, 32), (3, 31))] == [True, False, False]
    assert not only_spelt_differently(c, 31, ONLY_A_NAME + 1)


def test_a_club_of_the_same_name_abroad():
    """Eduardo Lara at Alianza: his page links the Colombian club, its own category and his time with El Salvador's national team speak for the other one."""
    EL_SALVADOR, COLOMBIA = 792, 739
    def who(lists=(), cats=("Alianza (El Salvador) managers",), more=(), players=()):
        c = ctx()
        for i, title, land in (5, "Alianza F.C. (Colombia)", COLOMBIA), (6, "Alianza FC (El Salvador)", EL_SALVADOR), (7, "San Salvador FC", EL_SALVADOR):
            c.teams[i] = {**c.teams[OTHER], "id": i, "title": title, "country": land, "page": {**c.teams[OTHER]["page"], "name": title.split(" (")[0], "founded": None}, "match_names": {"alianza"} if i < 7 else {"san salvador"}}
        c.cat_managed = {"Alianza (El Salvador) managers": 6, "Alianza (Colombia) managers": 5}
        c.cat_team = {"Alianza (Colombia) players": 5}
        c.managed_lists = {"Man": list(lists)}
        job = {**box(5, 2022, 2023), "name": "Alianza"}
        heads, _ = managing({"managed": [job, *more], "manager_record": [], "known_as": "Man", "cats": [*cats, *players]}, 1, "Man", None, c, Issues(), {})
        return {s["team"] for s in heads}
    there = [box(7, 2016, 2017)]
    assert who(more=there) == {6, 7}
    assert who() == {5}                                     # nothing else ties him to El Salvador
    assert who(cats=(), more=there) == {5, 7}
    assert who(cats=("Alianza (El Salvador) managers", "Alianza (Colombia) managers"), more=there) == {5, 7} == who(players=["Alianza (Colombia) players"], more=there)
    assert who([(6, listed(2022, 2023))], cats=()) == {6}   # the club's own list names him


def test_a_match_record_overrules_the_clubs_list():
    """Marco Donadel isn't on CF Montréal's list of managers, but sat on the bench as the man in charge for 29 games."""
    c = ctx()
    c.not_on_list = lambda *a: True
    heads = lambda games, known=True: [(s["team"], s["role"], "".join(sorted(s["src"]))) for s in _with_reports(c, [box(OTHER, 2025, 2026)], [(OTHER, games, "2025-03-30", "2025-10-18", known)])[0]]
    assert heads(29) == [(OTHER, "manager", "TW")]
    assert heads(2) == []


def test_an_assistant_in_charge_for_months():
    """Rob Maas, assistant at Vitesse, took over for the rest of the season. Markus Krösche only stood in while Leverkusen's manager was suspended."""
    c = ctx()
    job = {**box(OTHER, 2014, 2016, "assistant")}
    heads, staff = _with_reports(c, [job], [(OTHER, 17, "2016-01-16", "2016-05-08", True)])
    assert [(s["from"], s["to"], s["role"]) for s in heads] == [("2016-01-16", "2016-05-08", "caretaker")] and len(staff) == 1
    assert _with_reports(c, [job], [(OTHER, 5, "2016-02-28", "2016-10-29", True)])[0] == []


def test_another_spelling_only_confirms():
    c = ctx()
    assert [sorted(s["src"]) for s in _with_reports(c, [box(OTHER, 2016, 2020)], [(OTHER, 147, "2016-08-28", "2020-03-15", False)])[0]] == [["T", "W"]]
    assert _with_reports(c, [box(NEW, 2016, 2020)], [(OTHER, 147, "2016-08-28", "2020-03-15", False)])[0][0]["team"] == NEW
    assert len(_with_reports(c, [box(NEW, 2016, 2020)], [(OTHER, 147, "2016-08-28", "2020-03-15", False)])[0]) == 1


def test_back_at_the_same_club():
    """Jordi Cruyff took over at Maccabi Tel Aviv in January 2017 and was the manager again from that summer: his page knows the first time, the match reports know both."""
    c = ctx()
    first = [record(OTHER, "2017-01-02", "2017-02-06")]
    spells = lambda *seasons, known=True, table=first: [(s["from"], s["to"], s["role"], "".join(sorted(s["src"]))) for s in _with_reports(c, [box(OTHER, 2017, 2017)], [(OTHER, sum(x[2] for x in seasons), seasons[0][0], seasons[-1][1], known, seasons)], table)[0]]
    assert spells(("2017-01-07", "2017-02-05", 6), ("2017-06-29", "2018-05-20", 50)) == [("2017-01-02", "2017-02-06", "manager", "STW"), ("2017-06-29", "2018-05-20", "manager", "T")]
    assert len(spells(("2017-01-07", "2017-02-05", 6), ("2017-06-29", "2018-05-20", 50), known=False)) == 1        # only the spelling of the name is alike
    assert len(spells(("2017-01-07", "2017-02-05", 6), ("2017-06-29", "2017-07-20", 4))) == 1
    assert len(spells(("2017-01-07", "2017-02-05", 6), ("2017-06-29", "2017-12-20", 20), table=())) == 1       # only the year is known, and it covers both


def _with_reports(c, managed, reports, table=()):
    c.tm_managers = {1: [(t, {"games": n, "won": n, "drawn": 0, "lost": 0, "first": a, "last": b, "known": known, "seasons": list(more[0]) if more else [(a, b, n)]}) for t, n, a, b, known, *more in reports]}
    try:
        return managing({"managed": managed, "manager_record": list(table), "known_as": "Man"}, 1, "Man", None, c, Issues(), {})
    finally:
        c.tm_managers = {}


def test_a_namesake_on_a_clubs_list_of_managers():
    """"Dante" managed Sport Recife in 1956; the page of that name is about the defender born in 1983. Virgilio Fossati did lead Inter at 18: his own page says so too."""
    from coaches import namesakes_on_a_list
    job = lambda start, *src: {"start": start, "src": set(src)}
    gone = lambda s, born, died=None: bool(namesakes_on_a_list([s], born, died))
    assert gone(job(1956, "L"), 1983) and gone(job(1971, "L"), 1976) and gone(job(2018, "L"), 1925, 1978) and gone(job(1984, "L"), None, 1950) and gone(job(2015, "L"), 1903)
    assert not gone(job(1909, "W", "L"), 1891) and not gone(job(2004, "L"), 1970) and not gone(job(None, "L"), 1983) and not gone(job(1956, "L"), None)


def test_one_manager_at_a_time():
    """Two pages say "present" at Hearts of Oak; the manager of 2024 followed the one of 2023."""
    from coaches import no_longer_in_charge
    row = lambda man, team, start, now=1, sure=0, role="manager": (man, 1, team, start and f"{start}-01-01", "year", None, None, now, role, None, None, None, None, "W", 1, sure)
    gone = lambda *rows: [r[0] for r in no_longer_in_charge(rows)]
    assert gone(row(1, 9, 2023), row(2, 9, 2024)) == [1] and gone(row(1, 9, 2021), row(2, 9, 2021)) == [] and gone(row(1, 9, 2023), row(2, 8, 2024)) == []
    assert gone(row(1, 9, 2023, sure=1), row(2, 9, 2024)) == [] and gone(row(1, 9, 2023, sure=1), row(2, 9, 2024, sure=1)) == [1]
    assert gone(row(1, 9, 2023), row(2, 9, 2024, now=0)) == [] and gone(row(1, 9, 1999), row(1, 9, 2012)) == [1] and gone(row(1, 9, 2023), row(2, 9, None)) == []
