"""The everyday name a team gets."""
import types
from collections import Counter

import pytest

from build import Towns, display_name
from names import spelt_alike


class Shown:
    shown = {}


@pytest.mark.parametrize("team, want", [
    ({"title": "Netherlands national under-17 football team", "kind": "national youth", "page": {"name": "x"}}, "Netherlands U17"),
    ({"title": None, "label": "Netherlands national under-18 association football team", "kind": "national youth", "page": None}, "Netherlands U18"),
    ({"title": None, "label": "Soviet Union Olympic national football team", "kind": "national youth", "page": None}, "Soviet Union Olympic"),
    ({"title": "Soviet Union Olympic football team", "kind": "national youth", "page": {"name": "x"}}, "Soviet Union Olympic"),
    ({"title": "England national football B team", "kind": "national youth", "page": {"name": "x"}}, "England B"),
    ({"title": "Italy national football team", "kind": "national", "page": {"name": "x"}}, "Italy"),
    ({"title": "Selangor F.C. Under-23", "kind": "club", "page": {"name": "x"}}, "PKNS"),
    ({"title": "Brazil national futsal team", "kind": "other", "page": {"name": "x"}}, "Brazil futsal"),
    ({"title": "Arsenal F.C.", "kind": "club", "page": {"name": "x"}}, "Arsenal"),
])
def test_display_name(team, want):
    assert display_name(Shown, {"id": 1, **team}) == want


def test_what_most_pages_call_it():
    class Ctx:
        shown = {1: Counter({"Wolves": 3, "Wolverhampton Wanderers": 40})}
    assert display_name(Ctx, {"id": 1, "title": "Wolverhampton Wanderers F.C.", "kind": "club", "page": {"name": "x"}}) == "Wolverhampton Wanderers"


TOWNS = Towns(["England", "Scotland", "Mali", "Switzerland", "Serbia", "San Marino", "Australia", "Brazil", "Turkey"],
              [(x, "city", 9) for x in ("London", "Glasgow", "Mirassol", "São Paulo", "Santa Fe", "Rosario", "Beijing", "Stockholm", "Rome", "Moscow", "Leeds", "Istanbul", "Manchester", "Alanya", "Antalya", "Liverpool", "Salt Lake City")]
              + [("Solna Municipality", "municipality of Sweden", 3), ("Victoria", "city", 1), ("Victoria", "state of Australia", 9), ("New South Wales", "state of Australia", 9), ("São Paulo", "state of Brazil", 3), ("Queensland", "state of Australia", 9),
                 ("California", "U.S. state", 9), ("Moscow", "federal subject of Russia | federal state", 1), ("East Rutherford", "borough of New Jersey", 1), ("Greater Manchester", "metropolitan county of England", 9), ("Khamovniki District", "district of Moscow", 1),
                 ("Paraná", "city", 2), ("Paraná", "state of Brazil", 3), ("Curitiba", "big city", 5), ("Navarre", "autonomous community of Spain", 5), ("Pamplona", "municipality of Spain", 4), ("Başakşehir", "town | district of Turkey", 1), ("Owlerton", "suburb", 1),
                 ("Sheffield", "city", 5), ("Sectorul Botanica", "sector of Chișinău", 1), ("Chișinău", "city", 5), ("Madrid", "city", 9), ("Getafe", "municipality of Spain", 1), ("Fulham", "town | area of London", 4), ("Kadıköy", "city | town | district of Turkey", 3), ("Anfield", "inner city", 2)],
              [["Sarıyer", "Istanbul"], ["Kadıköy", "Istanbul"], ["Fatih", "Istanbul"], ["Highbury", "London"], ["Fulham", "London"], ["Stratford", "London"], ["Plumstead", "London"], ["Anfield", "Liverpool"], ["Walton", "Liverpool"], ["Everton", "Liverpool"],
               ["Londrina", "Paraná"], ["Maringá", "Paraná"], ["Cascavel", "Paraná"], ["Osasco", "São Paulo (state)"], ["Carabanchel", "Madrid"], ["Chamartín", "Madrid"], ["Arganzuela", "Madrid"]])


