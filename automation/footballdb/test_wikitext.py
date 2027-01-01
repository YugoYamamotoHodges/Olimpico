"""Rules for reading Wikipedia text. Run: python -m pytest -q"""
import pytest

import lists
import pages
import tables
import squads
import templates
from wikitext import (categories, date, dates, find_templates, height_cm, integer, key, links, neat, plain, read_template, spans, strip_noise, title_of, years)


def test_template_with_nested_templates_and_links():
    t = "{{Infobox football biography\n| name = A [[B|C]]\n| height = {{height|m=1.70}}\n| years1 = 2001–2003\n| clubs1 = [[Foo F.C.|Foo]] {{small|(loan)}}\n}} tail"
    name, params, end = read_template(t, 0)
    assert name == "Infobox football biography"
    assert dict(params)["clubs1"] == "[[Foo F.C.|Foo]] {{small|(loan)}}"
    assert t[end:] == " tail"


def test_unclosed_template_is_ended_at_a_closing_line():
    t = "{{Infobox football biography\n| name = X\n| height = {{height|m=1.70}\n| years1 = 2001\n}}\n'''X''' is a {{foo}} player"
    found = find_templates(t, "infobox football biography")
    assert found == [] or found[0][1].get("name") == "X"


def test_parameter_names_are_unified():
    assert key("national_caps1") == key("nationalcaps1") == key("National caps1") == "nationalcaps1"


def test_empty_repeat_does_not_erase_value():
    _, d, _, _ = find_templates("{{Infobox football biography|caps1=5|caps1=}}", "infobox")[0]
    assert d["caps1"] == "5"


def test_comments_and_refs():
    assert strip_noise("a<!-- {{ -->b<ref name=\"x\" />c<ref>{{cite|x}}</ref>d") == "abcd"


@pytest.mark.parametrize("text,want", [
    ("2003–2004", (2003, 2004, False)), ("2004–2021", (2004, 2021, False)), ("2021–", (2021, None, True)),
    ("2021–present", (2021, None, True)), ("1976", (1976, 1976, False)), ("1998–99", (1998, 1999, False)),
    ("1999–00", (1999, 2000, False)), ("2001–2003, 2005", (2001, 2005, False)), ("–1998", (None, 1998, False)),
    ("????–1998", (None, 1998, False)), ("1998–????", (1998, None, False)), ("c. 1920–1925", (1920, 1925, False)),
    ("{{circa|1920}}–1925", (1920, 1925, False)), ("July 2010 – January 2011", (2010, 2011, False)),
    ("2010{{ndash}}2012", (2010, 2012, False)), ("2010&ndash;2012", (2010, 2012, False)), ("2010 – 2012", (2010, 2012, False)),
    ("2010-2012", (2010, 2012, False)), ("", (None, None, False)), ("?", (None, None, False)),
    ("2010→2011", (2010, 2011, False)), ("1956–1973<ref>x</ref>", (1956, 1973, False)), ("1990s", (1990, 1990, False)),
    ("{{nowrap|2010–2012}}", (2010, 2012, False)), ("2019–2020, 2022–", (2019, None, True)), ("2015 – ", (2015, None, True)),
])
def test_years(text, want):
    assert years(text) == want


@pytest.mark.parametrize("text,want", [
    ("606", 606), ("1,006", 1006), ("", None), ("?", None), ("—", None), ("{{0}}5", 5), ("37+", 37), ("12<ref>3</ref>", 12),
    ("0", 0), ("(3)", 3), ("'''45'''", 45), ("12 (3)", 12), ("49 {{small|(1)}}", 49), ("N/A", None),
])
def test_integer(text, want):
    assert integer(text) == want
    assert integer("−53") is None and integer("(–329)") is None and integer("-42↑") is None      # goals let in


@pytest.mark.parametrize("text,want", [
    ("{{birth date|1937|10|11|df=y}}", ("1937-10-11", "day")), ("{{birth date and age|df=yes|1987|6|24}}", ("1987-06-24", "day")),
    ("{{Birth date and age|1987|06|24}}", ("1987-06-24", "day")), ("24 June 1987", ("1987-06-24", "day")),
    ("June 24, 1987", ("1987-06-24", "day")), ("{{birth year and age|1987}}", ("1987-01-01", "year")),
    ("{{birth year and age|1987|6}}", ("1987-06-01", "month")), ("{{circa}} 1900", ("1900-01-01", "year")), ("", (None, None)),
    ("{{birth-date|24 June 1987}}", ("1987-06-24", "day")), ("1987", ("1987-01-01", "year")), ("{{Birth date|1900|2|30}}", ("1900-01-01", "year")),
    ("{{start date and age|1886}}", ("1886-01-01", "year")), ("{{Sda|2004}}", ("2004-01-01", "year")), ("{{bya|1956}}", ("1956-01-01", "year")), ("{{Start date and age|1899|11|29|df=y}}", ("1899-11-29", "day")),
])
def test_date(text, want):
    assert date(text) == want


