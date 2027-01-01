"""Which country a place, a category, a club or a national side belongs to."""
from collections import Counter

import pytest

from build import _BRITISH, _NATION_CATS, _FOOTBALLER, Builder, commonest_nation
from context import _A_CLUB_OF, _CLUB_FROM
from people import century
from teams import COUNTRY_ALIASES, FORMER, OVERSEAS, PARTS, SUCCESSOR, Countries, build_countries, country_from_cats, country_of, team_kind


class NoWikidata:
    f, d = {}, {}
    one = staticmethod(lambda i, prop: None)
    label = staticmethod(lambda i: None)
    def __init__(self, **facts):
        self.facts = facts
    def items(self, i, prop):
        return self.facts.get(prop, {}).get(i, [])


class Pages:
    def __init__(self, ids):
        self.ids = ids
    def id_of(self, title):
        return self.ids.get(title)


def nations():
    page = lambda title, code, conf: {"title": title, "fifa_code": code, "confederation": conf, "name": title}
    rows = [("Serbia national football team", "SRB", "UEFA", 403), ("Serbia and Montenegro national football team", None, "UEFA", 37024), ("Soviet Union national football team", "URS", None, 15180), ("Russia national football team", "RUS", "UEFA", 159), ("Ukraine national football team", "UKR", "UEFA", 212),
            ("Northern Ireland national football team", "NIR", "UEFA", 26), ("Ireland national football team (1882–1950)", "EIR", None, 22890), ("Republic of Ireland national football team", "IRL", "UEFA", 27), ("France national football team", "FRA", "UEFA", 142), ("French Guiana national football team", "GUF", "CONCACAF", 3769),
            ("Bonaire national football team", None, "CONCACAF", 25396), ("Catalonia national football team", "CAT", None, 5705), ("United States men's national soccer team", "USA", "CONCACAF", 30), ("Georgia national football team", "GEO", "UEFA", 230), ("Yugoslavia national football team", "YUG", None, 36704), ("Croatia national football team", "CRO", "UEFA", 224)]
    ids = {t: 1000 + i for i, (t, *_) in enumerate(rows)}
    return build_countries([page(t, code, conf) for t, code, conf, _ in rows], Pages(ids), NoWikidata(P1532={ids[t]: [c] for t, _, _, c in rows})), ids


def test_every_official_national_team_is_a_country():
    (c, teams), ids = nations()
    assert teams[ids["Serbia and Montenegro national football team"]] == 37024 and c.row[37024]["fifa_code"] == "SCG" and c.row[37024]["is_former"] and c.row[37024]["successor_id"] == 403      # no code on its page
    assert teams[ids["Ireland national football team (1882–1950)"]] == 22890 and c.row[22890]["successor_id"] == 26 and c.by_name["ireland"] == 27
    assert teams[ids["Bonaire national football team"]] == 25396 and ids["Catalonia national football team"] not in teams
    assert c.row[15180]["successor_id"] == 159 and c.row[9676]["name"] == "Isle of Man" and c.row[9676]["fifa_code"] is None


@pytest.mark.parametrize("place, country", [
    ("Kyiv, Ukrainian SSR, Soviet Union", 212), ("Kiev, Soviet Union (now Kyiv, Ukraine)", 212), ("Samara, Soviet Union", 15180), ("Vukovar, SR Croatia, Yugoslavia", 224), ("Titograd, SFR Yugoslavia", 36704), ("Belgrade, FR Yugoslavia", 37024),
    ("Cayenne, French Guiana, France", 3769), ("Paris, France", 142), ("Atlanta, Georgia, United States", 30), ("Tbilisi, Georgia", 230), ("Kazan, Russian Empire", 159), ("Belfast, Ireland (now Northern Ireland)", 26), ("Atlantis", None), (None, None),
    ("Čakovec, Republic of Croatia", 224), ("Kazan, Russian Soviet Federative Socialist Republic", 159), ("Osijek, HR - Croatia", 224), ("Zemun. Serbia", 403), ("Monte Carlo, Monaco", 235), ("Newark, New Jersey", None), ("Sydney, New South Wales", None)])
def test_a_birthplace_names_todays_country(place, country):
    assert nations()[0][0].find(place) == country


def test_the_lists_of_countries_fit_together():
    known = set(COUNTRY_ALIASES) | {n for v in PARTS.values() for n in v}
    assert set(SUCCESSOR) <= FORMER and set(PARTS) <= FORMER and not set(PARTS) & {n for v in PARTS.values() for n in v}
    assert not {n for n, others in COUNTRY_ALIASES.items() for o in others if o in PARTS}, "a former country can't be a second name of today's"
    assert "England" in OVERSEAS and {"Serbia", "Slovakia", "Kosovo"} <= known