@pytest.mark.parametrize("text, links, areas, want", [
    ("", ["Highbury", "London", "England"], ["London Borough of Islington"], "London"),
    ("Hornsey Road, Holloway, London, N7", ["Holloway, London"], ["London Borough of Islington"], "London"),
    ("Fulham Road, Fulham", ["Fulham"], ["Fulham"], "London"),
    ("", ["Parkhead", "Glasgow"], ["Glasgow City"], "Glasgow"),
    ("", ["Parkhead"], ["Glasgow City"], "Glasgow"),
    ("", ["RN6 (Mali)", "Bamako"], [], "Bamako"),
    ("", ["College Park, Maryland"], ["College Park"], "College Park"),
    ("", ["Iffley Road", "Oxford"], ["Oxford"], "Oxford"),
    ("", ["University of Utah"], ["Salt Lake City"], "Salt Lake City"),
    ("Rue X, Thonex, Switzerland", [], [], "Thonex"),
    ("Westring 501, Kiel", [], [], "Kiel"),
    ("47899 Serravalle, San Marino", [], ["Serravalle"], "Serravalle"),
    ("12 Main Street, Fullerton, California", [], [], "Fullerton"),
    ("", ["Kula (Serbia)", "Serbia"], ["Kula"], "Kula"),
    ("", ["7th arrondissement of Lyon"], ["7th arrondissement of Lyon"], "Lyon"),
    ("", ["Mackay", "Queensland", "Australia"], ["Queensland"], "Mackay"),
    ("", ["Mirassol", "São Paulo (state)"], ["São Paulo"], "Mirassol"),
    ("J.M. de Rosas y Virasoro, Rosario, Santa Fe Province", [], [], "Rosario"),
    ("", ["Fengtai District", "Beijing"], ["Fengtai District"], "Beijing"),
    ("Gleadell St & Highett St", [], [], None),
    ("", ["Bendigo", "Victoria"], ["City of Greater Bendigo"], "Bendigo"),
    ("Dane Drive, Gosford, New South Wales", ["New South Wales"], ["New South Wales"], "Gosford"),
    ("Viale dello Stadio Olimpico", ["Viale dello Stadio Olimpico"], ["Rome"], "Rome"),
    ("", ["Old Trafford (area)", "Greater Manchester"], ["England", "Manchester", "Trafford"], "Manchester"),
    ("", ["East Rutherford, New Jersey"], ["East Rutherford"], "East Rutherford"),
    ("", [], ["Khamovniki District"], "Moscow"),
    ("", ["Chaoyang District"], [], "Chaoyang District"),
    ("", ["Kadıköy", "Istanbul", "Turkey"], ["Kadıköy"], "Istanbul"),
    ("", ["Alanya", "Antalya", "Turkey"], ["Alanya"], "Alanya"),
    ("", ["Anfield (suburb)", "Liverpool"], ["Anfield", "Liverpool"], "Liverpool"),
    ("Curitiba, Paraná, Brazil", ["Curitiba, Paraná"], ["Curitiba"], "Curitiba"),
    ("Pamplona, Navarre, Spain", ["Pamplona", "Navarre", "Spain"], ["Pamplona"], "Pamplona"),
    ("Owlerton, Sheffield, South Yorkshire, England", ["Owlerton", "South Yorkshire"], ["Owlerton"], "Sheffield"),
    ("Başakşehir, Istanbul, Turkey", ["Başakşehir"], ["Başakşehir"], "Istanbul"),
    ("Getafe, Madrid, Spain", ["Getafe"], ["Getafe"], "Getafe"),
    ("45 Dacia Boulevard", [], ["Sectorul Botanica"], "Chișinău"),
    ("Praça Roberto Gomes Pedrosa, 1, São Paulo, SP, Brazil", ["São Paulo", "São Paulo (state)"], ["Morumbi", "São Paulo"], "São Paulo"),
])
def test_town(text, links, areas, want):
    assert TOWNS.pick(text, links, areas) == want


