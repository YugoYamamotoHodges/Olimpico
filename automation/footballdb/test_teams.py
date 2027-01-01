"""What kind of team a name stands for."""
import pytest

from teams import SECOND_TEAM, one_market, team_kind, written_ground


@pytest.mark.parametrize("title, box, cats, classes, about, want", [
    ("S.L. Benfica", "club", ["Association football clubs in Portugal"], ["association football club", "basketball club"], "", "club"),
    ("Arsenal W.F.C.", "club", ["Women's football clubs in England"], ["association football club"], "", None),
    ("Linköpings FC", "club", ["Women's football clubs in Sweden"], ["association football club"], "", None),
    ("ElPozo Murcia FS", "club", ["Futsal clubs in Spain"], ["futsal team"], "", "other"),
    ("Real Madrid Castilla", "club", [], ["association football club"], "", "reserve"),
    ("FC Khimki-M", "club", [], ["association football club"], "", "reserve"),
    ("SJK Akatemia", "club", ["Football clubs in Finland"], ["association football club"], "", "reserve"),
    ("Rugby Town F.C.", "club", ["Football clubs in Warwickshire"], ["association football club"], "", "club"),
    ("San Martín de Tucumán", "club", ["Association football clubs established in 1909"], ["sports club", "rugby union club"], "", "club"),
    ("Lima Cricket and Football Club", "club", ["Football clubs in Lima"], [], "", "club"),
    ("Stahl Hennigsdorf Rugby", "club", ["German rugby union clubs"], ["rugby union club"], "", "other"),
    ("Action 21 Charleroi", "club", ["Defunct football clubs in Belgium"], ["futsal team"], "", "other"),
    ("Johor Darul Ta'zim F.C. Futsal", "club", ["Association football clubs established in 2023"], [], "", "other"),
    ("Manchester United F.C. Under-21s and Academy", "club", [], ["association football club"], "", "reserve"),
    ("Newcastle United F.C. Under-21s and Academy", "club", ["Football clubs in Tyne and Wear"], [], "", "reserve"),
    ("Aspire Academy", "club", [], ["association football academy"], "", "youth"),
    ("FC Bayern Munich II", "club", [], [], "", "reserve"),
    ("Everton U21s", "club", [], [], "", "reserve"),
    ("FC Zenit-2 Saint Petersburg", "club", ["Association football clubs established in 2001"], ["association football club"], "", "reserve"),
    ("FC SKA-Khabarovsk-2", "club", [], [], "", "reserve"),
    ("PK-35 Vantaa (men)", "club", [], [], "", "club"),
    ("FC Bataysk-2007", "club", [], [], "", "club"),
    ("OSK AS-23", "club", [], [], "", "club"),
    ("Schalke 04", "club", [], [], "", "club"),
    ("Spain national football team", "national", [], [], "", "national"),
    ("Spain national under-21 football team", "national", [], [], "", "national youth"),
    ("Hammarby IF", "wikidata", [], [], "women's association football team in Stockholm, Sweden", None),
    ("The Football League XI", "club", [], [], "", "representative"),
    ("Irvine Meadow XI F.C.", "club", ["Football clubs in Scotland"], ["association football club"], "", "club"),
    ("London XI", "club", ["Football clubs in London"], [], "", "representative"),
    ("Beijing Chengfeng F.C.", "club", ["Football clubs in Xi'an", "Football clubs in China"], ["association football club"], "", "club"),
    ("National Sports Training Center football team", "club", ["Football in Taiwan"], ["association football club"], "", "club"),
    ("Taichung Futuro F.C.", "club", ["Football clubs in Taiwan"], ["association football club"], "", "club"),
    ("Milan Futuro", "club", ["Football clubs in Milan"], [], "", "reserve"),
    ("SS Lazio Youth Sector", "club", ["Football clubs in Rome"], ["association football club"], "", "youth"),
    ("Persib Bandung U-19", "club", ["Football clubs in West Java"], ["association football club"], "", "youth"),
    ("HK U23 Football Team", "club", ["Football clubs in Hong Kong"], ["association football club"], "", "club"),
    ("2025 AFC U-20 Asian Cup squads", "wikidata", [], ["association football team"], "", "other"),
    ("C.D. Clan Juvenil", "club", ["Football clubs in Honduras"], [], "", "club"),
    ("Barcelona Juvenil A", "wikidata", [], [], "", "youth"),
    ("Loudoun United FC", "club", ["Reserve team soccer in the United States"], [], "", "club"),
    ("Real Monarchs", "club", ["Reserve team soccer in the United States"], [], "", "reserve"),
    ("Puskás Akadémia FC II", "club", ["Football academies in Europe"], [], "", "reserve"),
])
def test_team_kind(title, box, cats, classes, about, want):
    assert team_kind(title, title, box, cats, classes, about) == want


