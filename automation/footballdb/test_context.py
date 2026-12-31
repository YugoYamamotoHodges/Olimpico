"""What a club name means for one person, and how a page that isn't a football club's own is understood."""
from collections import defaultdict

from context import Context

ENGLAND, ICELAND = 21, 189


class NoWikidata:
    f, d = {}, {}
    one = staticmethod(lambda i, prop: None)
    items = staticmethod(lambda i, prop: [])


def context():
    c = Context(lambda msg: None)
    c.wd = NoWikidata()
    def team(tid, title, name, country, founded=None, dissolved=None):
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": country, "page": {"name": name, "founded": founded, "dissolved": dissolved}, "box": "club", "match_names": {c.fold(name), c.fold(title)}}
        c.titles.add(title, tid, "club")
        c.titles.qid[tid] = tid
    team(1, "Dover F.C.", "Dover", ENGLAND, "1891-01-01", "1983-01-01")
    team(2, "Dover Athletic F.C.", "Dover Athletic", ENGLAND, "1983-01-01")
    team(3, "FH (men's football)", "FH", ICELAND)
    team(4, "Haukar (men's football)", "Haukar", ICELAND)
    return c


def test_the_year_tells_two_clubs_with_one_name_apart():
    c = context()
    for tid, n in ((1, 4), (2, 6)):
        for _ in range(n):
            c.labels.add("dover", [tid])
    here = ({ENGLAND}, set())
    assert c.usual("dover", *here, year=1975) == 1 and c.usual("dover", *here, year=1983) == 2 and c.usual("dover", *here, year=1999) == 2
    assert c.usual("dover", *here) is None                  # no year: nobody can tell
    assert c.usual("dover", {ICELAND}, set(), year=1999) is None


def test_a_link_to_a_whole_sports_club_means_its_football_team():
    c = context()
    sports_club = "Fimleikafélag Hafnarfjarðar"
    c.people = [(f"Player {i}", [(sports_club, "FH"), ("Haukar (men's football)", "Haukar")], [], [], []) for i in range(3)]
    c.first_years = [[(2001, 100), (2006, 50)]] * 3
    for i in range(3):
        c.titles.add(f"Player {i}", 100 + i, "person")
        c.titles.qid[100 + i] = 100 + i
    c.player_spells = lambda: [(100 + i, t, y) for i in range(3) for t, y in ((3, 2001), (4, 2006))]
    assert c.team_id(sports_club) is None
    c.align()
    assert c.team_id(sports_club) == 3