@pytest.mark.parametrize("title, kind, want", [
    ("England national football C team", "national youth", "England C"),
    ("Spain national amateur football team", "national youth", "Spain amateur"),
    ("Italy national under-21 football B team", "national youth", "Italy U21 B"),
    ("Scotland national semi-professional football team", "national youth", "Scotland semi-pro"),
    ("Curaçao national football team (1921–1958)", "representative", "Curaçao (1921–1958)"),
    ("Australia men's national soccer team", "national", "Australia"),
    ("Republic of Ireland national under-21 football team", "national youth", "Republic of Ireland U21"),
    ("S.L. Benfica (futsal)", "other", "S.L. Benfica (futsal)"),
    ("Brazil national futsal team", "other", "Brazil futsal"),
])
def test_sides_never_look_like_the_senior_team(title, kind, want):
    ctx = types.SimpleNamespace(shown={})
    assert display_name(ctx, {"id": 1, "title": title, "kind": kind, "page": {"name": "x"}}) == want


@pytest.mark.parametrize("title, label, kind, shown, want", [
    ("Real Madrid CF (youth)", None, "youth", {"Real Madrid": 300}, "Real Madrid youth"),
    ("Real Madrid Castilla", None, "reserve", {"Real Madrid B": 900, "Real Madrid Castilla": 60}, "Real Madrid B"),
    ("Real Madrid CF Under-21s and Academy", None, "reserve", {"Real Madrid": 120}, "Real Madrid CF Under-21s and Academy"),
    (None, "Real Madrid", "reserve", {"Real Madrid": 4}, "Real Madrid B"),
])
def test_second_teams_never_bear_the_name_of_the_club(title, label, kind, shown, want):
    club = {"id": 7, "title": "Real Madrid CF", "kind": "club", "page": {"name": "Real Madrid"}}
    ctx = types.SimpleNamespace(shown={7: Counter({"Real Madrid": 900}), 1: Counter(shown)}, teams={7: club})
    assert display_name(ctx, {"id": 1, "title": title, "label": label, "kind": kind, "page": {"name": "x"} if title else None, "parent": 7}) == want


_PLACES = [(x, "city", n) for x, n in {"London": 90, "Birmingham": 20, "Coventry": 4, "Rome": 30, "Istanbul": 60, "Bilbao": 9, "Lyon": 9, "Paris": 40, "Oslo": 40, "Manchester": 20, "Salford": 4, "Nottingham": 9, "Bolton": 5, "Brussels": 15, "Athens": 40, "Dallas": 9, "Frisco": 3, "Denver": 9,
           "Grimsby": 4, "Cleethorpes": 2, "León": 6, "Linz": 9, "Hamburg": 30, "Zagreb": 30, "Lviv": 9, "Donetsk": 9, "Philadelphia": 9, "Chester": 6, "Rio de Janeiro": 40, "Barcelona": 30, "Orlando": 18, "Soweto": 2, "Johannesburg": 20, "Baku": 30, "Bragança": 3, "Gold Coast": 3, "Stoke-on-Trent": 4,
           "Armenia": 2, "Monaco": 3, "Falkirk": 1, "La Plata": 4, "St. Gallen": 5, "Santiago": 40, "Porto": 20, "Laval": 5}.items()] + [("Getafe", "municipality of Spain", 4), ("Anderlecht", "municipality of Belgium | big city", 2), ("Velika Gorica", "town in Croatia", 4), ("Burslem", "town", 1),
           ("Horwich", "town", 2), ("West Bridgford", "town", 3), ("Formello", "comune of Italy", 2), ("Cornellà de Llobregat", "municipality of Catalonia", 3), ("Créteil", "commune of France", 2), ("Lincoln", "city", 5), ("Commerce City", "city in the United States", 2), ("Tottenham", "area of London", 2),
           ("St. Pauli", "quarter of Hamburg", 2), ("Falkirk", "council area", 11), ("Mayenne", "commune of France", 1), ("Parque", "district of Costa Rica", 1), ("London Borough of Harrow", "London borough", 3), ("Kadıköy", "city | town | district of Turkey", 5), ("Saint-Gilles", "municipality of Belgium", 2)]
