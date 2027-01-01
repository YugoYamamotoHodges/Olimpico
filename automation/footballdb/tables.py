"""Reading Wikipedia tables: a player's season-by-season career table, a manager's record table and squad tables.

grid() turns any wikitable into rows of cells with rowspan/colspan filled in; the readers below find their columns by heading,
so they don't depend on the column order.
"""
import re

from wikitext import find_templates, integer, links, plain, strip_noise, date

_SPECIAL = re.compile(r"\{\{|\}\}|\[\[|\]\]|\|")
_ATTR = re.compile(r"""(?:^|[\s"'])(rowspan|colspan)\s*=\s*["']?\s*(\d+)""", re.I)


def _mask(text):
    """Hide the pipes inside links and templates so that only real cell separators are left."""
    out, depth, last = [], 0, 0
    for m in _SPECIAL.finditer(text):
        tok = m.group()
        if tok in ("{{", "[["):
            depth += 1
        elif tok in ("}}", "]]"):
            depth = max(0, depth - 1)
        elif depth:
            out.append(text[last:m.start()] + "\x01")
            last = m.end()
    out.append(text[last:])
    return "".join(out)


def find_tables(text):
    """[(start, end, source)] of the outermost {| … |} tables."""
    out = []
    rx = re.compile(r"^[ \t:*]*(\{\||\|\})(?!\})", re.M)
    depth, start = 0, 0
    for m in rx.finditer(text):
        if m.group(1) == "{|":
            if depth == 0:
                start = m.start()
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                out.append((start, m.end(), text[start:m.end()]))
    if depth and len(text) - start < 60000:           # the closing |} is missing: stop at the next heading
        stop = re.search(r"^==", text[start:], re.M)
        out.append((start, start + (stop.start() if stop else len(text) - start), text[start:start + (stop.start() if stop else len(text) - start)]))
    return out


class Cell(str):
    """A cell's source text; header=True for '!' cells, own=True only in the grid square where the cell starts, below=True in the rows under the one where it starts."""
    header = False
    own = True
    below = False


def _cell(src, header, own=True):
    c = Cell(src)
    c.header, c.own = header, own
    return c


def grid(table):
    """Rows of cells with spans repeated into every square they cover."""
    text = _mask(table)
    lines = text.split("\n")
    rows, cur = [], None
    for ln in lines[1:]:
        s = ln.strip()
        if s.startswith("|+") or s.startswith("|}"):
            if s.startswith("|}"):
                break
            cur = None
            continue
        if s.startswith("|-"):
            rows.append([])
            cur = None
            continue
        if s[:1] in "|!" and s:
            if not rows:
                rows.append([])
            head = s[0] == "!"
            body = s[1:]
            parts = re.split(r"\|\||!!" if head else r"\|\|", body)
            for p in parts:
                attr, bar, content = p.partition("|")
                if bar and not re.search(r"\{\{|\[\[", attr):
                    spans = {k.lower(): int(v) for k, v in _ATTR.findall(attr)}
                    val = content
                else:
                    spans, val = {}, p
                    if m := re.match(r"\s*((?:row|col)span\s*=\s*[\"']?\d+[\"']?\s*)+$", p, re.I):
                        spans, val = {k.lower(): int(v) for k, v in _ATTR.findall(m.group())}, ""
                rows[-1].append([val, head, spans.get("rowspan", 1), spans.get("colspan", 1)])
            cur = rows[-1][-1]
        elif cur is not None:
            cur[0] += "\n" + ln
    out, carry = [], {}
    for r in rows:
        if not r:
            continue
        line, col, src = [], 0, iter(r)
        cell = next(src, None)
        while cell is not None or any(c >= col for c in carry):
            if col in carry:
                c, left = carry[col]
                line.append(_cell(c, c.header, False))
                line[-1].below = True
                if left > 1:
                    carry[col] = (c, left - 1)
                else:
                    del carry[col]
                col += 1
                continue
            if cell is None:
                line.append(_cell("", False))
                col += 1
                continue
            val, head, rs, cs = cell
            val = val.replace("\x01", "|").strip()
            for i in range(min(cs, 60)):
                c = _cell(val, head, i == 0)
                line.append(c)
                if rs > 1:
                    carry[col] = (c, min(rs, 400) - 1)
                col += 1
            cell = next(src, None)
        out.append(line)
    return out


