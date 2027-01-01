"""Leagues: their kind, their level through the years, and what a league's name means in a country and a year."""
from collections import Counter
from types import SimpleNamespace

from leagues import country_named, division, is_league_page, kind_of, league_levels, levels, levels_of, life, meanings, meant, nearest, now, season_name
from teams import Countries


def test_a_league_that_changed_level():
    """England's First Division was the top level until 1991-92 and the second one after that."""
    assert levels("1 (1888–1992) 2 (1992–2004)") == [(1, 1888, 1991), (2, 1992, 2004)]
    assert levels("2 (1999–present) 1 (1955–1999)") == [(1, 1955, 1998), (2, 1999, None)]
    assert levels("3 (1965–1967, 1977–2019 & 2021–present) 4 (2019–2021)") == [(3, 1965, 1967), (3, 1977, 2018), (4, 2019, 2020), (3, 2021, None)]
    assert levels("1 (until 1992) 2–4 (from 1992)") == [(1, None, 1991), (2, 1992, None)]
    assert levels("until 1994: Level 3 since 1995: Level 4") == [(3, None, 1994), (4, 1995, None)]
    assert levels("[[South Korean football league system|2 (2003–2012) 3 (2013–2019)]]") == [(2, 2003, 2012), (3, 2013, 2019)]
    assert levels("3 (1964–1983 as Division Two) 3 (1983–1990 as Division One) 4 (1992–2019 as Division Three)") == [(3, 1964, 1990), (4, 1992, 2019)]
    assert now([(3, 1977, 2018), (4, 2019, 2020), (3, 2021, None)]) == 3


def test_a_level_without_years():
    assert [levels(x) for x in ("1", "Levels 7–8", "Level 12 (Premier Division) Level 13 (Division 1)", "5 Step 1 (National League System)", "1 (3 tiers)", "Tschammerpokal", "")] \
        == [[(1, None, None)], [(7, None, None)], [(12, None, None)], [(5, None, None)], [(1, None, None)], [], []]
    assert levels("Regional Level 1. State Level 3-5. National Level 4-7.") == [(4, None, None)]


def test_the_categories_correct_a_plain_number():
    assert league_levels("4", ["Top-level domestic association football leagues in Africa"]) == [(1, None, None)]          # Sudan: four divisions
    assert league_levels("1", ["Second-level domestic association football leagues in Asia"]) == [(2, None, None)]
    assert league_levels("6", ["Fifth-level domestic association football leagues in Europe"]) == [(6, None, None)]         # the page was brought up to date, its category not yet
    assert league_levels("", ["Defunct third-level football leagues in Europe"]) == [(3, None, None)]
    assert league_levels("", [], 2) == [(2, None, None)]
    assert league_levels("", []) == []


