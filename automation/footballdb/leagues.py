"""Leagues: what kind each one is, its level (which can change over the years) and its country."""
import re
from collections import Counter

from names import fold
from teams import country_from_cats

# leagues whose page has no box: Wikidata number, country, levels as (level, first season, last season)
NO_BOX = {"Scottish Football League Premier Division": (843012, "Scotland", [(1, 1975, 1997)]),
          "Mestaruussarja": (1608390, "Finland", [(1, 1930, 1989)]),
          "Intercity Football League": (715457, "Chinese Taipei", [(1, 2007, 2016)]),
          "Western Soccer Alliance": (2168257, "United States", []),
          "Lancashire Combination": (1054420, "England", [])}
# pages about the body that runs a league, where the league itself is meant
MEANS = {"Lega Pro": "Serie C", "Premier Soccer League": "South African Premiership", "Lega Italiana Calcio Professionistico": "Serie C",
         "K League": "K League 1", "J.League": "J1 League",            # the lower divisions are always called K League 2 and J2 League
         # Croatia renamed all its leagues in 2022, and the old titles now lead one level too low: the "First League" had been the top flight
         "Croatian First Football League": "Croatian Football League", "Croatian Second Football League": "First Football League (Croatia)",
         "Croatian Third Football League": "Second Football League (Croatia)",
         "Chinese Jia-B League": "China League One",                   # renamed in 2004
         "Liga de Ascenso": "Ascenso MX", "USL": "USL Championship", "Oberliga sudwest (1947–63)": "Oberliga Südwest (1945–1963)", "III liga, group A": "III liga"}
# titles that meant another league in some years: "Championnat National 2" was France's fourth level until 2026 and is the fifth now. (first season, last season, league)
RENAMED = {"Championnat National 2": (None, 2025, "Championnat National 1"), "Championnat de France amateur": (None, 2025, "Championnat National 1"),
           "Slovak First League": (2006, 2010, "2. Liga (Slovakia)")}                # on the pages of these seasons: the second level was the "1. liga", the top flight the "Superliga"
# the league that a link means in the years before (or after) the one it leads to: the "Premier League" of 1990 was the First Division. (first season, last season, league)
MOVED = {"Premier League": ((1888, 1991, "Football League First Division"),), "EFL Championship": ((1992, 2003, "Football League First Division"),),
         "EFL League One": ((1992, 2003, "Football League Second Division"),), "EFL League Two": ((1992, 2003, "Football League Third Division"),),
         "Scottish Premiership": ((1998, 2012, "Scottish Premier League"), (1975, 1997, "Scottish Football League Premier Division")),
         "Scottish Premier League": ((1975, 1997, "Scottish Football League Premier Division"), (2013, None, "Scottish Premiership")),
         "Scottish Championship": ((1975, 2012, "Scottish Football League First Division"),), "Scottish League One": ((1975, 2012, "Scottish Football League Second Division"),),
         "Scottish League Two": ((1994, 2012, "Scottish Football League Third Division"),), "NIFL Premiership": ((None, 2007, "Northern Ireland Football League"),),
         "League of Ireland Premier Division": ((1921, 1984, "League of Ireland"),),
         "Primera Federación": ((1977, 2020, "Segunda División B"),), "Segunda Federación": ((1977, 2020, "Segunda División B"),),
         "Tercera Federación": ((None, 2020, "Tercera División"),), "Tercera División": ((2021, None, "Tercera Federación"),),
         "Challenger Pro League": ((None, 2015, "Belgian Second Division"),), "Serbian SuperLiga": ((1992, 2005, "First League of Serbia and Montenegro"),),
         "Promotion League": ((None, 2011, "1. Liga Classic"),), "TFF 2. Lig": ((None, 2000, "TFF 1. Lig"),), "Ykkösliiga": ((None, 2023, "Ykkönen"),),
         "Super League Greece 2": ((None, 2018, "Football League (Greece)"),), "Serie C2": ((2014, None, "Serie C"),),
         "Israeli Premier League": ((1955, 1998, "Liga Leumit"),), "Hong Kong Premier League": ((None, 2013, "Hong Kong First Division League"),),
         "Chinese Super League": ((1987, 2003, "Chinese Jia-A League"),), "Chinese Jia-A League": ((2004, None, "Chinese Super League"),),
         "Japan Football League": ((1992, 1998, "Japan Football League (1992–1998)"),), "Japan Football League (1992–1998)": ((1999, None, "Japan Football League"),),
         "K3 League": ((2007, 2019, "K3 League (2007–2019)"),), "Championship (Indonesia)": ((None, 2016, "Liga Indonesia Premier Division"),),
         "Victorian Premier League Men's": ((None, 2013, "National Premier Leagues Victoria Men's"),), "Liga de Expansión MX": ((None, 2019, "Ascenso MX"),),
         "North American Soccer League": ((2011, None, "North American Soccer League (2011–2017)"),), "USL First Division": ((1990, 1995, "American Professional Soccer League"),),
         "Torneo Federal A": ((1995, 2013, "Torneo Argentino A"),)}
