"""What a club name means for one person, and how a page that isn't a football club's own is understood."""
from collections import defaultdict

import pytest

from context import _ABOUT_ONE, _ABOUT_TEAMS, _NO_NAME, _NOT_A_TEAM, Context, tidy
from teams import Countries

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


@pytest.mark.parametrize("name, want", [
    ("[[Al-Salt SC|Al-Salt (loan)]]", "Al-Salt"), ("[[Xewkija Tigers", "Xewkija Tigers"), ('rowspan="6" Doncaster Rovers', "Doncaster Rovers"), ("Wivenhoe Town - loan", "Wivenhoe Town"),
    ("South United F.C. (On Loan)", "South United F.C."), ("fr:FC Blida", "FC Blida"), ("Loanhead Mayflower", "Loanhead Mayflower"), ("Barretos-SP Loan", "Barretos-SP"), ("?Al-Merrikh", "Al-Merrikh"), ("AC Milan", "AC Milan"),
])
def test_tidy(name, want):
    assert tidy(name) == want


@pytest.mark.parametrize("name", ["did not play", "No league championship was held", "FK Sarajevo Total", "1974–75 Divizia B", "2009 Club León season", "1936 in association football", "2015-2017 Brisbane Roar Football Club", "sub-17", "Free agent", "1999 Indiana Hoosiers men's soccer team"])
def test_not_a_team(name):
    assert _NOT_A_TEAM.search(name)


@pytest.mark.parametrize("name", ["1860 Munich", "1922 Konyaspor", "1874 Northwich F.C.", "Total Network Solutions", "Notts County", "U Craiova 1948", "Nonesuch Rovers", "1913/23 Schifferstadt", "Eastern Coach Works", "President Club Quetta", "Division One Rovers"])
def test_a_team(name):
    assert not _NOT_A_TEAM.search(name) and not _NO_NAME.search(name)


def test_national_sides_without_a_page_have_one_spelling():
    c = context()
    c.countries = Countries()
    c.countries.add(159, "Russia")
    c.nation_sides = {}
    a, b = c.small_team("Russia U-15"), c.small_team("Russia U15")
    assert a == b and c.teams[a]["label"] == "Russia U15" and c.teams[a]["kind"] == "national youth" and c.teams[a]["country"] == 159
    assert c.teams[c.small_team("Wivenhoe Town - loan")]["label"] == "Wivenhoe Town"


def test_clubs_of_one_name_one_after_the_other():
    c = context()
    def club(tid, title, founded, dissolved=None, name=None):
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": 26, "page": {"name": name or title, "founded": f"{founded}-01-01", "dissolved": f"{dissolved}-01-01" if dissolved else None}, "box": "club", "match_names": {c.fold(title)}}
    club(501, "AC Cesena", 1940, 2018); club(502, "Cesena FC", 2018)
    club(511, "Minnesota United FC", 2015); club(512, "Minnesota United FC (2010–2016)", 2010, 2017)
    club(521, "CD Logroñés", 1940, 2009); club(522, "UD Logroñés", 2009); club(523, "SD Logroñés", 2009)
    club(531, "San Fernando CD", 1943); club(532, "UD San Fernando", 1970)          # two clubs side by side
    c.find_lines()
    assert c.in_time(502, 2005, 2007) == 501 and c.in_time(501, 2019, 2021) == 502
    assert c.in_time(502, 2016, 2020) == 502 and c.in_time(501, 2016, 2020) == 501   # both existed: the page's choice stands
    assert c.in_time(511, 2013, 2014) == 512 and c.in_time(511, 2018, None) == 511
    assert c.in_time(521, 2012, 2013) == 521                                          # two heirs: no telling which
    assert c.lineage[501] == c.lineage[502] and c.lineage[511] == c.lineage[512]
    assert 531 not in c.line and not (c.lineage.get(522) == c.lineage.get(523) != None)
    assert c.in_time(531, 1950) == 531 and c.in_time(None, 1950) is None


@pytest.mark.parametrize("name, kind", [
    ("Kunimi H.S.", "youth"), ("Funabashi High School", "youth"), ("Meiji University", "college"), ("Kanoya Taiiku Daigaku", "college"), ("University of Tsukuba", "college"),
    ("Loughborough University F.C.", "club"), ("Royton Town", "club"), ("University Inter Port Moresby", "club")])
def test_schools_and_universities_are_no_clubs(name, kind):
    c = context()
    c.countries = Countries()
    assert c.teams[c.small_team(name)]["kind"] == kind


@pytest.mark.parametrize("title, about, club", [
    ("History of Dundalk F.C. (1903–1965)", True, "Dundalk F.C."), ("List of Cork City F.C. players", True, "Cork City F.C."), ("2009 Club León season", True, "Club León"),
    ("Chinese football clubs in Asian competitions", True, None), ("Guangzhou derby", True, None), ("Football in London", True, None),
    ("FC Derby", False, None), ("Stadium Casablanca", False, None), ("The Football League XI", False, None), ("BK Derby", False, None),
])
def test_pages_about_clubs(title, about, club):
    assert bool(_ABOUT_TEAMS.search(title)) == about
    if club:
        assert _ABOUT_ONE.sub("", title) == club