def test_kinds():
    top = "Top-level domestic association football leagues in Europe"
    assert kind_of("Premier League", ["Premier League", "Men's football leagues in England", top]) == "league"
    assert kind_of("Liga F", ["Women's football leagues in Spain"]) == "women"
    assert kind_of("Segunda Federación (women)", []) == "women"
    assert kind_of("Primera División de Futsal", ["Futsal leagues in Spain"]) == "futsal"
    assert kind_of("Major Arena Soccer League", ["Indoor soccer leagues in the United States"]) == "indoor"
    assert kind_of("North American Soccer League", ["Defunct soccer leagues in the United States", "Defunct indoor soccer leagues in the United States"]) == "league"
    assert kind_of("Campeonato Paulista", ["State football leagues in Brazil"]) == kind_of("Campeonato Piauiense Second Division", []) == "state league"
    assert kind_of("Campeonato Brasileiro Série A", ["Football leagues in Brazil"]) == "league"
    assert kind_of("Campionato Primavera 1", ["Youth football leagues in Europe"]) == "youth"
    assert kind_of("MLS Reserve League", ["Reserve association football leagues"]) == "reserve"
    assert kind_of("Beloften Eredivisie", ["Football leagues in the Netherlands"]) == kind_of("SPFL Development League", []) == "reserve"
    assert kind_of("U21 Ligi", ["Football leagues in Turkey"]) == kind_of("FUFA Juniors League", []) == "youth"
    assert kind_of("USL Premier Development League", ["Soccer leagues in the United States"]) == "league"
    assert kind_of("MLS Next Pro", ["Reserve association football leagues"], 3) == "league"
    assert kind_of("Scottish Junior Football North Division One", ["Scottish Junior Football Association"]) == "league"     # "junior" is a grade of adult football there
    assert kind_of("Midland Football League (1889)", ["Reserve football leagues in England", "Defunct football leagues in England"]) == "league"
    assert kind_of("The Football Combination", ["Reserve football leagues in England", "1915 establishments in the United Kingdom"]) == "reserve"
    assert kind_of("Alberta Premier League", ["Soccer leagues in Canada", "Women's soccer leagues in Canada", "Third-level domestic association football leagues in North America"]) == "league"
    assert kind_of("National Professional Soccer League (1984–2001)", ["Defunct indoor soccer leagues in the United States", "Defunct soccer leagues in Canada"]) == "indoor"
    assert kind_of("Norwegian Bandy Premier League", ["Bandy competitions in Norway"]) == kind_of("Torneo de la URBA", ["Rugby union leagues in Argentina"]) == "other sport"
    assert kind_of("Calcutta Premier Division", ["Regional football leagues in India"]) == "state league" and kind_of("I-League", ["Football leagues in India"]) == "league"      # the same players, a few months later
    assert kind_of("2. Bundesliga relegation play-offs", ["Football leagues in Germany"]) == "cup"
    assert kind_of("Copa Perú", []) == kind_of("UEFA Europa League", []) == kind_of("EFL Trophy", []) == "cup"


def test_the_league_behind_the_page_of_a_season():
    assert season_name("2016–17 EFL League Two") == "EFL League Two"
    assert season_name("2025 Major League Soccer season") == "Major League Soccer"
    assert season_name("Serie A 2002–03") == "Serie A"
    assert season_name("Premier League") is season_name(None) is season_name("1991–92 in English football") is None
    assert is_league_page("North American Soccer League (2011–2017)") and is_league_page("V liga") and is_league_page("V.League 1")
    assert not any(is_league_page(x) for x in ("2016–17 EFL League Two", "Brazil v Germany (2014 FIFA World Cup)", "Liverpool 9–0 Crystal Palace (1989)"))


def test_one_name_two_leagues():
    """"NASL" was one league until 1984 and another one from 2011."""
    votes = [(1, Counter({1975: 300, 1980: 400}), 1), (2, Counter({2012: 20, 2015: 30}), 1)]
    assert [nearest(votes, y) for y in (1978, 2013, 2016, None)] == [1, 2, 2, 1]
    assert nearest([], 1978) is None


class Titles:
    names = {}

    def final(self, t):
        return t


def builder():
    """England with the First Division, the Championship that took over its level in 2004, and the page of the whole Football League."""
    from build import Builder
    b = Builder.__new__(Builder)
    b.ctx = SimpleNamespace(titles=Titles(), countries=SimpleNamespace(row={21: {"name": "France"}}), teams={7: {"country": 21, "kind": "club"}, 8: {"country": 22, "kind": "club"}, 9: {"country": 21, "kind": "reserve"}}, team_id=lambda club: 7, sides={7: [9]}, side_of=lambda t, words: 9)
    b.leagues, b.other_leagues, b.systems = {"Football League First Division": 1, "EFL Championship": 2, "English Football League": 3, "Championnat National 1": 4, "Championnat National 2": 5}, {"Liga F"}, {3}
    b.league_life = {1: (1888, 2003), 2: (2004, None), 3: (1888, None), 6: (1893, 1974)}
    b.leagues["Scottish Division One"], b.unnamed = 6, {22: "Scotland"}
    b.league_kind = {n: "league" for n in range(1, 7)}
    b.league_levels = {1: [(1, 1888, 1991), (2, 1992, 2003)], 2: [(2, None, None)], 3: [(1, 1888, 1891)], 4: [(4, None, None)], 5: [(5, None, None)]}
    b.club_leagues, b.guests, b.home_names, b.league_tables, b.league_titles = {}, {}, None, {}, {}
    b.league_home = {1: 21, 2: 21, 3: 21, 4: 30, 5: 30, 6: 22}
    b.ctx.divisions = Counter({("Football League First Division", "First Division", "Leeds United F.C.", y): 9 for y in range(1970, 2004)}
                              | {("EFL Championship", "First Division", "Leeds United F.C.", 1996): 40, ("English Football League", "First Division", "Leeds United F.C.", 1966): 3, ("EFL Championship", "Championship", "Leeds United F.C.", 2010): 9})
    b.learn_divisions()
    return b