def test_death_date_and_age():
    t = "{{death date and age|2023|10|21|1937|10|11|df=y}}"
    assert date(t) == ("2023-10-21", "day")
    assert date(t, 1) == ("1937-10-11", "day")


@pytest.mark.parametrize("text,want", [
    ("{{height|m=1.70}}", 170), ("{{height|ft=5|in=8}}", 173), ("1.70 m", 170), ("183 cm", 183), ("6 ft 1 in", 185),
    ("{{convert|1.88|m|ftin|abbr=on}}", 188), ("{{convert|6|ft|1|in|m}}", 185), ("5'11\"", 180), ("1,83 m", 183), ("", None),
    ("{{height|cm=183}}", 183), ("17 m", None), ("{{convert|183|cm|ftin}}", 183), ("{{height|m=1.92|precision=0}}<ref>x</ref>", 192),
    ("1.80", 180), ("{{height|ft=5|in=10+1/2}}", 178),
])
def test_height(text, want):
    assert height_cm(text) == want


def test_links_and_labels():
    t = "→ [[Foo F.C.|Foo]] (loan), [[bar_Town#History|Bar]], [[File:x.jpg]], {{ill|Baz FC|de|Baz}}"
    assert links(t) == [("Foo F.C.", "Foo"), ("Bar Town", "Bar"), ("Baz FC", "Baz FC")]


def test_a_switch_is_no_label():
    t = "{{ill|Myongji University|ko|명지대학교 축구부|display=1}}, {{ill|Foo SK|de|lt=Foo}}"
    assert plain(t) == "Myongji University, Foo" and links(t) == [("Myongji University", "Myongji University"), ("Foo SK", "Foo")]


@pytest.mark.parametrize("text, want", [("20px|Chile Arturo Vidal", "Arturo Vidal"), ("Sun Jihai [孙继海]", "Sun Jihai"), ("[Limpopo]", "Limpopo"), ("Buenos Aires,", "Buenos Aires"), ("?", None), ("'t Zandt", "'t Zandt"),
                                        ("Zagreb, [[Kingdom of Yugoslavia|Kingdom of Serbs, Croats and Slovenes]", "Zagreb, Kingdom of Serbs, Croats and Slovenes"), ("Periquitos  Blanc-i-blaus", "Periquitos Blanc-i-blaus"), ("1860", "1860")])
def test_neat(text, want):
    assert neat(text) == want
    assert neat("2010,", name=True) is None
    assert neat("Octávio Veiga manager = Alberto Teixeira") == "Octávio Veiga" and neat("Defender current_club = Escorpiones") == "Defender"
    assert neat("founded = 1983") is None and neat("52,500 (Ed Sheeran, +–=÷× Tour)") == "52,500 (Ed Sheeran, +–=÷× Tour)"


def test_sortname_is_a_link():
    assert links("{{sortname|Tom|Parker|Tom Parker (footballer)}}") == [("Tom Parker (footballer)", "Tom Parker")]
    assert links("{{sortname|Bob|Young|nolink=1}}") == []
    assert plain("{{sortname|Bob|Young|nolink=1}}") == "Bob Young"


def test_plain():
    assert plain("'''[[A|B]]''' {{small|(loan)}}<br />{{nowrap|C D}} &amp; E<ref>x</ref>") == "B (loan) C D & E"
    assert plain("{{ubl|A|B [[C]]}}", keep_lines=True) == "A\nB C"
    assert plain("{{plainlist|\n* A\n* B\n}}", keep_lines=True) == "A\nB"


def test_title_and_categories():
    assert title_of("juventus_FC#Squad") == "Juventus FC"
    assert categories("[[Category:Arsenal F.C. players|Henry]] [[category:1977 births]]") == ["Arsenal F.C. players", "1977 births"]


# ---------- names the templates go by ----------
@pytest.mark.parametrize("text, kind", [
    ("{{Football club infobox\n| clubname = FC Koper", {"club"}),
    ("{{Infobox football club 2\n|", {"club"}),
    ("{{Infobox football club\n|", {"club"}),
    ("{{Infobox football club season\n|", {"season"}),
    ("{{Brazil football club season2\n|", {"season"}),
    ("{{Infobox football team\n|", {"club"}),
    ("{{Infobox footballer\n|", {"person"}),
    ("{{Football player infobox\n|", {"person"}),
    ("{{infobox_football_biography|", {"person"}),
    ("{{Infobox gridiron football biography\n|", set()),
    ("{{National football team\n|", {"national"}),
    ("{{European national under-21 football team\n|", {"national"}),
    ("{{National football team women\n|", set()),
    ("{{Infobox Sports Centre\n|", {"venue"}),
    ("{{Infobox NFL team\n|", set()),
    ("{{Infobox football league season\n|", {"competition"}),
])
def test_template_names(text, kind):
    assert templates.kinds(text) == kind


def test_numbers_inside_formatnum():
    assert plain("{{formatnum: 61905}} (Liverpool v [[Wolves]])") == "61905 (Liverpool v Wolves)"
    assert integer("{{formatnum:78886|R}}") == 78886


