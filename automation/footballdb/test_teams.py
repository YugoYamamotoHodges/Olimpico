"""What kind of team a name stands for."""
import pytest

from teams import team_kind


@pytest.mark.parametrize("title, box, cats, classes, about, want", [
    ("S.L. Benfica", "club", ["Association football clubs in Portugal"], ["association football club", "basketball club"], "", "club"),
    ("Arsenal W.F.C.", "club", ["Women's football clubs in England"], ["association football club"], "", None),
    ("Linköpings FC", "club", ["Women's football clubs in Sweden"], ["association football club"], "", None),
    ("ElPozo Murcia FS", "club", ["Futsal clubs in Spain"], ["futsal team"], "", "other"),
    ("Real Madrid Castilla", "club", [], ["association football club"], "", "reserve"),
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