def test_the_words_decide_where_the_link_can_not():
    b = builder()
    assert b.league_id("Football League First Division", "First Division", 7, 1995) == 1
    assert b.league_id(None, "First Division", 7, 1995) == 1                    # later rows leave the link out
    assert b.league_id("EFL Championship", "First Division", 7, 1996) == 1      # it did not exist yet
    assert b.league_id("1966–67 English Football League", "First Division", 7, 1966) == 1
    assert b.league_id("English Football League", "Some Division", 7, 1966) == 3
    assert b.league_id(None, "Championship", 7, 2012) == 2
    assert b.league_id(None, None, 7, 1995) is None                             # a table without a column for the division
    assert b.league_id("Liga F", "First Division", 7, 1995) is None


def test_a_name_that_moved_to_another_league():
    """Until 2026 "Championnat National 2" was France's fourth level; now the fifth has that name."""
    b = builder()
    assert [b.league_id("Championnat National 2", "National 2", 7, y) for y in (2019, 2025, 2026)] == [4, 4, 5]


def test_the_league_before_the_one_a_link_leads_to():
    """Liverpool's rows of 1933 say "Premier League". The league of that time is meant, where one is known."""
    same = lambda t: t
    for title, year, want in (("Premier League", 1990, "Football League First Division"), ("Premier League", 1992, "Premier League"), ("EFL Championship", 1996, "Football League First Division"), ("EFL Championship", 1990, "EFL Championship"),
                              ("Scottish Premiership", 2005, "Scottish Premier League"), ("Scottish Premiership", 1980, "Scottish Football League Premier Division"), ("Scottish Premier League", 2014, "Scottish Premiership"),
                              ("Primera Federación", 2015, "Segunda División B"), ("TFF 2. Lig", 1995, "TFF 1. Lig"), ("TFF 2. Lig", None, "TFF 2. Lig"), ("2015 North American Soccer League", 2015, "2015 North American Soccer League"),
                              ("North American Soccer League", 2015, "North American Soccer League (2011–2017)"), ("Championnat National 2", 2015, "Championnat National 1"), ("Championnat National 2", 2026, "Championnat National 2")):
        assert meant(title, year, same) == want
    assert meanings("Scottish Premiership", same) == {"Scottish Premiership", "Scottish Premier League", "Scottish Football League Premier Division"}
    assert meanings("Serie C1", {"Serie C1": "Serie C"}.get) == {"Serie C"}


def test_french_words_beat_the_link():
    """When the pages were renamed, some old links were put right and others weren't; what the reader sees never changed."""
    b = builder()
    b.ctx.teams[10], b.unnamed[30] = {"country": 30, "kind": "club"}, "France"
    assert [b.league_id("Championnat National 2", w, 10, 2010) for w in ("CFA 2", "CFA", "National 2", "National 3")] == [5, 4, 4, 5]
    assert b.league_id("Championnat National 2", "National 2", 10, 2026) == 5


def test_countries_that_renamed_their_leagues():
    """Croatia's "1. HNL" was the top flight until 2022; since then a "First Football League" is the second level, and the old links lead there."""
    assert [division("Croatia", None, w, 2015) for w in ("1. HNL", "Prva HNL", "2. HNL", "3. HNL")] == ["Croatian Football League"] * 2 + ["First Football League (Croatia)", "Second Football League (Croatia)"]
    assert division("Croatia", None, "1. HNL", 2023) is None
    assert division("France", None, "National", 2019) == division("France", "Championnat National 1", "Championnat National", 2019) == "Ligue 3"
    same = lambda t: t
    assert [meant("Slovak First League", y, same) for y in (2000, 2008, 2013)] == ["Slovak First League", "2. Liga (Slovakia)", "Slovak First League"]


