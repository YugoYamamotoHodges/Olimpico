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
    c.labels.add("armadale", [1]); c.labels.add("armadale", [1]); c.labels.add("armadale", [1])
    assert c.usual("armadale", *here, year=1960) == 1 and c.usual("armadale", *here, year=2026) is None       # that club was long gone
    assert c.usual("armadale", {ENGLAND}, {1}, year=2026) == 1                                                 # but another source names it


def test_a_name_that_hardly_anybody_links_means_the_only_club_called_so_in_his_countries():
    c = context()
    c.countries = Countries()
    here = ({ENGLAND, ICELAND}, set())
    what = lambda name, around=here, year=None, **more: c.resolve(more.get("title"), name, {}, around, None, year, more.get("national", False))
    assert what("Haukar") == (4, "same name") and what("Dover Athletic FC", year=1990) == (2, "same name")
    assert what("Dover FC", year=1960) == (1, "same name")
    assert what("Dover FC", year=2001)[1] == what("Haukar", ({ENGLAND}, set()))[1] == what("Haukar II")[1] == "name only"       # closed by then; no club of his countries; its second team
    assert what("Haukar", title="Haukar (Norway)")[1] == what("Haukar", national=True)[1] == "name only"
    c.teams[3]["match_names"] = {"fh", "haukar fh"}
    c.teams[4]["match_names"] = {"fc haukar"}
    c.called = None
    assert what("Haukar") == (4, "same name") and what("SC Haukar")[1] == "name only"            # "SC" and "FC" speak of two clubs
    c.own[4] = (400, 1950)                                  # everybody links a big club: the bare name is likely somebody else
    assert what("Haukar")[1] == "name only" and what("FC Haukar") == (4, "same name")
    for _ in range(3):
        c.labels.add("fc haukar", [99])                     # others say what it means
    assert what("FC Haukar")[1] == "name only"


def test_a_club_whose_link_leads_to_a_national_team():
    """Somebody made [[Soviet Union national football team|L.R. Vicenza]] out of Giorgio Puia's years at Vicenza."""
    c = context()
    c.countries = Countries()
    c.teams[5] = {"id": 5, "title": "Iceland national football team", "kind": "national", "country": ICELAND, "page": {"name": "Iceland", "founded": None, "dissolved": None}, "box": "national", "match_names": {"iceland"}}
    c.titles.add("Iceland national football team", 5, "national")
    c.titles.qid[5] = 5
    for _ in range(4):
        c.labels.add("haukar", [4])
    here = ({ICELAND}, set())
    what = lambda name, national=False: c.resolve("Iceland national football team", name, {}, here, None, 1999, national)
    assert what("Haukar")[0] == 4 and what("Iceland") == what("Iceland", True) == what("Haukar", True) == (5, "link")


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


def test_an_old_name_that_leads_to_another_club_of_the_same_league():
    c = context()
    c.titles.redirect.update({"PKNS F.C.": "Dover F.C.", "Dover FC (1891)": "Dover F.C.", "Dover Town F.C.": "Dover F.C."})
    c.teams[9] = {"id": 9, "title": None, "label": "Dover reserves", "kind": "club", "country": ENGLAND, "page": None, "box": "wikidata", "match_names": {"pkns fc"}}
    table = lambda *clubs: {"clubs": [[title, name, None, None] for title, name in clubs]}
    seasons = [{"title": str(y), "standings": [table(("Dover F.C.", "Dover"), ("PKNS F.C.", "PKNS"), ("Dover Town F.C.", "Dover Town"))]} for y in (2004, 2005)]
    for pages, club in ((seasons[:1], 1), (seasons, 9)):           # one table can have a slip
        c.facts = {"competition": pages}
        c.split_up()
        assert [c.team_id(t) for t in ("PKNS F.C.", "PKNS FC", "Dover F.C.", "Dover FC (1891)", "Dover Town F.C.")] == [club, None, 1, 1, 1]      # nobody knows a Dover Town


def test_a_link_to_a_league_or_to_a_namesake_abroad_means_no_club():
    """[[Premier Soccer League|Real Rovers]] says nothing about the league's page; the Serbians of FK Sopot are listed at KP Sopot of Poland in Wikidata."""
    for page, shown, other, want in (("Fimleikafélag Hafnarfjarðar", "FH", "league", None), ("FH II", "FH", None, None), ("Fimleikafélag Hafnarfjarðar", "FH", "abroad", None), ("Fimleikafélag Hafnarfjarðar", "FH", None, 3)):
        c = context()
        c.people = [(f"Player {i}", [(page, shown), ("Haukar (men's football)", "Haukar")], [], [], []) for i in range(3)]
        c.first_years = [[(2001, 100), (2006, 50)]] * 3
        for i in range(3):
            c.titles.add(f"Player {i}", 100 + i, "person")
            c.titles.qid[100 + i] = 100 + i
        c.player_spells = lambda: [(100 + i, t, y) for i in range(3) for t, y in ((3, 2001), (4, 2006))]
        c.contests = {page} if other == "league" else set()
        c.teams[4]["country"] = 99 if other == "abroad" else c.teams[3]["country"]
        c.align()
        assert c.team_id(page) == want