def test_record_attendance_skips_the_match_date():
    page = {"id": 1, "t": "Ground", "ns": 0, "rev": 1, "ts": "", "x": "{{Infobox stadium\n| name = Ground\n| record_attendance = {{formatnum: 61,905}} (A v B, 2 February 1952)\n}}"}
    assert pages.read_venue(page)["record_attendance"] == 61905
    page["x"] = "{{Infobox stadium\n| name = Ground\n| record_attendance = (A v B, 2 February 1952)\n}}"
    assert pages.read_venue(page)["record_attendance"] is None


def test_sortable_squad_rows():
    page = {"id": 1, "t": "2022 Oakland Roots SC season", "ns": 0, "rev": 1, "ts": "", "x": "==Squad==\n{{Fs player sort|no=4|nat=USA|pos=DF|first=Max|last=Ornstil}}\n{{Fs player sort|no=5|nat=USA|pos=DF|first=Tom|last=Lee|dab=soccer}}\n{{fb ss player 3|p=[[Iker Casillas|Casillas]]|n=1|pos=GK}}\n"}
    rows = [r for s in squads.read_squads(page) for r in s["rows"]]
    assert [(r["no"], r["title"], r["name"]) for r in rows] == [(4, "Max Ornstil", "Max Ornstil"), (5, "Tom Lee (soccer)", "Tom Lee"), (1, "Iker Casillas", "Casillas")]


def test_club_and_ground_without_a_box():
    club = {"id": 1, "t": "Toronto Italia", "ns": 0, "rev": 1, "ts": "", "x": "'''Toronto Italia''' was a club.\n[[Category:Association football clubs established in 1947]]\n[[Category:Soccer clubs in Toronto]]"}
    r = pages.read_club(club)
    assert (r["name"], r["founded"], r["founded_precision"], r["stub_box"]) == ("Toronto Italia", "1947-01-01", "year", True)
    ground = {"id": 2, "t": "Kras Stadion", "ns": 0, "rev": 1, "ts": "", "x": "The '''Kras Stadion''' is a ground in [[Volendam]] with a capacity of 6,984 people. {{Coord|52|29|30|N|5|3|56|E}}\n[[Category:Football venues in the Netherlands]]\n[[Category:Sports venues completed in 1975]]"}
    r = pages.read_venue(ground)
    assert (r["name"], r["capacity"], r["opened"]) == ("Kras Stadion", 6984, "1975-01-01") and r["coords"]
    assert pages.read_club({**club, "t": "List of football clubs in the Netherlands"}) is None
    assert pages.read_venue({**club}) is None


def test_separate_stays():
    assert spans("2001–2003, 2005") == [(2001, 2003, False), (2005, 2005, False)]
    assert spans("1999–01") == [(1999, 2001, False)] and spans("2012-05") == [(2012, 2012, False)] and spans("") == []
    box = {"id": 1, "t": "Template:São Paulo FC managers", "ns": 10, "rev": 1, "ts": "", "x": "{{Football manager history\n|list1=\n* [[Muricy Ramalho|Muricy]] (1996<sup>c</sup>, 1996–97, 2006–09)\n* [[Telê Santana|Telê]] (1990–96)\n}}"}
    rows = [(r["name"], r["start"], r["end"], r["caretaker"]) for r in lists.read_navbox(box)["rows"]]
    assert rows == [("Muricy", 1996, 1996, True), ("Muricy", 1996, 1997, False), ("Muricy", 2006, 2009, False), ("Telê", 1990, 1996, False)]


def test_words_after_the_club_say_what_he_coached():
    d = {"managerclubs1": "[[FC Dynamo Kyiv|Dynamo Kyiv]] U19", "manageryears1": "2017–2025", "managerclubs2": "[[Club Atlético River Plate|River Plate]] Youth Team", "manageryears2": "2004–",
         "managerclubs3": "[[Chelsea F.C.|Chelsea]]", "manageryears3": "1996, 2006–2009", "managerclubs4": "[[Aston Villa F.C.|Aston Villa]] (assistant)", "manageryears4": "2001"}
    assert [(s["name"], s["start"], s["role"]) for s in pages._manager_spells(d)] == [("Dynamo Kyiv", 2017, "youth"), ("River Plate", 2004, "youth"), ("Chelsea", 1996, "manager"), ("Chelsea", 2006, "manager"), ("Aston Villa", 2001, "assistant")]


@pytest.mark.parametrize("text, want", [
    ("1959 (original club)<br>{{Start date|2020}} (current club)", ["1959-01-01", "2020-01-01"]),
    ("1921 (as NK Pomorac); November 2014 (as NK Pomorac 1921)", ["1921-01-01", "2014-11-01"]),
    ("{{Start date and age|df=yes|29 August 1926}}, as ''Associazione Calcio Fiorentina''<br>{{Start date and age|df=yes|1 August 2002}}, as ''Florentia Viola''", ["1926-08-29", "2002-08-01"]),
    ("{{Start date and age|2009|6|2|df=y}}", ["2009-06-02"]), ("July 1, 1907", ["1907-07-01"]), ("", []),
])
def test_every_date_in_a_field(text, want):
    assert [d for d, _ in dates(text)] == want