@pytest.mark.parametrize("seen, best", [
    ({"England": 1260, "Republic of Ireland": 93, "Jamaica": 92, "Wales": 77, "Scotland": 50, "Montserrat": 700}, "England"), ({"Russia": 274, "Soviet Union": 258, "Armenia": 37}, "Russia"), ({"Yugoslavia": 300, "Croatia": 60, "Serbia": 90}, "Yugoslavia"),
    ({"France": 913, "Algeria": 127, "Senegal": 90, "Mali": 1200 - 130}, None), ({"Guam": 2}, None), ({}, None)])
def test_what_a_nationality_word_stands_for(seen, best):
    assert commonest_nation(Counter(seen), {n: {"is_former": n in FORMER} for n in seen}) == best


@pytest.mark.parametrize("category, word", [
    ("English men's footballers", "English"), ("Republic of Ireland expatriate men's association footballers", "Republic of Ireland"), ("American men's soccer players", "American"), ("Men's footballers from Georgia (country)", "Georgia (country)"), ("Men's association footballers from Northern Ireland", "Northern Ireland"),
    ("England men's under-21 international footballers", "England"), ("Kosovo pre-2014 men's international footballers", "Kosovo"), ("Scottish football managers", "Scottish"), ("Republic of Ireland association football managers", "Republic of Ireland"),
    ("S.L. Benfica footballers", None), ("Cruz Azul footballers", None), ("Expatriate men's footballers in Mexico", None), ("Liga MX players", None)])
def test_categories_that_name_a_country(category, word):
    found = [m.group(1) for rx in _NATION_CATS if (m := rx.match(category))]
    assert (found[0] if found else None) == word


def test_a_club_gives_nobody_a_nationality():
    b = Builder.__new__(Builder)
    (c, _), _ = nations()
    b.ctx, b.demonyms = type("Ctx", (), {"countries": c})(), {"serbian": 403, "english": 21}
    c.by_name["real oviedo"] = 29                      # even if a club's name were one
    assert b.nation_from_cats(["Real Oviedo footballers", "Serbian football managers", "Yugoslav men's footballers", "Croatia men's international footballers", "Serbian men's footballers"]) == [403, 224]


def test_british_people_without_a_football_category():
    said = [m.group(1) or m.group(2) for c in ["20th-century English cricketers", "Welsh male sprinters", "Sprinters from Northern Ireland", "British Army officers", "Members of the Order"] if (m := _BRITISH.search(c))]
    assert said == ["English", "Welsh", "Northern Ireland"]


@pytest.mark.parametrize("start, end, born, want", [
    (1889, 1990, 1868, (1889, 1890)), (1893, 1994, 1973, (1993, 1994)), (2008, 2098, 1974, (2008, None)), (1974, 2021, 2002, (None, 2021)), (1910, 1992, None, (1910, None)), (1920, 2021, 1888, (1920, 1921)), (1932, 1947, 1915, (1932, 1947)), (1986, 2018, 1966, (1986, 2018)), (None, 1995, None, (None, 1995))])
def test_years_that_slipped_by_a_century(start, end, born, want):
    assert century(start, end, born) == want


@pytest.mark.parametrize("text, word", [
    ("Namdhari Football Club is an Indian professional football club based in Punjab", "Indian"), ("Flames United SC is a Sint Maarten professional football club that", "Sint Maarten"), ("FC Nuuk is a Greenlandic football club based in", "Greenlandic"), ("Edmonton BTB is a semi-professional Canadian soccer team", "Canadian"),
    ("The club is the oldest in town", None), ("Leonello was one of three illegitimate sons", None)])
def test_the_nationality_in_a_first_sentence(text, word):
    m = _A_CLUB_OF.search(text)
    assert (m.group(1) if m else None) == word


@pytest.mark.parametrize("text, word", [("Belizean football club", "Belizean "), ("Palauan association football club", "Palauan "), ("association football club in Palau", None), ("football club", None), ("Polish sports club from Katowice (1920–1949)", "Polish ")])
def test_the_nationality_in_a_short_description(text, word):
    m = _CLUB_FROM.search(text)
    assert (m.group(1) if m else None) == word


@pytest.mark.parametrize("title, box, cats, classes, kind", [
    ("Greece Olympic football team", "national", [], ["national Olympic football team"], "national youth"), ("Assam football team", "club", ["Santosh Trophy teams"], [], "representative"), ("Dublin county team", "wikidata", [], ["association football club"], "other"), ("Bray Emmets GAA", "wikidata", [], [], "other"),
    ("Drexel Dragons men's tennis", "wikidata", [], [], "other"), ("Tennis Borussia Berlin", "club", ["Football clubs in Berlin"], [], "club"), ("Netherlands Antilles national baseball team", "wikidata", [], [], "other")])
def test_kinds_of_teams(title, box, cats, classes, kind):
    assert team_kind(title, title, box, cats, classes) == kind