CLUBS = Towns(["England", "Scotland", "Wales", "Italy", "Spain", "France", "Belgium", "Greece", "Croatia", "Colombia", "Armenia", "Costa Rica", "Monaco", "South Africa", "Cape Verde", "Chile", "Brazil", "Portugal", "Azerbaijan", "Australia"], _PLACES, [])


@pytest.mark.parametrize("name, cats, lead, areas, ground, want", [
    ("Aston Villa F.C.", ["Football clubs in Birmingham, West Midlands", "Football clubs in the West Midlands (county)"], "is a professional football club based in Aston, Birmingham, England. Founded in 1874", ["Aston"], "Birmingham", ("Birmingham", None)),
    ("Tottenham Hotspur F.C.", ["Football clubs in London"], "is a professional football club based in Tottenham, North London, England. They compete", ["London Borough of Haringey"], "London", ("London", None)),
    ("Barnet F.C.", ["Football clubs in London", "Sport in the London Borough of Barnet"], "is a football club based in the London Borough of Harrow, North West London. The team", ["London"], "London", ("London", None)),
    ("SS Lazio", ["Football clubs in Rome", "Football clubs in Italy"], "is an Italian professional sports club based in Rome, most known for its football activity.", ["Formello"], "Rome", ("Rome", None)),
    ("Fenerbahçe S.K. (football)", ["Football clubs in Istanbul", "Sport in Kadıköy"], "simply known as Fenerbahçe", ["Kadıköy", "Kadıköy"], "Istanbul", ("Istanbul", None)),
    ("Athletic Bilbao", ["Football clubs in the Basque Country (autonomous community)", "Sports clubs and teams in Bilbao"], "is a football club based in the city of Bilbao, Spain. They", ["Ibaigane Palace", "Bilbao"], "Bilbao", ("Bilbao", None)),
    ("Olympique Lyonnais", ["Football clubs in Lyon"], "is a football club based in Lyon, Auvergne-Rhône-Alpes, France. With", [], "Décines-Charpieu", ("Lyon", None)),
    ("Red Star FC", ["Football clubs in Paris", "Sport in Seine-Saint-Denis"], "commonly referred to as Red Star FC, is a French football club founded in Paris in 1897", ["Stade de Paris"], "Saint-Ouen-sur-Seine", ("Paris", None)),
    ("Getafe CF", ["Football clubs in the Community of Madrid", "Sport in Getafe"], "is a football club based in Getafe, a city in the Community of Madrid. They", ["Getafe"], "Getafe", ("Getafe", None)),
    ("RCD Espanyol", ["Football clubs in Barcelona"], "is a sports club based in the province of Barcelona, Catalonia. The club", ["Cornellà de Llobregat"], "Cornellà de Llobregat", ("Barcelona", None)),
    ("Nottingham Forest F.C.", ["Football clubs in Nottingham", "Football clubs in Nottinghamshire"], "is a football club based in West Bridgford, Nottinghamshire, England. The club", ["West Bridgford"], "West Bridgford", ("Nottingham", None)),
    ("Bolton Wanderers F.C.", ["Football clubs in Bolton"], "is a football club based in the Horwich area of Bolton, Greater Manchester, England. The club", ["Horwich"], "Horwich", ("Bolton", None)),
    ("Coventry City F.C.", ["Football clubs in Birmingham, West Midlands", "Sport in Coventry"], "is a football club based in Coventry, West Midlands, England. The club", ["Coventry"], "Coventry", ("Coventry", None)),          # one of its categories is wrong
    ("R.S.C. Anderlecht", ["Football clubs in Belgium", "Football clubs in Brussels"], "is a football club based in Anderlecht, Brussels. Anderlecht plays", ["Anderlecht"], "Anderlecht", ("Anderlecht", "Brussels")),
    ("Royale Union Saint-Gilloise", ["Football clubs in Brussels"], "is a football club from Brussels based in Forest. Founded", ["Saint-Gilles"], "Forest", ("Brussels", None)),
    ("AEK Athens F.C.", ["Football clubs in Athens"], "is a football club based in Nea Filadelfeia, Attica, Greece. Part", ["Nea Filadelfeia"], "Athens", ("Athens", None)),
    ("Union Sportive Créteil Football", ["Football clubs in Paris", "Sport in Val-de-Marne"], "is a French football club based in Créteil, a southeastern suburb of Paris. The club", ["Valenton"], "Créteil", ("Créteil", "Paris")),
    ("Salford City F.C.", ["Football clubs in Manchester"], "is a football club based in Salford, Greater Manchester, England. The club", ["Salford"], "Salford", ("Salford", "Manchester")),
    ("Grimsby Town F.C.", ["Sport in Grimsby", "Football clubs in Lincolnshire"], "is a football club based in Cleethorpes, North East Lincolnshire, England, that", ["Cleethorpes"], "Cleethorpes", ("Grimsby", None)),
    ("Port Vale F.C.", ["Football clubs in Staffordshire", "Sport in Stoke-on-Trent"], "is a football club based in Burslem, Stoke-on-Trent, England, who compete", ["Stoke-on-Trent"], "Burslem", ("Burslem", "Stoke-on-Trent")),
    ("Club León", ["Football clubs in Guanajuato", "Sport in León, Guanajuato"], "is a football club based in León, Guanajuato. The club", ["León"], "León", ("León", None)),
    ("FC Dallas", ["Soccer clubs in Dallas", "Sports in Frisco, Texas", "Soccer clubs in Texas"], "is a soccer club based in the Dallas–Fort Worth metroplex. The club", ["Frisco"], "Frisco", ("Dallas", None)),
    ("Colorado Rapids", ["Soccer clubs in Denver"], "is a soccer club based in the Denver metropolitan area. The Rapids", ["Commerce City"], "Commerce City", ("Denver", None)),
    ("Philadelphia Union", ["Soccer clubs in Philadelphia", "Soccer clubs in Pennsylvania"], "is a soccer club based in the Philadelphia metropolitan area. The club", ["Chester"], "Chester", ("Philadelphia", None)),
    ("FC St. Pauli", ["Football clubs in Germany", "Football clubs in Hamburg"], "is a football club based in the St. Pauli district of Hamburg. The team", ["Hamburg"], "Hamburg", ("Hamburg", None)),
    ("LASK", ["Football clubs in Austria"], "is a football club based in Upper-Austrian state capital Linz. It is", ["Linz"], "Linz", ("Linz", None)),
    ("HNK Gorica", ["Football clubs in Zagreb County"], "is a football club based in the town of Velika Gorica, located just south of the Croatian capital Zagreb. They", ["Velika Gorica"], "Velika Gorica", ("Velika Gorica", None)),
    ("FC Shakhtar Donetsk", ["Football clubs in Donetsk"], "is a football club, currently playing out of Lviv. It was based in the city of Donetsk until 2014, when", ["Donetsk"], "Lviv", ("Donetsk", None)),
    ("Stade Lavallois", ["Sport in Mayenne"], "is a football club based in Laval in western France. The club", ["Laval"], "Laval", ("Laval", None)),
    ("AS Monaco FC", ["Football clubs in Monaco"], "is a football club based in Fontvieille, Monaco. Although", ["Commune of Monaco"], "Fontvieille", ("Monaco", None)),
    ("Orlando Pirates F.C.", ["Soccer clubs in Johannesburg"], "is a club based in Orlando, Soweto that plays", ["Soweto"], "Orlando", ("Johannesburg", None)),              # not the city in Florida
    ("Deportes Quindío", ["Football clubs in Colombia"], "is a football club based in Armenia that currently plays", ["Armenia"], None, ("Armenia", None)),                              # a city in Colombia
    ("Falkirk F.C.", [], "is a football club based in the town of Falkirk. The club", ["Falkirk", "Falkirk"], None, ("Falkirk", None)),                                                        # also a council area
    ("Gold Coast United FC", ["Men's soccer clubs in Queensland"], "is an Australian soccer club. The", [], None, ("Gold Coast", None)),
    ("C.A. Macedo de Cavaleiros", ["Football clubs in Portugal"], "Portuguese football club based in Macedo de Cavaleiros in the district of Bragança. ==", [], "Macedo de Cavaleiros", ("Macedo de Cavaleiros", "Bragança")),
    ("Sabail FK", [], "is a football club based in Sabail, Baku. The club participates in the First Division", ["Baku"], "Baku", ("Baku", None)),
    ("Besta FC", [], "is a football club playing in Besta deild karla", [], None, (None, None)),
])
def test_the_town_of_a_club(name, cats, lead, areas, ground, want):
    own = {"colombia"} if "Quindío" in name else {"monaco"} if "Monaco" in name else ()
    assert CLUBS.of_club([name], cats, name + " " + lead, areas, ground, own) == want