def test_a_club_that_closed_and_came_back_is_open():
    page = {"id": 1, "t": "Port Vale F.C.", "ns": 0, "rev": 1, "ts": "", "x": "{{Infobox football club\n| clubname = Port Vale\n| founded = 1876\n}}\n[[Category:Football clubs in England]]\n[[Category:Association football clubs established in 1876]]\n[[Category:Association football clubs disestablished in 1907]]"}
    r = pages.read_club(page)
    assert (r["founded"], r["dissolved"], r["defunct"]) == ("1876-01-01", None, False)
    page["x"] = page["x"].replace("Football clubs in England", "Defunct football clubs in England")
    assert pages.read_club(page)["dissolved"] == "1907-01-01"


@pytest.mark.parametrize("text,want", [
    ("2008–20??", [(2008, None, False)]), ("1976–197?", [(1976, None, False)]), ("198?–1981", [(None, 1981, False)]), ("19xx–1922", [(None, 1922, False)]),
    ("1914–19xx", [(1914, None, False)]), ("2006–200x", [(2006, None, False)]), ("1987–19??", [(1987, None, False)]), ("????–1995", [(None, 1995, False)]), ("19??–1929", [(None, 1929, False)]),
    ("1987–1988?", [(1987, 1988, False)]), ("197?–198?", []), ("1985–10/1987", [(1985, 1987, False)]), ("01/07/1988 – 12/1989", [(1988, 1989, False)]), ("08.1994–06.1997", [(1994, 1997, False)]), ("01.07.2003 – 30.06.2005", [(2003, 2005, False)]), ("2004.–2006.", [(2004, 2006, False)]),
    ("1998/99", [(1998, 1999, False)]), ("1934/1935", [(1934, 1935, False)]), ("2024–", [(2024, None, True)])])
def test_years_nobody_knows(text, want):
    assert spans(text) == want


def test_manager_list_sections():
    row = lambda n, a, b: "|-\n| [[" + n + "]] || " + a + " || " + b + "\n"
    table = lambda *rows: '{| class="wikitable"\n! Name !! From !! To\n' + "".join(rows) + "|}\n"
    x = "== Managers ==\n" + table(row("Ann Other", "1 July 1990", "30 June 1992"), row("Bob Other", "1 July 1992", "30 June 1994")) + "=== Caretaker managers ===\n" + table(row("Cas Other", "1 May 1992", "3 June 1992"), row("Dan Other", "1 May 1994", "3 June 1994")) \
        + "== Assistant managers ==\n" + table(row("Eli Other", "1 July 1990", "30 June 1994"), row("Fay Other", "1 July 1994", "30 June 1996"))
    got = lists.read_manager_list({"t": "List of Anytown F.C. managers", "x": x})
    assert [(r["name"], r["caretaker"]) for r in got["rows"]] == [("Ann Other", False), ("Bob Other", False), ("Cas Other", True), ("Dan Other", True)]


def test_capacity_by_year():
    assert pages.venue_capacity("7,600 (1927–1947)\n16,000 (1948)\n36,058 (1949–1956)\n80,126 (1984–1994)") == 80126
    assert pages.venue_capacity("18,203 (2021–present)\n21,530 (2019–2020)\n31,218 (1985–1997)") == 18203
    assert pages.venue_capacity("American football: 71,000 \n(Expandable to 75,000)\nSoccer: 42,500") == 42500
    assert pages.venue_capacity("75,024 (domestic matches)\n70,000 (international matches)") == 75024
    assert pages.venue_capacity("75,024 (domestic matches)\n66,000 (2005)\n69,901 (2006–2012)") == 75024


def test_other_sports_tables_are_skipped():
    row = "\n|-\n| 1994–95 || [[Dallas Stars]] || NHL || 30 || 6 || 5 || 11 || 19"
    hockey = '{| class="wikitable"\n! Season !! Team !! League !! GP !! G !! A !! Pts !! PIM' + row + "\n|}"
    soccer = '{| class="wikitable"\n! Season !! Club !! League !! Apps !! Goals\n|-\n| 1994–95 || [[Dallas Burn]] || MLS || 30 || 6\n|}'
    assert not tables.career_table(hockey)[0]
    assert [r["team"] for r in tables.career_table(soccer)[0]] == ["Dallas Burn"]