def headings(rows):
    """(number of heading rows, [combined heading per column]) — the rows at the top made only of '!' cells."""
    n = 0
    while n < len(rows) and n < 5 and rows[n] and all(c.header for c in rows[n] if c.strip() or c.header):
        n += 1
    if n == len(rows):                                # everything is a heading cell: the first row holding a year ends the heading
        n = next((i for i, r in enumerate(rows) if any(re.match(r"\s*\[*(?:1[89]|20)\d\d", plain(c)) for c in r)), 1)
    width = max((len(r) for r in rows), default=0)
    cols = []
    for j in range(width):
        seen = []
        for r in rows[:n]:
            t = plain(r[j]) if j < len(r) else ""
            if t and t not in seen:
                seen.append(t)
        cols.append(seen)
    return n, cols


SEASON = re.compile(r"\b(1[89]\d\d|20\d\d)(?:\s*[–\-/−]\s*(\d{4}|\d\d))?\b")


def season_of(text):
    """'2005–06' -> (2005, '2005–06'); '1999–2000' -> (1999, '1999–2000'); '2010' -> (2010, '2010')"""
    m = SEASON.search(plain(text))
    if not m:
        return None, None
    a, b = int(m.group(1)), m.group(2)
    if not b:
        return a, str(a)
    e = int(b) if len(b) == 4 else a // 100 * 100 + int(b)
    if e < a:
        e += 100
    if e - a != 1:                                    # '2005–2008' is a period, not a season
        return None, None
    return a, f"{a}–{str(e)[2:]}" if e % 100 else f"{a}–{e}"


_APPS = re.compile(r"^(?:apps?|appearances?|games|matches|gp|pld|played|caps|app\.|gms|mp)\b", re.I)
_GOALS = re.compile(r"^(?:goals?|gls?|scored|g)\b\.?", re.I)
_AST = re.compile(r"^(?:assists?|ast|a|asts)\b\.?$", re.I)
_LEAGUE = re.compile(r"^(?:league|national league|domestic league|championship|regular season|division|league\b.*|campionato|liga|first team)$", re.I)
_TOTAL = re.compile(r"^(?:career |overall |combined |all )?(?:total|totals|overall|all competitions)", re.I)
_FLAT = re.compile(r"^(.*\w)[\s*:]+((?:apps?|appearances?|games|matches|goals?|gls|assists?)\b[\s.\d]*)$", re.I)               # "League Apps", "FA Cup Goals", "Cup*Apps" in one cell
_NO_LEAGUE = re.compile(r"""\b(?:state|carioc\w+|paulist\w+|mineir\w+|ga[uú]ch\w+|pernambuc\w+|baian\w+|paranaense|catarinense|cearense|goian\w+|estadual|rio.{1,3}s[aã]o\ paulo     # a Brazilian state's own league
    |cup\d?|copa|coupe|coppa|cupa|pokal|ta[cç]a|trophy|shield|piala|play-?offs?|other|friendl\w+|competitive|tournament|qualif\w+|super\ ?c[uo]p\w*
    |continental|international|asia\d?|africa|europe|uefa|afc|caf|concacaf|conmebol|champions\ league|europa\ league|libertadores|sudamericana)\b|^campeonato$""", re.I | re.X)