def test_words_without_a_link_mean_the_league_at_home():
    """One Belgian page links "Eerste Klasse" to the Dutch amateurs by mistake. The next row has no link."""
    b = builder()
    b.ctx.teams[11] = {"country": 31, "kind": "club"}
    b.leagues["Belgian Pro League"], b.leagues["Eerste Klasse"], b.leagues["Yugoslav First League"], b.league_home[8], b.league_home[9], b.league_home[10] = 8, 9, 10, 31, 30, 38
    b.league_kind.update({8: "league", 9: "league", 10: "league"})
    b.ctx.countries.row[38] = {"name": "Yugoslavia", "is_former": 1}
    b.ctx.team_id = lambda club: 11
    b.ctx.divisions = Counter({("Belgian Pro League", "Eerste Klasse", "A", 1970): 2, ("Eerste Klasse", "Eerste Klasse", "A", 1988): 2, ("Belgian Pro League", "First League", "A", 1993): 2, ("Yugoslav First League", "First League", "A", 1990): 1})
    b.learn_divisions()
    assert b.league_id(None, "Eerste Klasse", 11, 1989) == 8
    assert b.league_id(None, "First League", 11, 1990) == 10                   # the league of a country that is gone was the one at home


def test_the_northern_irish_league_is_not_the_republics():
    assert division("Northern Ireland", "NIFL Premiership", "Irish Premier League", 2005) == division("Northern Ireland", None, "Irish League", 1985) == "Irish Football League"
    assert division("Northern Ireland", None, "Irish League First Division", 1997) == "Irish League First Division"
    assert division("Northern Ireland", "League of Ireland Premier Division", "Irish Premier League", 2005) is None      # Derry City
    assert division("Northern Ireland", None, "League of Ireland Premier Division", 2005) is None
    assert division("Northern Ireland", None, "NIFL Premiership", 2010) is None


def test_a_league_of_the_same_name_abroad():
    """[[Ligue 1]] on an Algerian club's row leads to the French league."""
    b = builder()
    b.ctx.teams[11] = {"country": 31, "kind": "club"}
    b.leagues["Algerian Ligue Professionnelle 1"], b.leagues["Ligue 1"], b.league_home[8], b.league_home[9], b.league_kind[8], b.league_kind[9] = 8, 9, 31, 30, "league", "league"
    b.ctx.team_id = lambda club: 11
    b.ctx.divisions = Counter({("Algerian Ligue Professionnelle 1", "Ligue 1", "USM Alger", 2015): 50, ("Ligue 1", "Ligue 1", "USM Alger", 2016): 4, ("Ligue 1", "French Ligue 1", "USM Alger", 2016): 9})
    b.learn_divisions()
    assert b.league_id("Ligue 1", "Ligue 1", 11, 2016) == 8
    assert b.league_id("Ligue 1", "French Ligue 1", 11, 2016) == 9             # nobody writes that of a league at home
    assert b.league_id("EFL Championship", "Championship", 7, 2010) == 2
    b.ctx.teams[12] = {"country": 32, "kind": "club"}
    b.leagues["KTFF Süper Lig"], b.leagues["Süper Lig"], b.league_home[13], b.league_home[14], b.league_kind[13], b.league_kind[14] = 13, 14, 32, 43, "league", "league"
    assert b.league_id("Süper Lig", "Süper Lig", 12, 2020) == 13               # no other page of Northern Cyprus tells what it means there
    assert b.league_id(None, "KTFF Süper Lig", 12, 2020) == 13 and b.league_id(None, "Süper Lig", 12, 2020) is None