# divisions that have no page of their own: country, levels, what they are called, on which page and until when
DIVISIONS = {"Scottish Division One": ("Scotland", [(1, 1890, 1974)], r"\b(?:first|one|a|1)\b"), "Scottish Division Two": ("Scotland", [(2, 1893, 1974)], r"\b(?:second|two|b|2)\b"),
             "Scottish Division Three": ("Scotland", [(3, 1923, 1954)], r"\b(?:third|three|c|3)\b"),
             "Japan Soccer League Division 2": ("Japan", [(2, 1972, 1991)], r"\b(?:second|two|2|ii)\b"),
             "Irish Football League": ("Northern Ireland", [(1, 1890, 2007)], r"^(?!.*\b(?:first|second|b|intermediate|championship|ireland)\b).*\b(?:irish|n?ifl)\b"),
             "Irish League First Division": ("Northern Ireland", [(2, 1995, 2007)], r"^(?!.*\bireland\b).*\birish.*\bfirst\b"),
             "Indonesia Soccer Championship A": ("Indonesia", [(1, 2016, 2016)], r"\b(?:championship|isc) a\b"),        # the year the country was banned by FIFA
             "Indonesia Soccer Championship B": ("Indonesia", [(2, 2016, 2016)], r"\b(?:championship|isc) b\b")}
# where a name went down a level: until this season "1. deild" was the top flight, and "National 2" France's fourth level
WENT_DOWN = {"Iceland": (1996, ((r"^(?:1\. ?deild(?!.*kvenna)|first division)", "Besta deild karla"), (r"^(?:2\. ?deild(?!.*kvenna)|second division)", "1. deild karla (football)"))),
             "Faroe Islands": (2004, ((r"^1\. ?deild(?!.*kvinnur)", "Faroe Islands Premier League"), (r"^2\. ?deild(?!.*kvinnur)", "1. deild"))),
             "Croatia": (2021, ((r"^(?:1\. ?|prva )hnl\b", "Croatian Football League"), (r"^(?:2\. ?|druga )hnl\b", "First Football League (Croatia)"), (r"^(?:3\. ?|treća )hnl\b", "Second Football League (Croatia)"))),
             "France": (2025, ((r"\bcfa ?2\b|amateurs? 2\b|\bnational 3\b|\bn3\b", "Championnat National 2"), (r"\bcfa\b|^championnat de france amateurs?$|\bnational 2\b|\bn2\b", "Championnat National 1"),
                               (r"^(?:championnat )?national(?: 1)?$|^n1$", "Ligue 3")))}
_ELSEWHERE = re.compile(r"(?i)highland|junior|\beast|\bsouth|\bwest|\bnorth|\bcup\b|women|regional|youth|reserve")
# a page about a whole system of leagues; the words of the link ("Second Division") say which one is meant. The years are those in which it had one division only.
SYSTEMS = {"English Football League": [(1, 1888, 1891)], "Scottish Football League": [(1, 1890, 1892)], "National League (English football)": [(5, 1979, 2003)], "League of Ireland": [(1, 1921, 1984)],
           "United Soccer League": [], "Northern Ireland Football League": [], "Scottish Professional Football League": []}
# the division that such a system had in the years when it had only one, and the start years of the first and last of these seasons
ONE_DIVISION = {"English Football League": ("Football League First Division", ((1888, 1891),)), "Scottish Football League": ("Scottish Division One", ((1890, 1892), (1915, 1920))),
                "National League (English football)": ("National League (division)", ((1979, 2003),))}