_TIER = re.compile(r"\bs[ée]rie\ [a-d]\b|\b(?:super|premier|first|second|third|1st|2nd)\ (?:league|division)\b", re.I)
_INDOOR = re.compile(r"\b(?:indoor|futsal|arena\ soccer|MISL)\b|National\ Professional\ Soccer\ League\ \(1984", re.I)
_SUM = re.compile(r"(?i)(?:career|grand|overall|combined|senior|club)?\s*total")


def _sum(values):
    """None when nothing is known, otherwise the sum of what is."""
    values = [v for v in values if v is not None]
    return sum(values) if values else None


def _columns(cols, rows, n):
    """Where a career table keeps its club, season and division, and which columns hold the figures: (club, season, division, {column: kind}, {column: the heading above it}), or None."""
    low = [[t.lower().strip(" .*!") for t in c] for c in cols]
    has = lambda rx, skip=(): next((j for j, c in enumerate(low) if j not in skip and any(re.fullmatch(rx, t) for t in c)), None)
    if any(re.fullmatch(r"from|to|record|win ?%|win percentage|w|d|l", t) for c in low for t in c):
        return None
    if any(re.fullmatch(r"pim|fgm|fga|\+/[-–−]|[pr]pg|tds?", t) for c in low for t in c):       # ice hockey, American football, basketball
        return None
    club = has(r"clubs?|teams?|club/team|club name|team name")
    season = has(r"seasons?|years?|season/year")
    if club is None:
        club = has(r"(?!.*performance).*\bclub\b.*", (season,))
    if any("national team" in t for c in low[:3] for t in c):
        return None
    kinds, tops = {}, {}
    for j, c in enumerate(cols):
        if j in (club, season):
            continue
        for t in c:
            flat = _FLAT.match(t)
            top, word = (flat.group(1), flat.group(2)) if flat else (None, t.strip())
            k = next((name for name, rx in (("apps", _APPS), ("goals", _GOALS), ("assists", _AST)) if rx.match(word) and not (name == "assists" and len(c) == 1 and not flat)), None)
            if k:
                kinds[j], tops[j] = k, (top if flat else next((u for u in c if u != t), "")).strip()
                break
        if kinds.get(j) == "goals" and not tops[j] and kinds.get(j - 1) == "apps" and tops[j - 1]:        # "Cup Matches, Goals"
            tops[j] = tops[j - 1]
    div = has(r"divisions?|level|tier|league|league level|competition|league name|league division", (club, season, *kinds))
    dated = lambda j: sum(season_of(r[j])[0] is not None for r in rows[n:] if j is not None and j < len(r))
    words = [j for j in range(min(len(cols), 5)) if j not in kinds]
    if season is None or club is None:                # a column without a heading, or with another one: "Japan, Season, League", "Club, Club, League"
        if not any(_LEAGUE.match(t) or _TOTAL.match(t) for t in tops.values()) or club is None and season is None:
            return None
        if season is None:
            season = max((j for j in words if j != club), key=dated, default=None)
            if season is None or dated(season) * 2 < len(rows) - n:
                return None
            div = next((j for j in words if j not in (club, season)), None) if div == season else div
        else:
            club = next((j for j in words if j not in (season, div) and not low[j][1:] and not any(re.search(r"college|school|universit|class|conference", t) for t in low[j]) and sum(bool(links(r[j])) for r in rows[n:] if j < len(r)) >= 1
                         and sum(bool(re.search(r"[^\W\d]{2}", plain(r[j]))) for r in rows[n:] if j < len(r)) * 2 > len(rows) - n), None)
    if club is None or season is None or club == season:
        return None
    best = max(words, key=dated, default=season)
    if dated(season) * 3 < dated(best):               # the headings say "Season, Club" and the rows begin with the club (Sol Campbell)
        club, div, season = (season, div, best) if best == club else (club, season, best)
    return club, season, div, kinds, tops


