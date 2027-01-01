"""Who took part in a season of a league: the tables and lists of clubs on pages such as "1965–66 La Liga" and "1950–51 Football League"."""
import re

from names import fold
from squads import _at, _headings
from tables import find_tables, grid
from wikitext import find_templates, integer, links, plain, strip_noise

SEASON_BOX = r"infobox[ _]+(?:football|soccer)[ _]+league[ _]+season\b"
_TEAM_COL = re.compile(r"(?i)^(?:teams?|clubs?|sides?|(?:team|club)(?:'s)? names?|squads?|participants?)\b")
_PLAYED = re.compile(r"(?i)^(?:pld|pl|p|gp|mp|m|g|played|games(?: played)?|matches(?: played)?|pts|pt|points|w|won|wins)\.?$")
_AT_HOME = re.compile(r"(?i)stadium|ground|venue|arena|location|\bcity\b|\btown\b|home|capacity|region|province|county|manager|coach|captain|founded|previous season|last season|position in|seats")
_OTHER_TABLE = re.compile(r"(?i)player|scorer|outgoing|incoming|replaced|vacancy|opponent|result|score|\btitles\b|winners?|runners?[ -]?up|attendance|transfer|referee|round|match(?:es)? (?:lost|won) in|date|promoted|relegated|replacement|goalkeeper|clean sheets|\bhome team|away team")
# tables that hold more, or other, clubs than the league: 2 = not to be trusted, 1 = only when the page has nothing better
_OTHER_CLUBS = re.compile(r"(?i)play[ -]?-?offs?|play[ -]?outs?|promotion|relegation|qualif|barrage|test match|liguilla|finals?\b(?! (?:league )?(?:tables?|standings?|classification|ranking))|knock-?out|\bcups?\b|europe|all-time|women|ladies|reserve|youth|under-?\d|second teams?|next season|previous season")
_ASIDE = re.compile(r"(?i)aggregate|combined|overall|disciplin|\bhome\b|\baway\b|half|results|changes|personnel|kits?\b|sponsor|statistics|attendances?|awards?|see also")
_LISTS = re.compile(r"(?i)^(?:the |list of |(?:participating|competing|member|league|qualified|19\d\d|20\d\d|[\d–/-]+) )*(?:teams?|clubs?|participants?|members?|entrants|competitors|stadi(?:a|ums?)(?: and locations?)?|locations?|venues?|grounds?|team (?:locations?|overview|information|summar(?:y|ies))|overview|club (?:locations?|information))\b")
_MARKS = re.compile(r"(?i)\s*(?:\((?:c|p|r|o|q|x|y|a|e|t|w|d|champions?|promoted|relegated|team|new|title holders?|defending champions?|reserves? team|withdrew|withdrawn|expelled|disqualified|excluded|folded|[–—-]?\d+(?: ?p(?:oin)?ts?)?)\)|[*†‡§#^+]+|\[[^\[\]]*\])\s*$")
_TABLE_TEMPLATE = re.compile(r"(?i)\b(?:tables?|standings?|classification|ranking|seasons?|league|liga|group|conference|division|round|stage|phase)\b")       # {{2024–25 Serie A table}}
_HALF = re.compile(r"(?i)\b(?:apertura|clausura|opening|closing|inicial|torneo final|metropolitano|(?:torneo|campeonato) nacional(?= \d)|(?:first|second|third|1st|2nd|3rd|i+|fall|autumn|spring|summer|winter)[ -](?:half|stage|phase|round|season|part|tournament)|half[ -]?(?:season|time)|(?:stage|round|phase) (?:one|two|[12]|i+))\b")
_FIRST = re.compile(r"(?i)\b(?:first|1st|i)[ -](?:stage|phase|round|part)\b|\b(?:stage|round|phase) (?:one|[1i])\b")
_NO_FINAL = re.compile(r"(?i)\battack|fair ?play|\bhome\b|\baway\b|by (?:round|week|matchday)|progress|projected|provisional|\baverages?\b|all-time|coefficient|promedio|descenso|\bform\b|head[- ]to[- ]head|youth|reserve|under-?\d|women|\bxg\b|calendar year|third[- ]placed|runners?[- ]up|europe|\bcups?\b|attendance|stadium")
_LAST_WORD = (re.compile(r"(?i)\b(?:final|full|overall|combined|season|whole)\b.*\b(?:table|standings?|classification|ranking)|^overall$"), re.compile(r"(?i)^(?:league |the )*(?:tables?|standings?|classification|ranking)$"))
_NO_CLUB = re.compile(r"(?i)^(?:|-+|–|—|tbd|tba|tbc|bye|vacant|team|club|total|source|notes?|none|n/a|\d+\.?)$|^(?:source|rules|updated|note)\b")