@pytest.mark.parametrize("written, want", [
    ("La Plata Partido", "La Plata"), ("Canton of St. Gallen", "St. Gallen"), ("Canton of Vaud", None), ("Westfield Falkirk Scotland", "Falkirk"), ("Arthur & Mary Sts", None),
    ("London Borough of Harrow", "London"), ("Kingston upon Hull", "Kingston upon Hull"), ("Villa Maipú", "Villa Maipú"), (None, None)])
def test_a_written_town_is_tidied(written, want):
    assert CLUBS.tidy(written) == want


def test_the_island_of_santiago_is_not_the_capital_of_chile():
    assert CLUBS.pick("Avenida Cidade de Lisboa\nPraia, Santiago, Cape Verde", ["Praia", "Santiago, Cape Verde", "Cape Verde"], []) == "Praia"


def test_the_big_city_around_a_ground():
    assert CLUBS.around(["Defunct football venues in England", "Sports venues in the London Borough of Bexley"], "Welling") == "London"
    assert CLUBS.around(["Football venues in Brussels", "Sports venues completed in 1917"], "Anderlecht") == "Brussels"
    assert CLUBS.around(["Football venues in Bolton", "Sports venues in Greater Manchester"], "Bolton") is None
    assert CLUBS.around(["Rugby union stadiums in London", "Football venues in England"], "Watford") is None
    assert CLUBS.whole("Victoria", "Melbourne", {"australia"}) == ("Melbourne", None) and CLUBS.whole("Victoria", None, {"canada"}) == ("Victoria", None)