@pytest.mark.parametrize("text, links, want", [
    ("Stadio Aldo Olivieri, Verona", [["Verona", "Verona"]], ("Stadio Aldo Olivieri", "Verona")),
    ("Max Aicher Stadion", [], ("Max Aicher Stadion", None)),
    ("Ashton Brosnaham Stadium Pensacola, FL", [["Pensacola, FL", "Pensacola, FL"]], ("Ashton Brosnaham Stadium", "Pensacola")),
    ("Campo de Fútbol A Xunqueira Pontevedra, Galicia, Spain", [["Pontevedra", "Pontevedra"], ["Galicia (Spain)", "Galicia"]], ("Campo de Fútbol A Xunqueira", "Pontevedra")),
    ("Temistão, Boquim, Sergipe state, Brazil", [["Estádio Temístocles Carvalho", "Temistão"], ["Boquim", "Boquim"]], ("Estádio Temístocles Carvalho", "Boquim")),
    ("Municipal Stadium of Kranidi", [["Kranidi", "Kranidi"]], ("Municipal Stadium of Kranidi", "Kranidi")),
    ("Peter Paul Camilleri Pitch (Artificial Turf)", [["Artificial Turf", "Artificial Turf"]], ("Peter Paul Camilleri Pitch", None)),
    ("Equatorial Guinea", [["Equatorial Guinea", "Equatorial Guinea"]], None),
    ("Various", [], None),
    ("London, England", [["London", "London"], ["England", "England"]], None),
    ("Nasinu Park Nasinu, Fiji", [["Nasinu", "Nasinu"], ["Fiji", "Fiji"]], ("Nasinu Park", "Nasinu")),
    ("Andorra Football Federation stadiums", [], None),
])
def test_written_ground(text, links, want):
    assert written_ground(text, links, {"equatorial guinea", "england", "fiji"}) == want


@pytest.mark.parametrize("text, links, sure, want", [
    ("Futbola centrs Rūpnīca, Sarkandaugava, Riga", [["Futbola centrs Rūpnīca", "Futbola centrs Rūpnīca"], ["Sarkandaugava", "Sarkandaugava"], ["Riga", "Riga"]], False, ("Futbola centrs Rūpnīca", "Sarkandaugava")),
    ("Järbo IP\nJärbo\nSweden", [["Järbo", "Järbo"], ["Sweden", "Sweden"]], False, ("Järbo IP", "Järbo")),
    ("Ala-Buka, Kyrgyzstan", [["Ala-Buka", "Ala-Buka"], ["Kyrgyzstan", "Kyrgyzstan"]], True, None),
    ("Hochdorf, Lucerne, Switzerland", [["Hochdorf, Lucerne", "Hochdorf, Lucerne"], ["Switzerland", "Switzerland"]], True, None),
    ("Dunav, Belene", [["Dunav", "Dunav"], ["Belene", "Belene"]], False, ("Dunav", "Belene")),
    ("Ross-on-Wye", [["Ross-on-Wye", "Ross-on-Wye"]], False, None),
    ("á Dungasandi", [["Á Dungasandi", "á Dungasandi"]], True, ("Á Dungasandi", None)),
    ("Andorra Football Federation stadiums", [["Primera Divisió", "Andorra Football Federation stadiums"]], True, None),
    ("Motovelodromo Appio,\nRome, Italy", [["Motovelodromo Appio", "Motovelodromo Appio"], ["Italy", "Italy"]], False, ("Motovelodromo Appio", "Rome")),
])
def test_ground_that_is_a_link_without_a_page(text, links, sure, want):
    assert written_ground(text, links, {"kyrgyzstan", "switzerland", "sweden", "italy"}, {"riga", "jarbo", "belene", "sarkandaugava", "lucerne", "kyrgyzstan", "sweden", "italy"}, sure) == want