def _club(value):
    """(article title or None, shown name) of the club in a cell; flags and the letters behind a name ("(C)", "(R)") go."""
    shown = plain(value)
    for title, label in links(value):
        if label.strip() and not re.match(r"(?i)^(?:file|image|category|flag)\b|^\d{4}", title):
            return title, _bare(label) or _bare(shown)
    return None, _bare(shown)


def _bare(name):
    last = None
    while last != name:
        last, name = name, _MARKS.sub("", name).strip(" \n\t'\"|")
    return name


def _module(d):
    """The clubs of one {{#invoke:sports table}}: in the order of the table, with their places."""
    if d.get("teamorder"):
        codes = [c.strip() for c in re.split(r"[,;\n]", d["teamorder"]) if c.strip()]
    else:
        codes = [plain(d[k]) for k in sorted((k for k in d if re.fullmatch(r"team\d+", k) and d[k]), key=lambda k: int(k[4:]))]
    out = []
    for i, c in enumerate(codes, 1):
        k = re.sub(r"[\s_\-]+", "", c).lower()
        title, name = _club(d.get("name" + k) or c)
        if not _NO_CLUB.match(name):
            out.append([title, name, integer(d.get("pos" + k) or "") or i])
    return out


def _columns(head):
    """(column of the clubs, column of the grounds, what kind of table) or None."""
    words = [plain(c).strip() for c in head]
    team = next((i for i, w in enumerate(words) if _TEAM_COL.match(w)), None)
    if team is None or team > 3 or any(_OTHER_TABLE.search(w) for i, w in enumerate(words) if i != team):
        return None
    rest = [w for i, w in enumerate(words) if i != team]
    ground = next((i for i, w in enumerate(words) if i != team and re.search(r"(?i)stadium|ground|venue|arena", w) and not re.search(r"(?i)capacity|seats", w)), None)
    if sum(bool(_PLAYED.match(w)) for w in rest) >= 2:
        return team, None, "table"
    return (team, ground, "list") if any(_AT_HOME.search(w) for w in rest) else None


def read_standings(text):
    """Every table or list of clubs of a league season's page:
    [{"at": [headings], "box": what the nearest box calls the league, "kind": table | grid | list, "doubt": 0–2, "clubs": [[title, name, place, ground title]]}]"""
    x = strip_noise(text)
    heads = _headings(x)
    boxes = [(start, (links(d.get("competition") or "") or [[None, plain(d.get("competition") or "")[:80] or None]])[0]) for _, d, start, _ in find_templates(x, SEASON_BOX)]
    out = []

    def add(pos, kind, clubs, **more):
        at = list(_at(heads, pos))
        seen, rows = set(), []
        for c in clubs:
            k = c[0] or c[1].lower()
            if k not in seen and len(c[1]) <= 60:
                seen.add(k)
                rows.append(c + [None] * (4 - len(c)))
        if 3 <= len(rows) <= 200 or more.get("template"):
            named = {fold(h): i for i, h in enumerate(at)}        # two boxes at the top of the page: the one that bears the name of this section
            own = max((b for _, b in boxes), key=lambda b: max((named.get(fold(x or ""), -1) for x in b), default=-1), default=None)
            if not own or not any(fold(x or "") in named for x in own):
                own = next((b for p, b in reversed(boxes) if p < pos), boxes[0][1] if boxes else None)
            box, said = own, " / ".join(at)
            out.append({"at": at, "box": list(box) if box else None, "kind": kind, "doubt": 2 if _OTHER_CLUBS.search(at[-1] if at and kind == "list" else said) else 1 if _ASIDE.search(said) else 0, "clubs": rows, "pos": pos, **more})

    for rx, kind in ((r"#invoke:\s*sports[ _]table", "table"), (r"#invoke:\s*sports[ _]results", "grid")):
        for _, d, start, _ in find_templates(x, rx):
            now = (d.get("update") or "").strip().lower()
            add(start, kind, _module(d), **({"complete": now.startswith("complete")} if now and kind == "table" else {}))
    for m in re.finditer(r"\{\{\s*([^{}|\n#:<>]{4,90}?)\s*(?=\||\}\})", x):
        name = re.sub(r"[\s_]+", " ", m.group(1))
        if re.search(r"\d{4}", name) and _TABLE_TEMPLATE.search(name):
            add(m.start(), "table", [], template=name[:1].upper() + name[1:])        # a table with a page of its own: build.py puts it in
    for start, _, source in find_tables(x):
        rows = grid(source)
        for n, head in enumerate(rows[:3]):
            if (cols := _columns(head)) and (sum(bool(c.header) for c in head) * 2 >= len(head) or n == 0):
                team, ground, kind = cols
                clubs = []
                for r in rows[n + 1:]:
                    if len(r) <= team or sum(bool(plain(c).strip()) for c in r) < 2 or len({str(c) for c in r}) == 1:
                        continue
                    title, name = _club(r[team])
                    if not _NO_CLUB.match(name):
                        g = links(r[ground])[:1] if ground is not None and len(r) > ground else None
                        place = integer(r[0]) if kind == "table" and team > 0 else None
                        clubs.append([title, name, place, g[0][0] if g else None])
                add(start, kind, clubs)
                break
    if not any(r["kind"] in ("table", "list") and not r["doubt"] and r["clubs"] for r in out):
        out += _bullets(x, heads, add) or []
    return out