def test_a_club_once_called_like_a_second_team():
    """FC Kazanka Moscow was Lokomotiv-2 before; a link with the old name means the same team, not the second team of Kazanka."""
    c = context()
    c.facts, c.people = {"competition": []}, []
    c.align = c.eras = lambda: None
    c.teams[3]["title"] = "FC Kazanka Moscow"
    for t in ("FC Kazanka Moscow", "FC Lokomotiv-2 Moscow"):
        c.titles.add(t, 3, "club")
    c.side_of, c.countries = lambda t, words: 9, Countries()
    assert c.link_id("FC Lokomotiv-2 Moscow", "FC Lokomotiv-2 Moscow") == 9
    c.learn()
    assert c.link_id("FC Lokomotiv-2 Moscow", "FC Lokomotiv-2 Moscow") == c.link_id("FC Kazanka Moscow", "FC Lokomotiv-2 Moscow") == 3
    assert c.link_id("FC Kazanka Moscow", "FC Kazanka-2 Moscow") == 9


def test_the_second_teams_name_among_the_names_of_a_club():
    c = context()
    class Facts:
        f = {1: {"label": ["TSG 1899 Hoffenheim"], "alias": ["1899 Hoffenheim", "1899 Hoffenheim II", "TSG Hoffenheim", "TSG Hoffenheim II", "Hoffenheim Academy"]}, 2: {"label": ["Willem II"], "alias": ["Willem", "Willem II Tilburg"]}}
    assert c.match_names("TSG 1899 Hoffenheim", "TSG Hoffenheim", Facts, 1) == {"tsg 1899 hoffenheim", "1899 hoffenheim", "tsg hoffenheim", "hoffenheim academy"}       # there is no plain "Hoffenheim" here
    assert c.match_names("Willem II (football club)", "Willem II", Facts, 2) == {"willem ii", "willem", "willem ii tilburg"}


def test_what_a_category_is_about():
    c = context()
    c.facts = {"competition": []}
    c.align = c.eras = lambda: None
    fh, haukar = c.teams[3]["title"], c.teams[4]["title"]
    c.teams[9] = {**c.teams[4], "title": None, "kind": "reserve", "parent": 3, "match_names": {"fh ii"}}
    c.side_of = lambda t, words: 9 if t == 3 else None
    cats = [f"{fh} players", f"{fh} II players", f"{fh} wartime guest players", "Stella Maris players"]
    c.people = [(f"Player {i}", [(fh, "FH"), (haukar, "Haukar")], cats, [], []) for i in range(6)]
    c.learn()
    assert c.cat_team == {cats[0]: 3, cats[1]: 9}