# the box gives only today's level. Checked against the history that each of these pages tells.
LEVELS = {"Danish 1st Division": [(1, 1945, 1990), (2, 1991, None)], "Danish 2nd Division": [(2, 1945, 1990), (3, 1991, None)],      # the Superliga was put on top in 1991
          "Azadegan League": [(1, 1991, 2000), (2, 2001, None)], "Indian Football League": [(1, 2007, 2021), (2, 2022, None)],
          "Japan Football League": [(3, 1999, 2013), (4, 2014, None)], "Japanese Regional Leagues": [(4, 1999, 2013), (5, 2014, None)],
          "Liga Alef": [(2, 1955, 1975), (3, 1976, 1998), (4, 1999, 2008), (3, 2009, None)], "Serie D": [(4, 1948, 1977), (5, 1978, 2013), (4, 2014, None)],
          "1. Liga Classic": [(3, 1944, 2011), (4, 2012, None)], "Ettan Fotboll": [(2, 1987, 1999), (3, 2006, None)],
          "Division 2 (Swedish football)": [(2, 1924, 1986), (3, 1987, 2005), (4, 2006, None)], "Division 3 (Swedish football)": [(3, 1928, 1986), (4, 1987, 2005), (5, 2006, None)],
          "Oberliga Niederrhein": [(5, 2012, None)], "Oberliga Mittelrhein": [(5, 2012, None)], "Oberliga Nord": [(3, 1974, 1993), (4, 2004, 2007)],
          "Football League (Greece)": [(2, 1962, 2018), (3, 2019, 2020)],
          "Norwegian Second Division": [(2, 1963, 1990), (3, 1991, None)], "Norwegian Third Division": [(3, 1963, 1990), (4, 1991, None)],      # "1. divisjon" was the top flight until 1990
          "Norwegian Fourth Division": [(4, 1963, 1990), (5, 1991, None)], "Liga Premier de México": [(2, 1950, 1993), (3, 1994, None)],          # the Primera A came in between in 1994
          "Liga Indonesia First Division": [(2, 1994, 2007), (3, 2008, 2014)], "Liga Indonesia Second Division": [(3, 1994, 2007), (4, 2008, 2013)],
          "I-League 2": [(2, 2008, 2021), (3, 2022, None)], "Liga Perdana 2": [(2, 1998, 2003)], "National Amateur Football League": [(3, 2010, 2019)],
          "Derde Divisie": [(3, 2010, 2015), (4, 2016, None)], "Vierde Divisie": [(3, 1974, 2009), (4, 2010, 2015), (5, 2016, None)],            # once the Topklasse and the Hoofdklasse
          "NOFV-Oberliga": [(1, 1990, 1990), (3, 1991, 1993), (4, 1994, 2007), (5, 2008, None)],                                                # East Germany's last top flight had this name
          "East Region Premiership": [], "SJFA West Region Premiership": [],                                                                    # Scotland's juniors stood outside the system
          # the leagues below England's Football League: one more level above them since 1979 (the Alliance, now the National League) and since 2004 (its North and South)
          "Southern Football League": [(4, 1921, 1957), (5, 1958, 1978), (6, 1979, 2003), (7, 2004, None)], "Northern Premier League": [(5, 1968, 1978), (6, 1979, 2003), (7, 2004, None)],
          "Isthmian League": [(4, 1921, 1957), (5, 1958, 1978), (6, 1979, 2003), (7, 2004, None)]}
# countries whose second teams have no place down to this level (until that season): a row of the first team there is a slip, not its second team
FIRST_TEAMS_ONLY = {"England": (5, 9999), "Italy": (5, 2017), "Argentina": (9, 9999), "Greece": (9, 2020), "Brazil": (4, 9999), "Turkey": (9, 9999)}
_GERMAN = ((re.compile(r"Regionalliga\b"), 4, [(3, 1994, 2007), (4, 2008, None)]), (re.compile(r"(?:NOFV-)?Oberliga\b|Bayernliga$|Hessenliga$"), 5, [(3, 1978, 1993), (4, 1994, 2007), (5, 2008, None)]))
# leagues whose page also tells the story of the leagues before them, which have pages of their own
LIFE = {"EFL Championship": (2004, None), "EFL League One": (2004, None), "EFL League Two": (2004, None), "Super League Greece 2": (2019, None), "Championship (Indonesia)": (2017, None),
        "Scottish Football League First Division": (1975, 2012), "Scottish Football League Second Division": (1975, 2012), "Scottish Football League Third Division": (1994, 2012),
        "Ettan Fotboll": (1987, None), "Division 2 (Swedish football)": (1924, None), "Division 3 (Swedish football)": (1928, None), "Japan Soccer League": (1965, 1991),
        "Ykkösliiga": (2024, None), "China League One": (1989, None), "J1 League": (1993, None)}