def _bullets(x, heads, add):
    """"==Participants==" with one club on each line."""
    for i, (pos, path) in enumerate(heads):
        if not path or not _LISTS.match(path[-1]):
            continue
        stop = heads[i + 1][0] if i + 1 < len(heads) else len(x)
        clubs = []
        for line in re.findall(r"(?m)^[*#:]+\s*(.+)$", x[pos:stop]):
            L = links(line)
            if len(L) <= 2:
                title, name = _club(line)
                name = re.split(r" [–—-] |, | \(|: ", name)[0].strip()
                if name and not _NO_CLUB.match(name) and len(name) <= 40:
                    clubs.append([title, name, None])
        add(pos + 1, "list", clubs)


def read_table_page(p):
    """The league table that stands in a template of its own ("Template:2024–25 Serie A table"), or None."""
    if re.search(r"/(?:doc|sandbox|testcases)$", p["t"]) or not re.search(r"(?i)#invoke:\s*sports[ _]table", p["x"]) and not ("{|" in p["x"] and _TABLE_TEMPLATE.search(p["t"])):
        return None
    return [t for t in read_standings(p["x"]) if t["kind"] == "table" and t["clubs"]] or None


_DIVISIONS = [re.compile(r"(?i)\b(?:first division|division (?:one|1|i))\b"), re.compile(r"(?i)\b(?:second division|division (?:two|2|ii))\b")]


def _division(t):
    """1 for a table under the heading "Division One", 2 under "Second Division", else 0."""
    return next((i for i, rx in enumerate(_DIVISIONS, 1) if rx.search(" / ".join(filter(None, t["at"])))), 0)


def final_places(tables, groups, everyone, running=False):
    """{club: place} at the end of the season. tables: those of this league, in the order of the page; groups: others on the page that hold some of the clubs, such as "Championship round"; their clubs are [key, place].
    everyone: all clubs of the league. Nothing when no table holds nearly all of them (two conferences) or when a year has two champions (Apertura and Clausura). A season that splits after a "First stage"
    ends with the groups. running: the season may not be over, so the table has to say that it is complete."""
    heading = lambda t: (t["at"] or [""])[-1]
    full = [t for t in tables if len(t["clubs"]) > 3 and len({k for k, _ in t["clubs"]} & everyone) * 5 >= len(everyone) * 4 and not _NO_FINAL.search(heading(t))]
    main = min(full, key=lambda t: next((i for i, rx in enumerate(_LAST_WORD) if rx.search(heading(t))), 2), default=None)
    if not full and {*map(_division, tables)} == {1, 2} and len(first := [t for t in tables if _division(t) == 1]) == 1:
        main, full = first[0], first                  # the Southern League had a Division One and, below it, a Division Two for second teams
    halves, split = [" / ".join(t["at"]) for t in full if _HALF.search(" / ".join(t["at"]))], False
    if halves:
        if len(halves) > 1 or not _FIRST.search(halves[0]) or len(full) > 1 and not _LAST_WORD[0].search(heading(main)):
            return {}
        split = len(full) == 1
    if not main or running and not main.get("complete"):
        return {}
    place, moved = {k: n for k, n in main["clubs"] if k and n}, set()
    for t in groups:                                  # the six best play on for the title: whatever they were before, they end as first to sixth
        mine = [k for k, _ in t["clubs"]]
        before = sorted(place.get(k, 0) for k in mine)
        if 2 < len(mine) < len(place) and all(n for _, n in t["clubs"]) and before == list(range(before[0], before[0] + len(mine))) and before[0] and (t.get("complete") or not running) and not _NO_FINAL.search(heading(t)):
            place.update({k: before[0] + i for i, k in enumerate(mine)})
            moved |= set(mine)
    return place if not split or len(moved) * 5 >= len(place) * 4 else {}