def test_one_name_in_two_spellings():
    for a, b in ("yuriy krasnozhan", "yuri krasnozhan"), ("sergiy rebrov", "serhiy rebrov"), ("pepe bordalas", "jose bordalas"), ("cuco ziganda", "jose angel ziganda"), ("yuriy semin", "yury syomin"), ("johnny heitinga", "john heitinga"):
        assert spelt_alike(a, b), (a, b)
    for a, b in ("sergio rodriguez", "sergio fernandez"), ("eric bedouet", "paulo sousa"), ("marco silva", "marco rose"), ("", "x y"):
        assert not spelt_alike(a, b), (a, b)


def test_korean_names_begin_with_the_surname():
    from names import korean_name
    assert korean_name("Lee Ki-hyung") == ("Ki-hyung", "Lee")
    assert korean_name("Kim Do Hoon") == ("Do Hoon", "Kim")
    assert korean_name("Ki-hyung Lee") is None and korean_name("Denis Laktionov") is None


def test_a_name_in_a_list():
    from names import person_name
    assert [person_name(x) for x in ("Alexander Nisbet•", 'Marvin Benítez "La Perica"', "Domingo Ramos Moncada +", "Tony Brown (caretaker)", "Brian O'Neill", "N'Golo Kanté", "Cerezo")] \
        == ["Alexander Nisbet", "Marvin Benítez", "Domingo Ramos Moncada", "Tony Brown", "Brian O'Neill", "N'Golo Kanté", "Cerezo"]
    assert [person_name(x) for x in ("Graeme Elder ♦", "fr:Mohamed Bernou", "Aashir Vazhappill\u2063\u2063", "Bartels, Rainer", "Cardoso, Rodolfo Esteban", "Alex Williams, MBE", "Smith, Abe", "Dodgin, Snr")] \
        == ["Graeme Elder", "Mohamed Bernou", "Aashir Vazhappill", "Rainer Bartels", "Rodolfo Esteban Cardoso", "Alex Williams", "Abe Smith", "Dodgin"]
    assert not any(person_name(x) for x in ("}} }", "♦"))
    assert not any(person_name(x) for x in ("Vacant", "Club committee", "Smith & Jones", "Ian Hall and Jim Poole", "Own goals", "1998", "–", None, "Board of directors", "A. N. Other", "To be determined"))