def test_a_last_year_that_can_not_be_right():
    """Estonia's league "folded" in 1944 and was founded again in 1992; the box of Westphalia's league tells of 2008 only."""
    b = builder()
    b.leagues.update({"Meistriliiga": 10, "Oberliga Westfalen": 11, "Scottish Premier League": 12})
    b.league_life.update({10: (1992, 1944), 11: (1977, 2008), 12: (1998, 2012)})
    b.ctx.divisions = Counter({("Meistriliiga", "Meistriliiga", "FC Flora", 2010): 3, ("Oberliga Westfalen", "Oberliga", "TuS Ennepetal", 2000): 70, ("Oberliga Westfalen", "Oberliga", "TuS Ennepetal", 2015): 30,
                               ("Scottish Premier League", "SPL", "Celtic F.C.", 2005): 300, ("Scottish Premier League", "SPL", "Celtic F.C.", 2012): 12})
    b.check_lives()
    assert [b.league_life[n] for n in (10, 11, 12)] == [(1992, None), (1977, None), (1998, 2012)]


def test_a_row_without_a_league_of_its_time():
    """A link to a league that didn't exist yet, or just "1": then it was the league his club was in."""
    b = builder()
    b.club_leagues = {(7, 1985): Counter({1: 9}), (7, 1966): Counter({1: 9})}
    assert b.placed(7, "EFL Championship", "Championship", 1985) == (7, 1)
    assert b.placed(7, "Championnat National 2", "National 2", 1985) == (9, 4)            # a league that existed is another matter: the second team
    assert b.placed(7, None, "1", 1985) == b.placed(7, None, "I", 1985) == (7, 1)
    assert b.placed(7, None, "2", 1985) == b.placed(7, None, None, 1985) == b.placed(7, None, "Reserves", 1985) == (7, None)
    assert b.placed(7, "Liga F", "1", 1985) == (7, None)                                  # the women's league
    assert b.placed(9, "EFL Championship", "Championship", 1985) == (9, None)


def test_the_years_of_a_league():
    assert life({"founded": ["1893–1946 (as Division Two) 1975", []]}) == (1892, None)
    assert life({"first": ["1996", []], "folded": ["2010", []]}) == (1995, 2010)
    assert life({"founded": ["1998", []], "folded": ["2013", []]}, seasons=range(1998, 2013)) == (1998, 2012)      # its last season was 2012–13
    assert life({"founded": ["1992", []]}, seasons=range(1993, 2026)) == (1993, None)                              # the first J. League season
    assert life({"founded": ["1987", []]}, ["2003 disestablishments in China"]) == (1986, 2003)
    assert life({"founded": ["1920", []]}, seasons=[2001, 2002, 2003, 2004, 2005]) == (1919, None)                  # only its latest seasons have pages


def test_levels_in_earlier_years():
    """The box gives today's level; the rest comes from the history told on the page."""
    assert levels_of("Regionalliga Nord", "Germany", "4", []) == [(3, 1994, 2007), (4, 2008, None)]
    assert levels_of("Oberliga Westfalen", "Germany", "5", [])[0] == (3, 1978, 1993)
    assert levels_of("Regionalliga West", "Austria", "3", []) == [(3, None, None)]
    assert levels_of("Western Football League", "England", "9", []) == [(9, 2004, None)] and levels_of("Isthmian League", "England", "7", [])[-2:] == [(6, 1979, 2003), (7, 2004, None)]
    assert levels_of("EFL League One", "England", "3", []) == [(3, None, None)]


def test_divisions_without_a_page():
    """Before 1975 Scotland's First Division was the top flight; the page of that name is about the second level that followed."""
    assert division("Scotland", "Scottish Football League First Division", "Scottish First Division", 1912) == "Scottish Division One"
    assert division("Scotland", None, "Division B", 1950) == "Scottish Division Two"
    assert division("Scotland", None, "Scottish First Division", 1980) is None
    assert division("Scotland", None, "Highland League", 1950) is None
    assert division("Japan", "Japan Soccer League", "JSL Division 2", 1985) == "Japan Soccer League Division 2"
    assert division("Japan", "Japan Soccer League", "JSL Division 1", 1985) is None
    assert division("Iceland", "1. deild karla (football)", "1. deild karla", 1990) == "Besta deild karla"
    assert division("Iceland", "1. deild karla (football)", "1. deild karla", 2005) is None
    assert division("Iceland", None, "1. deild kvenna", 1990) is None
    b = builder()
    assert b.league_id("Football League First Division", "First Division", 8, 1950) == 6


