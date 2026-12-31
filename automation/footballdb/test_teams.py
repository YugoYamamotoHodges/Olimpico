"""What kind of team a name stands for."""
import pytest

from teams import team_kind


@pytest.mark.parametrize("title, box, cats, classes, about, want", [
    ("S.L. Benfica", "club", ["Association football clubs in Portugal"], ["association football club", "basketball club"], "", "club"),
    ("Arsenal W.F.C.", "club", ["Women's football clubs in England"], ["association football club"], "", None),
    ("Linköpings FC", "club", ["Women's football clubs in Sweden"], ["association football club"], "", None),
    ("ElPozo Murcia FS", "club", ["Futsal clubs in Spain"], ["futsal team"], "", "other"),
    ("Real Madrid Castilla", "club", [], ["association football club"], "", "reserve"),
    ("FC Bayern Munich II", "club", [], [], "", "reserve"),
    ("Everton U21s", "club", [], [], "", "reserve"),
    ("Schalke 04", "club", [], [], "", "club"),
    ("Spain national football team", "national", [], [], "", "national"),
    ("Spain national under-21 football team", "national", [], [], "", "national youth"),
    ("Hammarby IF", "wikidata", [], [], "women's association football team in Stockholm, Sweden", None),
    ("The Football League XI", "club", [], [], "", "representative"),
])
def test_team_kind(title, box, cats, classes, about, want):
    assert team_kind(title, title, box, cats, classes, about) == want
