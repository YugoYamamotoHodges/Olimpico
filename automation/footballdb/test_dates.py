"""Which birth date is used when the sources disagree."""
import pytest

from build import births_in, pick_dob
from wikitext import date


class Issues:
    def __init__(self):
        self.rows = []

    def add(self, *row):
        self.rows.append(row)


@pytest.mark.parametrize("cands, busy, began, births, want", [
    ({"W": ("1966-09-24", "day"), "D": ("1971-09-24", "day")}, 1996, 1989, 1971, ("1971-09-24", "day")),            # somebody changed the box; the page's own category agrees with Wikidata
    ({"W": ("1990-09-01", "day"), "D": ("1985-10-08", "day"), "T": ("1990-09-01", "day")}, 2015, 2007, 1990, ("1990-09-01", "day")),
    ({"W": ("1999-01-01", "day"), "D": ("1986-08-03", "day")}, 2015, 2009, 1999, ("1986-08-03", "day")),            # a senior spell at ten
    ({"W": ("2005-08-20", "day"), "D": ("1947-08-20", "day")}, 1970, 1966, 1947, ("1947-08-20", "day")),
    ({"W": ("1970-01-01", "year"), "D": ("1971-03-02", "day")}, None, None, 1970, ("1971-03-02", "day")),           # a full date comes from somebody who looked it up
    ({"W": ("1970-01-01", "year"), "D": (None, None)}, None, None, None, ("1970-01-01", "year")),
    ({"W": ("1980-05-01", "month"), "D": ("1980-01-01", "year")}, None, None, None, ("1980-05-01", "month")),
    ({"W": ("1990-01-01", "day")}, 1960, None, None, (None, None)),
    ({"W": ("1981-02-03", "day"), "D": ("1981-02-05", "day")}, None, None, 1981, ("1981-02-03", "day")),
    ({"W": (None, None), "D": (None, None)}, 1990, None, 1970, (None, None)),
])
def test_pick_dob(cands, busy, began, births, want):
    assert pick_dob(1, cands, Issues(), "players", busy, began, births) == want


def test_births_category():
    assert births_in(["Living people", "1971 births", "Chelsea F.C. players"]) == 1971
    assert births_in(["Living people"]) is None


@pytest.mark.parametrize("text, want", [
    ("01.07.1994", ("1994-07-01", "day")), ("07.1994", ("1994-07-01", "month")), ("31.12.2005", ("2005-12-31", "day")), ("1. 7. 1994", ("1994-07-01", "day")),
    ("13.1994", ("1994-01-01", "year")), ("1994", ("1994-01-01", "year")), ("Est. 3.5.1908 in Prague", ("1908-05-03", "day")),
])
def test_dates_with_dots(text, want):
    assert date(text) == want