def test_a_link_through_two_names():
    """[[K-League]] leads to the page about the organisation; the top division is meant. Croatia's old titles lead one level too low."""
    where = {"K-League": "K League", "Croatian First Football League": "First Football League (Croatia)"}
    final = lambda t: where.get(t, t)
    assert meant("K-League", 2005, final) == "K League 1"
    assert meant("Croatian First Football League", 2005, final) == "Croatian Football League"
    assert meant("First Football League (Croatia)", 2005, final) == "First Football League (Croatia)"
    assert meant("Super League Greece 2", 2014, final) == "Football League (Greece)"
    assert meant("Super League Greece 2", 2021, final) == "Super League Greece 2"


def test_the_second_team_shows_in_the_division():
    """David Herold's rows say Bayern Munich, but in the fourth level: that was Bayern Munich II."""
    b = builder()
    b.club_leagues = {(7, y): Counter({2: 9}) for y in range(2004, 2010)}
    assert b.placed(7, "EFL Championship", "Championship", 2006) == (7, 2)
    assert b.placed(7, "Championnat National 1", "National 1", 2006) == (9, 4)          # two levels lower
    b.club_leagues[(7, 2007)] = Counter({4: 9})
    assert b.placed(7, "Championnat National 1", "National 1", 2006) == (7, 4)          # they went down the year after: only the year is wrong
    b.club_leagues[(9, 2006)] = Counter({4: 1})
    assert b.placed(7, "Championnat National 1", "National 1", 2006) == (9, 4)          # a row of the second team itself names that league in that year
    assert b.club_league(7, 2006) == 2 and b.club_league(7, 1950) is None

    b.club_leagues = {(7, y): Counter({1: 9}) for y in range(2004, 2010)}
    assert b.placed(7, "EFL Championship", "Championship", 2006) == (7, 1)              # one level lower and nothing else known: a slip
    b.club_leagues[(9, 2008)] = Counter({2: 1})
    assert b.placed(7, "EFL Championship", "Championship", 2006) == (9, 2)              # the second team was there two years later
    b.club_leagues[(9, 2006)] = Counter({4: 1})
    assert b.placed(7, "EFL Championship", "Championship", 2006) == (7, 1)              # but that year it was somewhere else
    assert life({}) == (None, None)


def test_the_league_s_own_table_knows_better():
    """Arne Friedrich's page has Arminia Bielefeld in the Bundesliga in 2000–01. They had gone down the year before and were 13th of the second one."""
    b = builder()
    b.club_leagues = {(7, 2005): Counter({1: 9}), (7, 2006): Counter({2: 12}), (7, 2007): Counter({2: 12})}
    b.league_life[1] = (1888, None)
    row = lambda: b.placed(7, "Football League First Division", "First Division", 2006)
    b.league_levels[1] = [(1, 1888, None)]
    assert row() == (7, 1)                                                              # nothing but players' pages: the year may be the slip
    b.league_tables = {(7, 2006): {2: ("2006–07", 13)}}
    assert row() == (7, 2)
    b.league_tables[7, 2006][1] = "2006–07", None
    assert row() == (7, 1)                                                              # both tables have the club: two clubs that became one
    b.league_levels[1], b.league_tables = [(4, 1888, None)], {(7, 2006): {2: ("2006–07", 13)}}
    assert row() == (7, 1)                                                              # two levels lower it isn't a slip of the league
    b.league_levels[1], b.club_leagues = [(1, 1888, None)], {(9, 2006): Counter({2: 12})}
    of_the_second = lambda: b.placed(9, "Football League First Division", "First Division", 2006)
    assert of_the_second() == (9, 1)
    b.league_tables = {(9, 2006): {2: ("2006–07", None)}}
    assert of_the_second() == (9, 2)                                                    # Lyon's second team had gone down to the National 3 in 2023