def _spans(rows, n, club, season, kinds):
    """{(row, column): first row, or None} for the figures that stand in one cell for several rows. Rows of the same club and season share it (Apertura and Clausura with one total);
    over several seasons nobody can say how many belong to each, so there it is None."""
    out, key = {}, lambda i: (plain(rows[i][club]), season_of(rows[i][season])) if len(rows[i]) > max(club, season) else None
    for j in kinds:
        i = n
        while i < len(rows):
            end = i + 1
            while end < len(rows) and j < len(rows[end]) and rows[end][j].below:
                end += 1
            if end - i > 1 and integer(rows[i][j] if j < len(rows[i]) else ""):        # a nought is a nought for every one of them
                one = len({key(k) for k in range(i, end)}) == 1
                out.update({(k, j): i if one else None for k in range(i, end)})
            i = end
    return out


def career_tables(text):
    """Every table of seasons on the page: (rows, subtotals)."""
    for start, end, src in find_tables(strip_noise(text)):
        if "span" not in src and "eason" not in src and not ("Year" in src and re.search("Club|Team", src)):
            continue
        rows = grid(src)
        n, cols = headings(rows)
        if not n or len(rows) <= n or not (where := _columns(cols, rows, n)):
            continue
        club, season, div, kinds, tops = where
        groups = {}
        for j, k in kinds.items():
            groups.setdefault(tops[j], {}).setdefault(k, j)
        total = next((g for t, g in groups.items() if _TOTAL.match(t)), None)
        league = [g for t, g in groups.items() if _LEAGUE.match(t)][:1] or ([groups[""]] if "" in groups else [])
        if not league:                                # headings such as "Premier League" name the league itself; "State League, Brazilian Série A, Brazilian Série B" has two of them
            named = [(t, g) for t, g in groups.items() if g is not total and not _NO_LEAGUE.search(t)]
            league = [g for i, (t, g) in enumerate(named) if not i or _TIER.search(t) and _TIER.search(named[0][0])]
        if not league and not total:
            continue
        out, subs, above = [], [], None
        cups = [g["apps"] for g in groups.values() if g not in league and g is not total and "apps" in g]
        spans = _spans(rows, n, club, season, kinds)
        for i, r in enumerate(rows[n:], n):
            if len(r) <= max(club, season):
                continue
            num = lambda j: None if j is None or j >= len(r) or spans.get((i, j), i) != i else integer(r[j])
            vals = {"league_apps": _sum(num(g.get("apps")) for g in league), "league_goals": _sum(num(g.get("goals")) for g in league), "league_assists": _sum(num(g.get("assists")) for g in league),
                    "apps": num((total or {}).get("apps")), "goals": num((total or {}).get("goals")), "assists": num((total or {}).get("assists"))}
            if vals["apps"] and vals["apps"] == vals["league_apps"] and not any(plain(r[j]).strip(" ?") for j in cups if j < len(r)):
                vals.update(apps=None, goals=None, assists=None)       # the cup columns are blank: whoever wrote the table knew only the league, and its "total" is no total
            label, sea = plain(r[club]), plain(r[season])
            L = links(r[club])
            if _SUM.match(sea) or _SUM.match(label):
                if not _SUM.match(label):
                    subs.append({"team": L[0][0] if L else None, "name": re.sub(r"\s*\(.*?\)\s*$", "", label), **vals})
                continue
            when, what = (div, season) if div is not None and div < len(r) and not season_of(r[season])[0] and season_of(r[div])[0] else (season, div)       # this row has the two the other way round
            y, lab = season_of(r[when])
            level = plain(r[what]) if what is not None and what < len(r) else ""
            if not label and above and level in ("", above[2]) and any(v is not None for v in vals.values()):       # an empty cell: still the club of the row above
                label, L = above[:2]
            if not y or not label or label in (sea, level) and not (r[club].own and r[season].own):       # one note across all columns: "no league championship was held"
                continue
            above = label, L, level
            page = (links(r[what]) or [[None]])[0][0] if what is not None and what < len(r) else None
            if _SUM.match(level) or _INDOOR.search(f"{level} {page}"):
                continue
            if out and any(j in kinds and spans.get((i, j), i) not in (i, None) for j in range(len(r))):        # shares a figure with the row above: one season in two halves
                for k, v in vals.items():
                    out[-1][k] = _sum((out[-1][k], v))
                continue
            out.append({"team": L[0][0] if L else None, "name": re.sub(r"\s*\((?:[^()]*)\)\s*$", "", label), "loan": bool(re.search(r"\bloan\b", label, re.I)), "season": lab, "start": y,
                        "division": level[:60] if not re.fullmatch(r"[\s—–\-]*", level) else None,
                        "division_page": page, "season_page": (links(r[when]) or [[None]])[0][0], **vals})
        for group in (out, subs):                     # later mentions of a club are often not linked again
            for r in group:
                if not r["team"]:
                    r["team"] = next((q["team"] for q in out if q["team"] and q["name"] == r["name"]), None)
        yield out, subs