def test_a_career_box_inside_the_box_of_a_politician():
    from pages import read_person
    page = lambda x: {"x": x, "t": "George Weah", "id": 1, "rev": 1, "ts": "2026-12-01"}
    inner = "{{Infobox football biography\n| embed = yes\n| height = {{height|m=1.84}}\n| years1 = 1995–2000\n| clubs1 = [[AC Milan]]\n| caps1 = 114\n| goals1 = 46%s\n}}"
    outer = "{{Infobox officeholder\n| name = George Weah\n| office = President of Liberia\n| birth_name = George Manneh Oppong Ousman Weah\n| birth_date = {{birth date and age|1966|10|1|df=y}}\n| birth_place = [[Monrovia]], Liberia\n| module = " + inner % "" + "\n}}\n'''George Weah''' is a politician."
    p = read_person(page(outer))
    assert (p["dob"], p["birth_place"], p["birth_links"], p["full_name"], p["height"]) == ("1966-10-01", "Monrovia, Liberia", ["Monrovia"], "George Manneh Oppong Ousman Weah", 184)
    assert len(p["senior"]) == 1 and "AC Milan" in str(p["senior"][0])
    own = read_person(page("{{Infobox person\n| birth_place = Paris\n| module = " + inner % "\n| birth_place = [[Monrovia]]\n| birth_date = {{birth date|1966|10|1}}\n| death_date = {{circa|1999}}" + "\n}}"))
    assert (own["birth_place"], own["dob"], own["dod"]) == ("Monrovia", "1966-10-01", "1999-01-01")               # what the football box says itself comes first
    apart = read_person(page("{{Infobox person\n| birth_place = Paris\n}}\n" + inner % ""))
    assert apart["birth_place"] is None                                                                               # a box beside it is another person's


def test_the_rows_tell_which_column_is_the_season():
    """Sol Campbell: the headings say Season, Club, but every row begins with the club."""
    head = '{| class="wikitable"\n!rowspan="2"|Season\n!rowspan="2"|Club\n!rowspan="2"|Division\n!colspan="2"|League\n!colspan="2"|Total\n|-\n!Apps!!Goals!!Apps!!Goals\n|-\n'
    rows = '|rowspan="2"|[[Tottenham Hotspur F.C.|Tottenham Hotspur]]\n|[[1992–93 Tottenham Hotspur F.C. season|1992–93]]\n|[[Premier League]]\n|1||1||1||1\n|-\n|1993–94\n|Premier League\n|34||0||42||1\n|}'
    got = tables.career_table(head + rows)[0]
    assert [(r["team"], r["season"], r["division"], r["league_apps"], r["apps"]) for r in got] == [("Tottenham Hotspur F.C.", "1992–93", "Premier League", 1, None), ("Tottenham Hotspur F.C.", "1993–94", "Premier League", 34, 42)]


def test_a_mark_before_the_attribute_switches_it_off():
    """Sergio Agüero: |!colspan="2"|[[2011–12 Manchester City F.C. season|2011–12]]. Browsers show one column, so do we."""
    t = '{| class="wikitable"\n!Club!!Season!!Division!!Apps!!Goals\n|-\n|[[Manchester City F.C.|Manchester City]]\n|!colspan="2"|[[2011–12 Manchester City F.C. season|2011–12]]\n|[[Premier League]]\n|34||23\n|}'
    assert [(r["season"], r["division"], r["league_apps"], r["league_goals"]) for r in tables.career_table(t)[0]] == [("2011–12", "Premier League", 34, 23)]


def _career(head, rows):
    got = tables.career_table('{| class="wikitable"\n' + head + "".join("|-\n" + "".join(c if c[:1] == "|" else f"|{c}\n" for c in r) for r in rows) + "|}")[0]
    return [(r["name"], r["season"], r["league_apps"], r["league_goals"], r["apps"], r["goals"]) for r in got]


_TWO = '!rowspan="2"|Club\n!rowspan="2"|Season\n!rowspan="2"|Division\n!colspan="2"|League\n!colspan="2"|Cup\n!colspan="2"|Total\n|-\n!Apps!!Goals!!Apps!!Goals!!Apps!!Goals\n'


def test_one_figure_for_several_rows():
    """Martín Palermo: Apertura and Clausura have a row each but one total. Ranti Martins: "49 matches" for three seasons together."""
    half = _career(_TWO, [["Boca Juniors", '|rowspan="2"|2006–07\n', "Apertura", "16", "11", '|rowspan="2"|10\n', '|rowspan="2"|5\n', '|rowspan="2"|47\n', '|rowspan="2"|27\n'],
                          ["Boca Juniors", "Clausura", "15", "11"], ["Boca Juniors", "2007–08", "Apertura", "17", "12", "1", "0", "18", "12"]])
    assert half == [("Boca Juniors", "2006–07", 31, 22, 47, 27), ("Boca Juniors", "2007–08", 17, 12, 18, 12)]
    years = _career(_TWO, [["Dempo", "2004–05", "NFL", '|rowspan="2"|49\n', "15", "–", "7", '|rowspan="2"|66\n', "22"], ["Dempo", "2005–06", "NFL", "14", "–", "1", "15"], ["Dempo", "2006–07", "NFL", "18", "12", "–", "–", "18", "12"]])
    assert years == [("Dempo", "2004–05", None, 15, None, 22), ("Dempo", "2005–06", None, 14, None, 15), ("Dempo", "2006–07", 18, 12, 18, 12)]
    line = _career(_TWO, [["Azovstal", '|colspan="2"|\n', '|colspan="2"|Championship\n', '|colspan="2"|Cup\n', '|rowspan="2"|22\n', '|rowspan="2"|3\n'], ["Azovstal", "1961", "Class B", "20", "3", "2", "0"]])
    assert line == [("Azovstal", "1961", 20, 3, 22, 3)]
    noughts = _career(_TWO, [["Aberdeen", "1994–95", "Premier", "20", '|rowspan="2"|0\n', "1", "0", "21", '|rowspan="2"|0\n'], ["Aberdeen", "1995–96", "Premier", "12", "2", "0", "14"]])
    assert [(r[3], r[5]) for r in noughts] == [(0, 0), (0, 0)]


