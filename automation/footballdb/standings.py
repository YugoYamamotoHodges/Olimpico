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

    def add(pos, kind, clubs):
        at = list(_at(heads, pos))
        seen, rows = set(), []
        for c in clubs:
            k = c[0] or c[1].lower()
            if k not in seen and len(c[1]) <= 60:
                seen.add(k)
                rows.append(c + [None] * (4 - len(c)))
        if 3 <= len(rows) <= 200:
            named = {fold(h): i for i, h in enumerate(at)}        # two boxes at the top of the page: the one that bears the name of this section
            own = max((b for _, b in boxes), key=lambda b: max((named.get(fold(x or ""), -1) for x in b), default=-1), default=None)
            if not own or not any(fold(x or "") in named for x in own):
                own = next((b for p, b in reversed(boxes) if p < pos), boxes[0][1] if boxes else None)
            box, said = own, " / ".join(at)
            out.append({"at": at, "box": list(box) if box else None, "kind": kind, "doubt": 2 if _OTHER_CLUBS.search(at[-1] if at and kind == "list" else said) else 1 if _ASIDE.search(said) else 0, "clubs": rows})

    for rx, kind in ((r"#invoke:\s*sports[ _]table", "table"), (r"#invoke:\s*sports[ _]results", "grid")):
        for _, d, start, _ in find_templates(x, rx):
            add(start, kind, _module(d))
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
    if not any(r["kind"] in ("table", "list") and not r["doubt"] for r in out):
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