def career_table(text, clubs=()):
    """Season rows from the 'Career statistics' table: [{team, name, loan, season, start, division, league_apps, league_goals,
    league_assists, apps, goals, assists}]. Subtotal rows are returned separately so they can be checked against the seasons.
    clubs: those of his career box. Seasons there that only a second table has are added (Pelé's years in New York); its other rows may be about cricket or the university."""
    found, nation = [], ([], [])
    for out, subs in career_tables(text):
        if sum(bool(re.search(r"(?i)\bnational\b.*\bteam", r["team"] or "")) for r in out) * 2 > len(out):       # the years with his country are a table of their own, often a longer one
            nation = max(nation, (out, subs), key=lambda t: len(t[0]))
        else:
            found.append((out, subs))
    best = max(found, key=lambda t: len(t[0]), default=([], []))
    key = lambda r: r["team"] or r["name"]
    for out, subs in found:
        if out is not best[0]:
            have, summed = {(key(r), r["start"]) for r in best[0]}, {key(r) for r in best[1]}
            best[0].extend(r for r in out if key(r) in clubs and (key(r), r["start"]) not in have)
            best[1].extend(r for r in subs if key(r) in clubs and key(r) not in summed)
    for r in best[0]:
        if clubs and key(r) not in clubs and r["name"] not in clubs and (r["division_page"] in clubs or r["division"] in clubs):       # "Pro League, Sepahan" under the headings "Club, Division"
            r.update(team=r["division_page"], name=r["division"], division=r["name"], division_page=r["team"])
    for r in nation[0] + nation[1]:                    # "Competitive, Friendly, Total": all of them are caps
        if r["apps"] is not None:
            r.update(league_apps=r["apps"], league_goals=r["goals"])
    return best[0] + nation[0], best[1] + nation[1]