def test_a_league_of_a_state_is_not_the_league():
    head = '!rowspan="2"|Club\n!rowspan="2"|Season\n!colspan="2"|State League\n!colspan="2"|Brazilian Série A\n!colspan="2"|Brazilian Série B\n!colspan="2"|Copa do Brasil\n!colspan="2"|Total\n|-\n!Apps!!Goals!!Apps!!Goals!!Apps!!Goals!!Apps!!Goals!!Apps!!Goals\n'
    assert _career(head, [["Vasco", "2009", "11", "2", "–", "–", "30", "3", "5", "0", "46", "5"], ["|\n", "2010", "9", "0", "20", "1", "–", "–", "2", "0", "31", "1"]]) \
        == [("Vasco", "2009", 30, 3, 46, 5), ("Vasco", "2010", 20, 1, 31, 1)]             # the empty cell is still Vasco


def test_headings_in_one_cell():
    head = "!Season!!Team!!Division!!League Apps!!League Goals!!Cup*Apps!!Cup Goals!!Total Apps!!Total Goals\n"
    assert _career(head, [["2000–01", "Torquay", "3", "6", "1", "2", "0", "8", "1"]]) == [("Torquay", "2000–01", 6, 1, 8, 1)]
    assert _career("!Year!!Club!!Games!!Goals\n", [["1995", "Smena", "34", "1"]]) == [("Smena", "1995", 34, 1, None, None)]


def test_rows_in_another_order_indoor_seasons_and_sums():
    """Harry Seaden: "League One | 2018–19" in some rows and "2022–23 | Isthmian League" in others. Ron Futcher's indoor season is no football season."""
    got = _career(_TWO, [["Southend", "League One", "2018–19", "3", "0", "–", "–", "3", "0"], ["Billericay", "2022–23", "Isthmian League", "42", "0", "4", "0", "46", "0"], ["Tulsa", "2023–24", "NASL Indoor", "26", "23", "–", "–", "26", "23"],
                          ["Margate", "2023–24", "Total", "42", "0", "4", "0", "46", "0"]])
    assert got == [("Southend", "2018–19", 3, 0, 3, 0), ("Billericay", "2022–23", 42, 0, 46, 0)]


def test_a_second_table():
    """Pelé's years in New York stand in a table of their own. Harold Jarman also played cricket for Gloucestershire."""
    table = lambda club, *years: '{| class="wikitable"\n!Club!!Season!!Apps!!Goals\n' + "".join(f"|-\n|[[{club}]]\n|{y}\n|{n}\n|1\n" for y, n in years) + "|}\n"
    text = table("Santos", ("1972", 30), ("1973", 28), ("1974", 20)) + table("New York Cosmos", ("1975", 9), ("1976", 22)) + table("Gloucestershire", ("1961", 3))
    assert [(r["team"], r["start"]) for r in tables.career_table(text, {"Santos", "New York Cosmos"})[0]] == [("Santos", 1972), ("Santos", 1973), ("Santos", 1974), ("New York Cosmos", 1975), ("New York Cosmos", 1976)]
    assert len(tables.career_table(text)[0]) == 3
    college = table("SMU Mustangs", ("1994", 20), ("1995", 24)) + table("Carolina Courage", ("2001", 21))
    assert [r["team"] for r in tables.career_table(college, {"Carolina Courage"})[0]] == ["Carolina Courage"]


def test_league_and_club_the_other_way_round():
    """Ali Ahmadi: the headings are Club, Division, Season and the rows begin with the league. A note across all columns is no season."""
    t = '{| class="wikitable"\n!Club!!Division!!Season!!Apps!!Goals\n|-\n|[[Persian Gulf Pro League|Pro League]]\n|[[Sepahan S.C.|Sepahan]]\n|2016–17\n|3\n|0\n|-\n|colspan="5"|In 2017–18 there was no league\n|}'
    assert [(r["team"], r["name"], r["season"], r["division"], r["league_apps"]) for r in tables.career_table(t, {"Sepahan S.C.", "Sepahan"})[0]] == [("Sepahan S.C.", "Sepahan", "2016–17", "Pro League", 3)]


def test_club_years_and_years_with_the_country():
    """Cristiano Ronaldo has more rows with Portugal's teams than with his clubs: both tables count."""
    club = '{| class="wikitable"\n!Club!!Season!!Division!!Apps!!Goals\n|-\n|[[Real Madrid CF|Real Madrid]]\n|2009–10\n|[[La Liga]]\n|29||26\n|}\n'
    land = '{| class="wikitable"\n!rowspan="2"|Team\n!rowspan="2"|Year\n!colspan="2"|Competitive\n!colspan="2"|Total\n|-\n!Apps!!Goals!!Apps!!Goals\n|-\n|rowspan="2"|[[Portugal national football team|Portugal]]\n|2003||0||0||2||0\n|-\n|2004||11||7||16||7\n|}'
    assert [(r["name"], r["start"], r["league_apps"]) for r in tables.career_table(club + land)[0]] == [("Real Madrid", 2009, 29), ("Portugal", 2003, 2), ("Portugal", 2004, 16)]