COUNTRY = {"Torneio Rio–São Paulo": "Brazil", "Campeonato Sergipano Série A2": "Brazil", "Campeonato Piauiense Second Division": "Brazil"}     # neither box nor categories say it
NOT_OURS = ("other sport", "women", "futsal", "beach", "indoor", "college")          # played by others, or indoors
OUTDOOR = {"North American Soccer League"}             # it also held indoor seasons

STEPS = ("top", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth")
_STEP = re.compile(r"(?i)\b(" + "|".join(STEPS) + r")[- ](?:level|tier)\b.*\bleagues?\b")
_LEVEL = re.compile(r"(?<![\d–/-])(\d{1,2})(?!\d)(?:\s*(?:[–/&,-]|to|through|and|or)\s*\d{1,2}(?!\d))*\s*(?:\(([^()]*)\))?")
_SPAN = re.compile(r"(?i)(until|before|since|from)?\s*(\d{4})(?:\s*(?:season\s*)?(?:([–-])|to|until)\s*(?:(\d{4})|(\d\d)(?!\d))?)?")
_SPLIT = re.compile(r"(?i)until (\d{4}):? level (\d+)\W+(?:since|from) (\d{4}):? level (\d+)")
_PLACE = re.compile(r"(?i)\b(?:football|soccer|futsal|sports?|leagues?|cup|competitions?|tournaments?)\b.*\bin (?:the )?(.+)$")

# (kind, what its categories say, what its title says)
_KINDS = [("other sport", r"rugby|handball|bandy|basketball|hockey|volleyball|cricket|baseball|gaelic|hurling|netball|korfball|floorball|water polo|gridiron|(?<!south )(?<!central )(?<!north )american football|australian rules|seven-a-side|\b7-a-side|minifootball", r"handball|bandy|basketball|rugby|hockey|volleyball|cricket|cycling|korfball|floorball"),
          ("women", r"women|girls|female", r"women|femen|fémin|feminin|frauen|damall"),
          ("futsal", r"futsal|five-a-side", r"futsal"),
          ("beach", r"beach (?:soccer|football)", r"de praia|beach"),
          ("indoor", r"indoor", r"indoor|arena"),
          ("youth", r"youth|under-?\s?\d\d", r"youth|under-?\s?\d\d|sub-\d\d|\bu-?\d\d\b|primavera|juvenil|juniores|\bjuniors league"),
          ("college", r"university|college", r"university|college|\bBUCS\b"),
          ("reserve", r"reserve", r"reserve|beloften|spfl development|professional development"),
          ("state league", r"^state football leagues in brazil|^regional football leagues in india", r"^campeonato (?:sergipano|piauiense|acreano|alagoano|amapaense|amazonense|baiano|brasiliense|capixaba|carioca|catarinense|cearense|gaúcho|goiano|maranhense|mato|mineiro|paraense|paraibano|paranaense|paulista|pernambucano|potiguar|rondoniense|roraimense|sul-mato|tocantinense)")]
_CUP = re.compile(r"(?i)\bcup\b|\bcopa\b|coupe|pokal|taça|trophy|shield|\bpiala\b|\bcoppa\b|\bkupa\b|torneio|^(?:uefa|afc|caf|concacaf|conmebol)\b")
_GENERAL = re.compile(r"(?i)^(?:defunct |former |professional )?(?:men's )?(?:association football|football|soccer) leagues in\b")


KIND = {"Israeli Noar Premier League": "youth", "Torneo de Promoción y Reservas (Peru)": "reserve", "International Soccer League": "cup"}        # where the page doesn't say it


def kind_of(title, cats, level=None):
    """'league' is a men's senior outdoor league; everything else says what it is."""
    if title in KIND or re.search(r"(?i)\bplay-?offs?\b", title):
        return KIND.get(title, "cup")
    women = lambda c: re.search(r"(?i)women|girls", c)
    for kind, said, named in _KINDS:
        if re.search(named, title, re.I):
            return kind
        if not any(re.search(said, c, re.I) for c in cats):
            continue
        if kind == "women" and any(_STEP.search(c) and not women(c) for c in cats):
            continue                                   # League1 Alberta has one table for men and one for women
        if kind == "indoor" and title in OUTDOOR or kind == "reserve" and any(_GENERAL.match(c) for c in cats):
            continue                                   # the old Midland League: first teams and some second teams
        if kind in ("reserve", "youth", "college") and level:
            continue                                   # MLS Next Pro: second teams in the third level
        return kind
    return "cup" if _CUP.search(title) and not re.search(r"(?i)league(?! cup)", re.sub(r"(?i)^uefa .*", "", title)) else "league"


def another_sport(title, cats):
    """Is the page of one season about handball, hockey or an indoor league? "2017–18 Eliteserien (women's handball)" has the box of a football league and its name too."""
    _, said, named = _KINDS[0]
    return bool(re.search(named + r"|\(women|\bindoor\b|futsal", title, re.I) or any(re.search(said + r"|futsal|beach soccer|\bindoor\b", c, re.I) for c in cats))


def season_name(title):
    """The league behind the page of one season: '2016–17 EFL League Two' -> 'EFL League Two', '2025 Major League Soccer season' -> 'Major League Soccer'."""
    m = re.match(r"^\d{4}(?:[–/-]\d{2,4})?\s+(?!in\b)(.+?)(?:\s+season)?$", title or "") or re.match(r"^(\D{4,}?)\s+(?:season\s+)?\d{4}(?:[–/-]\d{2,4})?(?:\s+season)?$", title or "")
    return m.group(1) if m else None


def is_league_page(title):
    """Not the page of one season, one match or one summer: a year in brackets only tells two leagues of one name apart."""
    return not re.search(r"(?i)\d{4}|\bseason\b|\w\s+v(?:s\.?)?\s|\d–\d", re.sub(r"\([^()]*\)", "", title))


def _spans(text):
    """'1965–1967, 1977–2019 & 2021–present' -> [(1965, 1967), (1977, 2019), (2021, None)]; 'until 1992' -> [(None, 1992)]; 'since 2014' -> [(2014, None)]."""
    out = []
    for word, a, dash, b, short in _SPAN.findall(text or ""):
        a = int(a)
        if not 1850 <= a <= 2100:
            continue
        if word.lower() in ("until", "before"):
            out.append((None, a))
        elif b or short:
            b = int(b) if b else a // 100 * 100 + int(short)
            out.append((a, b if b >= a else b + 100))
        else:
            out.append((a, None if dash or word else a))
    return out


def levels(text):
    """What a box says about the level: '1 (1888–1992) 2 (1992–2004)' -> [(1, 1888, 1991), (2, 1992, 2004)], '7–8' -> [(7, None, None)].
    The years are those in which a season began: the season 1991–92 was the last one at the first level."""
    text = re.sub(r"\[\[(?:[^\[\]|]*\|)?|\]\]", "", text or "")
    if m := _SPLIT.search(text):
        found = [(int(m[2]), [(None, int(m[1]))]), (int(m[4]), [(int(m[3]), None)])]
    else:
        found = [(int(n), _spans(years)) for n, years in _LEVEL.findall(text) if 1 <= int(n) <= 20]
        if m := re.search(r"(?i)national level (\d+)", text):            # "Regional Level 1. State Level 3-5. National Level 4-7."
            found = [(int(m[1]), [])]
    if not any(spans for _, spans in found):
        return [(found[0][0], None, None)] if found else []
    rows = sorted(((a, z, n) for n, spans in found for a, z in spans), key=lambda r: (r[0] or 0, r[1] or 9999))
    out = []
    for i, (a, z, n) in enumerate(rows):
        nxt = rows[i + 1][0] if i + 1 < len(rows) else None
        if z and nxt and nxt <= z:
            z = max(nxt - 1, a or 0)                     # 1888–1992, then 1992–2004
        if out and out[-1][0] == n and out[-1][2] and a and a <= out[-1][2] + 1:
            out[-1] = (n, out[-1][1], z)                 # the same level under another name
        else:
            out.append((n, a, z))
    return out


def league_levels(box, cats, wikidata=None):
    """[(level, first season, last season)], the present (or last) level last. The box comes first; its categories correct a plain number that they
    contradict: "4" is the number of divisions in Sudan, whose Premier League is "top-level"."""
    rows = levels(box)
    said = sorted({STEPS.index(m.group(1).lower()) + 1 for c in cats if (m := _STEP.search(c))})
    if rows and said and rows == [(rows[0][0], None, None)] and rows[0][0] not in said and (said[0] == 1 or rows[0][0] == 1):
        rows = []
    if not rows and said:
        rows = [(said[0], None, None)]
    if not rows and wikidata:
        rows = [(wikidata, None, None)]
    return [r for r in rows if r[0] <= 12]


def now(rows):
    return max(rows, key=lambda r: (r[2] or 9999, r[1] or 0))[0] if rows else None


def nearest(votes, year):
    """[(league, {year: rows}, weight)] -> the league that these words meant around that year."""
    near = lambda y: 1 / (1 + (abs(y - year) if y and year else 30)) ** 2
    return max(votes, key=lambda v: v[2] * sum(n * near(y) for y, n in v[1].items()))[0] if votes else None


def life(fields, cats=(), seasons=()):
    """The start years of the first and last season of a league. A season outside them was played in another league, whatever the link says: the
    Scottish Premier League began in 1998 and ended in 2013. seasons: the start years of its season pages; they show which season was the last one
    before it "folded in 2013". Without them one year is allowed on the early side ("founded in 1992", first season 1991–92)."""
    years = lambda *keys: [int(y) for k in keys for y in re.findall(r"\b(1[89]\d\d|20\d\d)\b", (fields.get(k) or [""])[0])]
    a = min(years("founded") or years("first"), default=None)
    z = max(years("folded", "dissolved", "disbanded") or [int(y) for c in cats for y in re.findall(r"disestablished in (\d{4})|^(\d{4}) disestablishments", c) for y in y if y] or years("last"), default=None)
    known = len(seasons) >= 5
    if a:
        a = min(seasons) if known and a <= min(seasons) <= a + 1 else a - 1
    if z:
        z = max(seasons) if known and z - 2 <= max(seasons) <= z else z
    return a, z


def levels_of(title, country, box, cats, wikidata=None):
    """The levels of a league over the years; country: its name."""
    if title in LEVELS:
        return LEVELS[title]
    rows = league_levels(box, cats, wikidata)
    if len(rows) == 1 and rows[0][1:] == (None, None):
        if country == "England" and rows[0][0] >= 6:
            return [(rows[0][0], 2004, None)]          # everything below the Conference moved down a level when it was split in 2004
        if country == "Germany":
            return next((history for name, now_, history in _GERMAN if name.match(title) and rows[0][0] == now_), rows)
    return rows


def division(country, page, words, year):
    """What the words meant in that country in that year, where today's page of that name is about another level: "First Division" at a Scottish club before
    1975 was the top flight. Often that division has no page of its own (DIVISIONS)."""
    if not words or not year or _ELSEWHERE.search(words):
        return None
    until, names = WENT_DOWN.get(country, (0, ()))
    if year <= until:
        return next((name for called, name in names if re.search(called, words, re.I)), None)
    for name, (home, levels, called) in DIVISIONS.items():
        if home == country and levels[0][1] <= year <= levels[-1][2] and re.search(called, words, re.I) and (home != "Japan" or page == "Japan Soccer League") and "League of Ireland" not in (page or ""):
            return name                                # Derry City play in the Republic's league


def meant(title, year, final):
    """The page a link means. Both the title in the link and the page it leads to can need translating."""
    title = MEANS.get(title, title)
    a, z, other = RENAMED.get(title, (0, 0, None))
    title = final(other if other and (a or 0) <= (year or 0) <= z else title)
    title = final(MEANS[title]) if title in MEANS else title
    for a, z, other in MOVED.get(title, ()) if year else ():
        if (a or 0) <= year <= (z or 9999):
            return final(other)
    return title


def meanings(title, final):
    """Every page that a link can mean, in one year or another."""
    first = {meant(title, year, final) for year in (None, 9999)}
    return first | {final(other) for t in first for *_, other in MOVED.get(t, ())}


def country_named(cats, countries):
    """The country most of its categories name: "Defunct football leagues in Israel"."""
    named = Counter()
    for x in cats:
        c = country_from_cats([x], countries) or ((m := _PLACE.search(x)) and countries.by_name.get(fold(m.group(1)))) or None
        if c:
            named[c] += 1
    return named