def test_first_lines_of_a_second_team():
    assert SECOND_TEAM.search("They are the reserve side of Persian Gulf Pro League club Foolad")
    assert SECOND_TEAM.search("Estudiantes de Murcia ... Founded in 2016, it was the reserve team of FC Jumilla")
    assert not SECOND_TEAM.search("The club was a reserve team of SD Huesca from 2011 to 2019")
    assert not SECOND_TEAM.search("founded on 14 October 1925 by what was the reserve side of VfL 05 Heide")


@pytest.mark.parametrize("title, cats, league, lead, want", [
    ("Puskás Akadémia FC", ["Football academies in Europe"], "Nemzeti Bajnokság I", "Puskás Akadémia Football Club is a professional football club based in Felcsút, Hungary.", "club"),
    ("Muhoroni Youth F.C.", ["Kenyan Premier League clubs"], "Kenyan Premier League", "Muhoroni Youth Football Club is a football club from Muhoroni, Kenya", "club"),
    ("Chelsea F.C. Academy", [], "Professional Development League", "The Chelsea F.C. Academy is the academy of Chelsea Football Club", "youth"),
    ("Ottawa Fury FC Academy", [], "Première Ligue de soccer du Québec", "Ottawa Fury FC Academy was the youth academy and development system of Canadian soccer club Ottawa Fury FC.", "youth"),
    ("Real Madrid CF (youth)", [], "División de Honor Juvenil de Fútbol", "", "youth"),
    ("FC Flora U19", [], "II Liiga", "FC Flora U19 Tallinn is a football club, based in Tallinn, Estonia.", "youth"),
])
def test_academies_that_are_clubs(title, cats, league, lead, want):
    assert team_kind(title, title, "club", cats, [], league=league, lead=lead) == want


def test_leagues_from_the_updater_templates():
    from build import updater_of, updater_tables
    facts = [{"title": "Template:BRALs", "text": "{{#switch: {{{1}}}\n| SA = {{nowrap|[[Campeonato Brasileiro Série A]]}} | SAr = [[Campeonato Brasileiro Série A|Série A]]\n| PA1 = [[Campeonato Paulista]]\n}}"},
             {"title": "Template:Brazilian football updater", "text": "{{#switch: {{{1}}}\n<!--Série A-->\n| Santos = {{BRALs|SA}}<br/>{{BRALs|PA1}} | Santos2 = [[2025 Campeonato Brasileiro Série A|2025]]\n| Guarani | GuaraniSP = {{BRALs|PA1}}\n}}"}]
    table = updater_tables(facts)["brazilian football updater"]
    assert table == {"santos": "Campeonato Brasileiro Série A", "santos2": "2025 Campeonato Brasileiro Série A", "guarani": "Campeonato Paulista", "guaranisp": "Campeonato Paulista"}
    assert updater_of({"league_raw": "{{Brazilian football_updater|Santos}}"}) == ("Brazilian football updater", "Santos")
    # Thailand has one list for each league, one after the other
    thai = {"title": "Template:Thailand football updater", "text": "{{#switch: {{{1}}}\n| Port = [[Thai League 1|Thai League]]\n| Port2 = [[2025–26 Thai League 1|2025–26]]\n}}\n\n{{#switch: {{{1}}}\n<!--Thai League 2-->\n| Muangthong = [[Thai League 2]]\n}}<noinclude>{{documentation}}</noinclude>"}
    assert updater_tables([thai])["thailand football updater"] == {"port": "Thai League 1", "port2": "2025–26 Thai League 1", "muangthong": "Thai League 2"}
    assert updater_of({"league_raw": "[[La Liga]]"}) == (None, None)


def test_womens_teams_by_their_league():
    from teams import team_kind
    pride = ["Women's Professional Soccer teams", "Defunct soccer clubs in California", "Professional soccer clubs in the United States"]
    assert team_kind("FC Gold Pride", "FC Gold Pride", "club", pride, [], league="2010 Women's Professional Soccer season") is None
    assert team_kind("VV Pernis", "VV Pernis", "club", ["Women's futsal clubs", "Football clubs in Rotterdam"], [], league="Futsal Eredivisie (women)") == "club"


def test_countries_that_share_a_league():
    """Brunei's DPMM played in Malaysia and in Singapore, Wellington Phoenix play in Australia, Cardiff City in England."""
    assert 833 in one_market(921) and 334 in one_market(921) and one_market(664) == {408, 664} and len(one_market(21)) > 1
    assert one_market(29) == {29} and one_market(None) == {None}