def test_blank_cup_columns_make_no_total():
    head = '{| class="wikitable"\n!rowspan="2"|Club\n!rowspan="2"|Season\n!colspan="3"|League\n!colspan="2"|Cup\n!colspan="2"|Total\n|-\n!Division!!Apps!!Goals!!Apps!!Goals!!Apps!!Goals\n|-\n|rowspan="3"|[[Borussia Mönchengladbach]]\n'
    rows = "|1980–81||Bundesliga||14||3||||||14||3\n|-\n|1981–82||Bundesliga||30||2||4||1||34||3\n|-\n|1982–83||Bundesliga||24||3||colspan=\"2\"|—||24||3\n|}"
    got = [(r["season"], r["league_apps"], r["apps"], r["goals"]) for r in tables.career_table(head + rows)[0]]
    assert got == [("1980–81", 14, None, None), ("1981–82", 30, 34, 3), ("1982–83", 24, 24, 3)]


def test_the_league_cup_is_not_the_league():
    groups = lambda *t: {k: {} for k in t}
    assert tables._leagues(groups("First Division", "FA Cup", "League Cup", "Europe", "Total"), ()) == ["First Division"]          # David Sadler
    assert tables._leagues(groups("S.League", "Singapore Cup", "League Cup Charity Shield", "Total"), ()) == ["S.League"]
    assert tables._leagues(groups("League Cup", "League", "Total"), ()) == ["League"]
    assert tables._leagues(groups("League Championship", "Cup"), ()) == ["League Championship"]
    assert tables._leagues(groups("Friendly", "Cup", "Regional championship", "Totals"), ["Friendly", "Division"]) == ["Regional championship"]
    assert tables._leagues(groups("Bundesliga", "DFB-Pokal"), ["Bundesliga", "Division"]) == ["Bundesliga"]
    assert tables._leagues(groups("Metropolitano", "Nacional", "Total"), ()) == ["Metropolitano", "Nacional"]                   # Norberto Alonso


def test_a_footnote_over_two_lines_stays_in_its_cell():
    """Mohammad Al-Shalhoub 2003–04: everything after the footnote used to end up in the same cell."""
    t = '{| class="wikitable"\n!A!!B!!C!!D\n|-\n|15||9{{efn|\nOne match in the [[Arab Cup|cup]]}}||1||24\n|-\n|x||[[Foo|Bar]||2||3\n|}'
    rows = tables.grid(t)
    assert [plain(c) for c in rows[1]] == ["15", "9", "1", "24"]
    assert [plain(c) for c in rows[2]][2:] == ["2", "3"] and len(rows[2]) == 4                    # a link that is never closed hides no cells


def seasons(*rows, total="Total"):
    head = f'{{| class="wikitable"\n!rowspan="2"|Club\n!rowspan="2"|Season\n!colspan="3"|League\n!colspan="2"|Cup\n!colspan="2"|{total}\n|-\n!Division!!Apps!!Goals!!Apps!!Goals!!Apps!!Goals\n'
    return head + "".join("|-\n" + (f'|[[{rows[0][0]}]]\n!colspan="2"|Total\n!' + "!!".join(r[1:]) if r[0] == "Total" else f"|[[{r[0]}]]\n|" + "||".join(r[1:])) + "\n" for r in rows) + "|}"


def totals_of(*rows, **kw):
    return [(r["apps"], r["goals"]) for r in tables.career_table(seasons(*rows, **kw))[0]]


def test_a_total_that_cannot_be_true():
    fine = [("Foo FC", str(y), "L1", "10", "1", "2", "0", "12", "1") for y in range(2000, 2004)]
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "34", "0", "1", "0", "0", "0"))[-1] == (35, 0)            # Sogahata 2014: the total was never filled in
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "30", "5", "4", "1", "3", "6"))[-1] == (34, 6)
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "30", "5", "4", "1", "41", "9"))[-1] == (34, 6)           # higher than league and cup together
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "30", "5", "4", "1", "–", "–"))[-1] == (34, 6)
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "30", "5", "", "", "36", "6"))[-1] == (36, 6)             # a blank cup cell: nobody filled it in
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "30", "5", "", "", "3", "6"))[-1] == (None, 6)
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "30", "5", "?", "?", "36", "6"))[-1] == (36, 6)


def test_a_row_of_dashes_says_nothing():
    """Bruno Silva at Ajax in 2010–11: no cell has a figure, so his total isn't nought but unknown."""
    fine = [("Foo FC", str(y), "L1", "10", "1", "2", "0", "12", "1") for y in range(2000, 2004)]
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "–", "–", "–", "–", "–", "–"))[-1] == (None, None)
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "0", "0", "–", "–", "–", "–"))[-1] == (0, 0)