def test_a_part_of_a_league():
    """A page that says "Regionalliga Süd" is more exact than the club's own row, which says "Regionalliga"."""
    b = builder()
    b.leagues.update({"Regionalliga": 11, "Regionalliga Süd": 12}), b.league_kind.update({11: "league", 12: "league"}), b.league_home.update({11: 21, 12: 21})
    b.league_levels.update({11: [(4, None, None)], 12: [(4, None, None)]})
    b.club_leagues, b.league_tables = {(7, 2010): Counter({11: 12})}, {(7, 2010): {11: ("2010–11", 3)}}
    assert b.placed(7, "Regionalliga Süd", "Regionalliga Süd", 2010) == (7, 12)
    b.club_leagues, b.league_tables = {(7, 2010): Counter({12: 12})}, {(7, 2010): {12: ("2010–11", 3)}}
    assert b.placed(7, "Regionalliga", "Regionalliga", 2010) == (7, 12)


def test_a_league_that_only_sounds_like_a_part():
    """Spain's Segunda División B was a level below the Segunda División: a row that names it for a club of the Segunda División is about the second team, or a slip."""
    b = builder()
    b.leagues.update({"Segunda División": 11, "Segunda División B": 12}), b.league_kind.update({11: "league", 12: "league"}), b.league_home.update({11: 21, 12: 21})
    b.league_levels.update({11: [(2, None, None)], 12: [(3, 1977, 2021)]}), b.league_life.update({11: (1929, None), 12: (1977, 2021)})
    row = lambda: b.placed(7, "Segunda División B", "Segunda División B", 2010)
    b.club_leagues = {(7, 2010): Counter({11: 12})}
    assert row() == (7, 11)
    b.club_leagues[9, 2011] = Counter({12: 3})
    assert row() == (9, 12)
    b.league_tables = {(7, 2010): {11: ("2010–11", 3), 12: ("2010", 1)}}
    assert row() == (7, 12)                                                             # its own list has the club too
    fits = lambda words, year=2010, team=7: b.fits(team, words, words, year)
    assert fits("Segunda División B") == fits("Segunda División") == 2 and fits("EFL Championship") == 0
    b.league_tables = {}
    assert fits("Segunda División") == 1 and fits("Segunda División B") == 0
    assert fits("Segunda División", 1990) is None and fits("Liga F") is None            # nobody knows where they were; no league of ours


def test_the_league_of_the_match_records():
    """Transfermarkt's "SC1" goes on through the change of name in 2013."""
    b = builder()
    b.leagues.update({"Scottish Premiership": 11, "Scottish Premier League": 12}), b.league_kind.update({11: "league", 12: "league"})
    b.tm_comp = {"SC1": 11, "L1": 1}
    assert [b.tm_division("SC1", y) for y in (2012, 2013, 2026)] == [12, 11, 11] and b.tm_division("L1", 2012) == 1 and b.tm_division("XX", 2012) is None


def test_no_second_team_there():
    """A second team never plays above the first, and England's second teams have no place in the first five levels: there the row is a slip."""
    b = builder()
    b.club_leagues = {(7, 2006): Counter({4: 9}), (9, 2006): Counter({2: 3})}
    assert b.placed(7, "EFL Championship", "Championship", 2006) == (7, 4)
    b.club_leagues = {(7, 2006): Counter({2: 9})}
    assert b.placed(7, "Championnat National 1", "National 1", 2006) == (9, 4)
    b.ctx.countries.row[21]["name"] = "England"
    assert b.placed(7, "Championnat National 1", "National 1", 2006) == (7, 2)


def test_the_country_in_the_categories():
    c = Countries()
    c.add(801, "Israel")
    c.add(155, "Brazil")
    assert country_named(["Defunct football leagues in Israel", "Defunct third-level football leagues in Europe", "Football competitions in Haifa"], c) == {801: 1}
    assert country_named(["State football leagues in Brazil", "Football club competitions in Brazil"], c) == {155: 2}
