"""The everyday name a team gets."""
from collections import Counter

import types

import pytest

from build import Towns, display_name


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