def test_a_total_below_the_sum():
    """Matches: the sum. Goals: the total, unless the club's own total line fits the sum."""
    fine = [("Foo FC", str(y), "L1", "10", "1", "2", "0", "12", "1") for y in range(2000, 2004)]
    row = ("Foo FC", "2004", "L1", "30", "5", "4", "1", "32", "5")
    assert totals_of(*fine, row)[-1] == (34, 5)
    assert totals_of(*fine, row, ("Total", "70", "9", "12", "1", "82", "10"))[-1] == (34, 6)
    assert totals_of(*fine, row, ("Total", "70", "9", "12", "1", "80", "9"))[-1] == (32, 5)
    assert totals_of(*fine, row, ("Total", "70", "9", "12", "1", "99", "19"))[-1] == (34, 5)                   # fits neither


def test_sums_count_only_where_the_table_adds_up():
    odd = [("Foo FC", str(y), "L1", "10", "1", "2", "0", "15", "2") for y in range(2000, 2004)]                # the play-offs have no column
    assert totals_of(*odd) == [(15, 2)] * 4
    assert totals_of(*odd, ("Foo FC", "2004", "L1", "30", "5", "4", "1", "3", "6"))[-1] == (None, 6)


def test_a_lost_cell_moves_the_total():
    """Mandžukić 2017–18: "6|4" for "6||4"."""
    fine = [("Foo FC", str(y), "L1", "10", "1", "2", "0", "12", "1") for y in range(2000, 2004)]
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "32", "5", "4", "43", "10"))[-1] == (43, 10)
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "32", "5", "4", "10"))[-1] == (None, None)
    assert totals_of(*fine, ("Foo FC", "2004", "L1", "0", "0", "0", "0", "9", "0"))[-1] == (9, 0)               # noughts that nobody filled in


def test_a_table_with_nothing_but_totals():
    """István Csopaki's years with Hungary's youth teams: there is nothing to add up."""
    t = '{| class="wikitable"\n!rowspan=2|Team\n!rowspan=2|Year\n!colspan=2|Total\n|-\n!Apps!!Goals\n' + "".join(f"|-\n|[[Hungary U{n}]]\n|20{n}\n|{a}\n|{g}\n" for n, a, g in ((16, 3, 0), (17, 5, 0), (19, 5, 1), (20, 2, 0))) + "|}"
    assert [(r["apps"], r["goals"]) for r in tables.career_table(t)[0]] == [(3, 0), (5, 0), (5, 1), (2, 0)]


def test_a_translated_nickname_counts_too():
    """Only "Les Lions Indomptables" was kept of Cameroon's nickname, so "The Indomitable Lions" was not an answer."""
    from pages import split_names
    assert split_names("''Les Lions Indomptables''<br>(The Indomitable Lions)") == ["Les Lions Indomptables", "The Indomitable Lions"]
    assert split_names("{{lang|it|Giallorossoblù}} (The Yellow, Red & Blue), {{lang|it|Etnei}} (The [[Mount Etna|Etneans]])") == ["Giallorossoblù", "Etnei", "The Yellow, Red & Blue", "The Etneans"]
    assert split_names("''Killer King Cobra'' <br /> ''(จงอางพิฆาต)''") == ["Killer King Cobra"]
    assert split_names("''Die Mannschaft'' (lit. 'The Team') (since 1990)") == ["Die Mannschaft", "The Team"]
    assert split_names("Los Rojos (The Reds, The Devils)") == ["Los Rojos", "The Reds", "The Devils"]
    assert split_names("The Blues (unofficial)") == ["The Blues"]


def test_a_club_the_page_never_names():
    """Somebody wrote Barcelona into the career box of Nathan Taylor; the text and the season table know nothing of it."""
    from pages import unnamed
    spells = [{"team": "FC Barcelona", "name": "Barcelona"}, {"team": "Clitheroe F.C.", "name": "Clitheroe"}, {"team": "Atlético Madrid", "name": "Atlético"}, {"team": None, "name": "AIK"}]
    unnamed(spells, "'''Nathan Taylor''' is a forward who plays for [[Clitheroe F.C.|Clitheroe]]. He left AIK after a year at [[Real Oviedo]] and [[Manchester United F.C.|United]].")
    assert [s.get("quiet", False) for s in spells] == [True, False, True, False]


def test_a_dash_before_the_figures():
    """"–12" matches are 12 (Allan Wanga), but "–34" goals are those a goalkeeper let in."""
    from pages import _spells
    d = {"years1": "2001–2003", "clubs1": "[[Ajax]]", "caps1": "–12", "goals1": "–34", "years2": "2003–2005", "clubs2": "[[PSV Eindhoven|PSV]]", "caps2": "20", "goals2": "(1)", "years3": "2006", "clubs3": "[[Feyenoord]]", "caps3": "–", "goals3": "–"}
    assert [(s["apps"], s["goals"]) for s in _spells(d, "")] == [(12, None), (20, 1), (None, None)]