def test_one_man_or_twins():
    from names import fold, same_man
    one = [("Nikos Peios", "Nikolaos Peios"), ("Kostas Kapetanos", "Konstantinos Kapetanos"), ("Hamza Masoudi", "Hamza Massoudi"), ("Tareq Abdullah", "Tariq Abdullah"), ("Shin Kwang-hoon", "Kwang-hoon Shin"), ("Sareth Krya", "Krya Saret"),
           ("Zeyn Al-Abidyn S-Latef", "Zeyn S-Latef"), ("Pablo Baianinho", "Pablo"), ("Abubakar Adamu Mohamed", "Adamu Mohammed Abubakar"), ("Lim Kwan-sik", "Lim Kwan-Shik"), ("Mohamed Sohel Rana", "Md Sohel Rana"), ("Guilherme Ramos", "Gui Ramos"),
           ("Ibrahim Al-Shoeil", "Ibrahim Al-Shuail"), ("Jilke Deconinck", "Jilke De Coninck"), ("Jon Zeberio", "Jon Ceberio"), ("Yoon Pyeong-gook", "Pyeong-guk Yun"), ("Andrew Bevin", "Andy Bevin"), ("Mohd Faizal Muhammad", "Faizal Muhamad"), ("Paul Roberts", "P. J. Roberts"), ("Imanuel Schwartz", "Manny Schwartz"), ("Gentian Gjondeda", "Genti Gjondedaj")]
    two = [("Aleksandr Abdulkhalikov", "Aleksei Abdulkhalikov"), ("Marco Piga", "Mario Piga"), ("Kristian Zedi", "Rudolf Zedi"), ("Denis Rakhmanov", "Dmitri Rakhmanov"), ("Pak In-Chol", "Pak Yong-Chol"), ("Nam Ki-Hyung", "Nam Ki-young"), ("Park Ji-sung", "Park Jae-sung"),
           ("Aslan Kalmanov", "Soslan Kalmanov"), ("Kacper Surowiec", "Paweł Surowiec"), ("Mehmet Oğuz", "Mehmet Özgül"), ("Federico Pistone", "Federico Gallego"), ("Ivan Lepinjica", "Igor Lepinjica"), ("Roland Wohlfarth", "Roland Grüner"), ("Marco Zampano", "Mirco Zampano"), ("Hassan Saleh", "Hussein Saleh"), ("Mohammed Ali", "Ahmed Ali"), ("Mohammed Soulah", "Mohammed Al-Shiteewi")]
    assert [p for p in one if not same_man(fold(p[0]), fold(p[1]))] == []
    assert [p for p in two if same_man(fold(p[0]), fold(p[1]))] == []


def test_a_slip_in_a_birth_day():
    from names import near_dates
    assert near_dates("1986-05-21", "1986-05-20", 1) and near_dates("1952-05-03", "1952-03-05", 1) and near_dates("1994-07-17", "1995-07-17", 1) and near_dates("2003-07-14", "2004-01-03", 2)
    assert near_dates("2007", "2007-03-08", 1) and near_dates("1993", "1994-01-20", 2) and not near_dates("1993", "1994-01-20", 1) and near_dates("", "1994-01-20", 2) and not near_dates("", "1994-01-20", 1)
    assert not near_dates("1965-04-07", "1975-07-11", 5) and not near_dates("1970-12-06", "1969-11-14", 1)