def test_a_category_that_only_says_player_makes_no_footballer():
    assert not _FOOTBALLER.search("Association football players not categorized by nationality") and _FOOTBALLER.search("Association football players from Leeds") and _FOOTBALLER.search("English men's footballers")


def test_where_a_club_is():
    (c, _), _ = nations()
    for i, n in ((29, "Spain"), (419, "Peru"), (16, "Canada"), (30, "United States"), (1183, "Puerto Rico"), (229, "Cyprus"), (23681, "Northern Cyprus"), (1028, "Morocco"), (668, "India"), (8646, "Hong Kong"), (837, "Nepal"), (212, "Ukraine"), (159, "Russia")):
        c.add(i, n)
    says = lambda *countries: NoWikidata(P17={9: list(countries)})
    assert country_of(["Football clubs in Galicia (Spain)", "1945 establishments in Spain"], "", 9, c, says(419)) == 29                 # Arosa SC, in Peru according to Wikidata
    assert country_of(["1947 establishments in Spain"], "", 9, c, says(419)) == 29
    assert country_of(["1910 establishments in Spain"], "", 9, c, says(419)) == 419                                                     # borders moved since then
    assert country_of(["1956 disestablishments in Morocco"], "", 9, c, says(29)) == 29                                                   # UD España of Tangier
    assert country_of(["2016 disestablishments in Russia", "Defunct football clubs in Crimea"], "", 9, c, says(212)) == 212
    assert country_of(["1951 establishments in Cyprus", "Football clubs in North Nicosia"], "", 9, c, says(43)) == 23681
    assert country_of(["Soccer clubs in British Columbia", "USL League Two teams"], "", 9, c, says(30)) == 16
    assert country_of(["Liga Nacional de Fútbol de Puerto Rico teams"], "", 9, c, says(30)) == 1183
    assert country_of(["Military football clubs in India"], "", 9, c, says()) == 668
    assert country_of(["2008 establishments in Nepal", "Nepalese diaspora in Hong Kong"], "", 9, c, says(148)) == 8646
    assert country_of(["Men's football clubs in Spain", "Football clubs in India"], "", 9, c, says()) == 668                            # it plays in Spain, like FC Andorra
    assert country_of(["Soccer clubs in Houston", "Puerto Rico Islanders"], "", 9, c, says(30)) == 30


def test_a_clubs_country_is_todays():
    (c, _), _ = nations()
    for i, n in ((41, "Greece"), (43, "Turkey"), (1246, "Kosovo")):
        c.add(i, n)
    c.alias("Ottoman Empire", 43)
    assert country_from_cats(["1891 establishments in the Ottoman Empire", "Football clubs in Greece"], c) == 41
    assert country_from_cats(["1922 establishments in Yugoslavia", "1922 establishments in Serbia", "Football clubs in Yugoslavia"], c, sure=True) is None
    assert country_of(["1922 establishments in Yugoslavia", "1922 establishments in Serbia", "Football clubs in Yugoslavia"], "", 7, c, NoWikidata(P17={7: [1246]})) == 1246
    assert country_of(["Football clubs in Yugoslavia"], "", 8, c, NoWikidata()) == 36704
    assert country_of(["1955 establishments in Ukraine", "Football clubs in Crimea"], "", 9, c, NoWikidata(P17={9: [159, 212]})) == 212


def test_the_people_of_a_town_tell_its_country():
    """"Doncaster" alone, "Split, Austria-Hungary" or "Anytown, Ontario": the other people born there settle it. A town that two countries share stays open."""
    (c, _), _ = nations()
    for cid, name in ((21, "England"), (16, "Canada"), (40, "Austria"), (29, "Spain"), (414, "Argentina"), (1033, "Nigeria")):
        c.add(cid, name)
    c.alias("Austria-Hungary", 40)
    born = [("Doncaster, England", 21)] * 4 + [("Split, Croatia", 224)] * 5 + [("Toronto, Ontario, Canada", 16)] * 3 + [("London, England", 21)] * 60 + [("London, Ontario, Canada", 16)] * 2 + [("Córdoba, Spain", 29)] * 3 + [("Córdoba, Argentina", 414)] * 3
    asked = [("Doncaster", None), ("Split, Austria-Hungary", 40), ("Anytown, Ontario", None), ("London, Ontario", None), ("London", None), ("Córdoba", None), ("Kano, British Nigeria", None), ("Graz, Austria-Hungary", 40), ("Newport, Wales", 999), ("Newport, England, United Kingdom", 21)]
    c.add(999, "Wales")
    b = Builder.__new__(Builder)
    b.ctx, b.out = type("C", (), {"countries": c}), {"managers": [], "players": [{"player_id": i, "birth_place": p, "birth_country_id": cid} for i, (p, cid) in enumerate(born + asked)]}
    b.settle_births()
    assert [r["birth_country_id"] for r in b.out["players"][len(born):]] == [21, 224, 16, 16, 21, None, 1033, 40, 999, 21]