@pytest.mark.parametrize("name, want", [
    ("[[Al-Salt SC|Al-Salt (loan)]]", "Al-Salt"), ("[[Xewkija Tigers", "Xewkija Tigers"), ('rowspan="6" Doncaster Rovers', "Doncaster Rovers"), ("FC Gagra[ru]", "FC Gagra"), ("Wivenhoe Town - loan", "Wivenhoe Town"),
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


def test_the_category_knows_which_club_of_one_name_is_meant_but_not_against_the_written_name():
    c = context()
    def club(tid, title, founded, dissolved=None, own=(0, None), names=()):
        c.teams[tid] = {"id": tid, "title": title, "kind": "club", "country": 26, "page": {"name": title, "founded": f"{founded}-01-01", "dissolved": f"{dissolved}-01-01" if dissolved else None},
                        "box": "club", "match_names": {c.fold(x) for x in (title, *names)}}
        c.own[tid] = own
    c.own, c.heirs = {}, {}
    club(601, "Real Ávila CF", 1923, own=(19, 2002)); club(602, "Real Madrid CF", 1902, own=(677, 1916), names=["Real Madrid"])
    club(611, "F.C. United of Manchester", 2005, own=(164, 2008)); club(612, "Manchester United F.C.", 1878, own=(1101, 1903))
    club(621, "RWDM Brussels FC", 1932, 2014, own=(127, 2003)); club(622, "RWD Molenbeek (1909)", 1909, 2002, own=(117, 1969), names=["RWDM"])
    club(631, "Royal Excelsior Mouscron", 1922, 2009, own=(43, 1994)); club(632, "Royal Excel Mouscron", 1922, 2022, own=(191, 2013))
    assert c.filed_as(601, 1987, 1992, {602}, {601}, "Ávila") is None                            # filed under Real Madrid for other years
    assert c.filed_as(611, 2005, 2005, {612}, {611}, "FC United of Manchester") is None
    assert c.filed_as(621, 2000, 2002, {622}, {621}, "RWDM Brussels") == 622                     # the page of today's club has taken over the links of the old one
    assert c.filed_as(631, 2005, 2006, {632}, {631}, "Mouscron") is None                         # nobody is filed under the new one before 2013
    c.heirs[621] = (622, 1932, 2002)
    assert c.filed_as(621, 2000, 2002, {622}, {621}, "RWDM Brussels FC") == 622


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


def test_a_club_whose_box_is_on_the_page_of_its_town():
    """FC Brugg has its box on the page of Brugg, Real Terme on the page of Galzignano Terme. A page about the club itself may leave out "FC"."""
    apart = Context.named_apart
    assert apart("FC Brugg", "Brugg") and apart("Real Terme", "Galzignano Terme") and apart("Hokuto Bank SC", "Hokuto Bank")
    assert not apart("Al-Hilal United", "Al-Hilal United FC") and not apart("UNAM FC", "UNAM F.C.") and not apart("Brugg", "Brugg") and not apart("", "Brugg")


def test_lists_of_players_who_had_gone():
    """Pablo Zabaleta stood in Manchester City's squad of 2017–18 because the table "Transfers out" has a column for his number."""
    from context import away
    for h in (["Players", "Out on loan"], ["Transfers", "Out"], ["Transfers and loans", "Transfers out"], ["Out (winter)"], ["Transfers", "Departures"], ["On loan"], ["Out on loan from previous season"]):
        assert away(h), h
    for h in (["First-team squad"], ["Transfers and loans", "Loans in"], ["Squad", "Left club during season"], ["Players", "Players in on loan"], ["Other departments"], ["Departed during season"]):
        assert not away(h), h


def test_when_a_list_of_players_is_complete():
    """"List of Manchester United F.C. players" names everybody, the list of a small club only its best: silence counts for the first alone."""
    c = context()
    c.people = [(f"Player {i}", [("Dover Athletic F.C.", "Dover Athletic"), ("Haukar (men's football)", "Haukar")], ["Dover Athletic F.C. players", "Haukar players"], [], []) for i in range(40)]
    c.first_years = [[(1990 + i // 2, 10), (2000, 5 if i < 14 else None)] for i in range(40)]
    c.cat_team = {"Dover Athletic F.C. players": 2, "Haukar players": 4}
    c.listed = defaultdict(list, {f"Player {i}": [(2, {}), (4, {})] for i in range(40) if i < 20 or i % 3})
    c.complete_lists()
    assert {y for t, y in c.all_listed if t == 2} == {1993, 1994, 1995} and not any(t == 4 for t, _ in c.all_listed)             # before, fewer than 15 men are near; from 1996 on, some of them aren't in the list; 14 men are too few to tell
    assert c.first_years is None


def test_the_season_a_date_belongs_to():
    """Urawa's squad in January 2027 is still that of 2026; a player who left in 2024 wore his number in 2024, whatever season the club's page shows."""
    from context import Context
    ctx = Context.__new__(Context)
    ctx.teams = {1: {"page": {"season_page": "2026 Urawa Red Diamonds season"}, "country": 17}, 2: {"page": {"season_page": "2026–27 SSC Bari season"}, "country": 38}, 3: {"page": {}, "country": 17}}
    ctx.calendar = {17: True}
    label = ctx.season_label
    assert label(1, "2027-01-10") == ("2026", 2026) and label(1, "2026-10-30") == ("2026", 2026) and label(1, "2024-03-01") == ("2024", 2024)
    assert label(2, "2026-10-30") == ("2026–27", 2026) and label(2, "2018-03-01") == ("2017–18", 2017) and label(3, "2020-03-01") == ("2020", 2020)


def test_a_club_from_a_television_series():
    """Ted Lasso's A.F.C. Richmond has a page with a club's box; it has never been in the Premier League."""
    from context import _NO_CLUB_CATS
    assert _NO_CLUB_CATS.search("Fictional association football clubs") and not _NO_CLUB_CATS.search("Association football clubs established in 1897")


def test_a_letter_in_brackets_is_a_town_in_argentina():
    """Central Córdoba (R) play in Rosario, Talleres (C) in Córdoba. In Germany "(A)" are the amateurs. And "(amateurs)" behind a Ukrainian club is the championship it played in."""
    c = context()
    c.countries = Countries()
    for i, land in ((31, "Argentina"), (32, "Germany"), (33, "Ukraine"), (34, "England")):
        c.countries.add(i, land)
    for i, title, home in ((41, "Talleres de Córdoba", 31), (42, "FC Bayern Munich", 32), (43, "FC Rukh Lviv", 33), (44, "Croydon F.C.", 34), (45, "Liverpool F.C.", 34)):
        c.teams[i] = {"id": i, "title": title, "kind": "club", "country": home, "page": None, "box": "club", "match_names": {c.fold(title)}}
        c.titles.add(title, i, "club")
        c.titles.qid[i] = i
    c.side_of = lambda t, words: -t
    assert c.link_id("Talleres de Córdoba", "Talleres (C)") == 41 and c.link_id("FC Bayern Munich", "Bayern Munich (A)") == -42
    assert c.link_id("FC Rukh Lviv", "Rukh Vynnyky", "amateurs") == 43 and c.link_id("FC Rukh Lviv", "Rukh Vynnyky", "reserves") == -43
    assert c.link_id("Croydon F.C.", "Croydon Amateurs") == 44 and c.link_id("Liverpool F.C.", "Liverpool Reserves") == -45
