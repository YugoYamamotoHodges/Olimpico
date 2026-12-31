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