def international_table(text):
    """Caps and goals by calendar year: [{team, name, year, apps, goals}] from 'Appearances and goals by national team and year'."""
    x = strip_noise(text)
    for start, end, src in find_tables(x):
        if "ear" not in src or not re.search(r"national|\{\{\s*fb|\bApps|\bCaps", src):
            continue
        rows = grid(src)
        n, cols = headings(rows)
        low = [[t.lower().strip(" .*") for t in c] for c in cols]
        year = next((j for j, c in enumerate(low) if any(re.fullmatch(r"years?", t) for t in c)), None)
        apps = next((j for j, c in enumerate(low) if j != year and any(re.fullmatch(r"apps?|caps?|appearances|games|matches|total apps", t) for t in c)), None)
        goals = next((j for j, c in enumerate(low) if j not in (year, apps) and any(re.fullmatch(r"goals?|gls", t) for t in c)), None)
        if not n or year is None or apps is None or len(cols) > 9:
            continue
        if any(re.fullmatch(r"clubs?|season|league|division", t) for c in low for t in c):
            continue
        team = next((j for j, c in enumerate(low) if j not in (year, apps, goals) and any(re.search(r"national team|team|country|nation", t) for t in c)), None)
        head = next(((t, lab) for r in rows[:n] for c in r for t, lab in links(c) if re.search(r"national.*team", t)), None)
        multi = len({plain(c) for r in rows[:n] for c in r if re.fullmatch(r"(?i)apps?|caps?", plain(c))}) and sum(any(re.fullmatch(r"apps?|caps?", t) for t in c) for c in low) > 1
        if multi:                                     # split into friendlies, qualifiers …: the total is the last pair
            pairs = [j for j, c in enumerate(low) if any(re.fullmatch(r"apps?|caps?|appearances", t) for t in c)]
            tot = [j for j in pairs if any(re.match(r"total", t) for t in low[j])]
            if not tot:
                continue
            apps = tot[-1]
            goals = apps + 1 if apps + 1 < len(cols) else None
        out = []
        for r in rows[n:]:
            y = season_of(r[year])[0] if year < len(r) else None
            a = integer(r[apps]) if apps < len(r) else None
            if not y or a is None or re.search(r"(?i)total", plain(r[year])):
                continue
            t = links(r[team])[:1] if team is not None and team < len(r) else []
            t = t[0] if t else head
            out.append({"team": t[0] if t else None, "name": t[1] if t else (plain(r[team]) if team is not None and team < len(r) else None), "year": y, "apps": a, "goals": integer(r[goals]) if goals is not None and goals < len(r) else None})
        if out and all(1870 < r["year"] < 2100 and r["apps"] <= 40 for r in out):
            return out
    return []


# ---------- managers ----------
def manager_table(text):
    """Rows of 'Managerial statistics': [{team, name, from, to, open, played, won, drawn, lost}]"""
    x = strip_noise(text)
    out = []
    for start, end, src in find_tables(x):
        if not re.search(r"\bWDL|WDLtot|Win\s*%|win percentage|Won", src):
            continue
        rows = grid(src)
        n, cols = headings(rows)
        if not n:
            continue
        low = [" ".join(c).lower() for c in cols]
        team = next((j for j, c in enumerate(low) if re.match(r"(?:team|club|side)\b", c)), None)
        fr = next((j for j, c in enumerate(low) if re.match(r"from\b|start|appointed", c)), None)
        to = next((j for j, c in enumerate(low) if re.match(r"to\b|until|end\b|departed|left", c)), None)
        if team is None or fr is None or to is None:
            continue
        for r in rows[n:]:
            if len(r) <= max(team, fr, to):
                continue
            label = plain(r[team])
            if not label or re.match(r"(?i)(career\s+)?total", label):
                continue
            L = links(r[team])
            f, fp = date(r[fr])
            t, tp = date(r[to])
            if not f:
                continue
            row = {"team": L[0][0] if L else None, "name": re.sub(r"\s*\([^()]*\)\s*$", "", label), "note": " ".join(re.findall(r"\(([^()]*)\)", label))[:60] or None,
                   "from": f, "from_precision": fp, "to": t, "to_precision": tp, "open": bool(re.search(r"present|current", plain(r[to]), re.I))}
            w = next((d for c in r for nm, d, _, _ in find_templates(c, r"WDLtot|WDL")), None)
            if w:
                v = [integer(w.get(str(i), "")) for i in range(1, 5)]
                row.update(zip(("played", "won", "drawn", "lost"), v))
            else:
                for k, rx in (("played", r"(?:record )?(?:g|m|p|pld|played|games|matches|gp)$"), ("won", r"(?:record )?(?:w|won|wins)$"), ("drawn", r"(?:record )?(?:d|drawn|draws)$"), ("lost", r"(?:record )?(?:l|lost|losses)$")):
                    j = next((j for j, c in enumerate(low) if re.fullmatch(rx, c)), None)
                    if j is not None and j < len(r):
                        row[k] = integer(r[j])
            out.append(row)
    return out
