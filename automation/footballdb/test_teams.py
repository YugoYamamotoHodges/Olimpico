"""What kind of team a name stands for."""
import pytest

from teams import SECOND_TEAM, team_kind, written_ground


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
