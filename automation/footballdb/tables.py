"""Reading Wikipedia tables: a player's season-by-season career table, a manager's record table and squad tables.

grid() turns any wikitable into rows of cells with rowspan/colspan filled in; the readers below find their columns by heading,
so they don't depend on the column order.
"""
import re

from wikitext import find_templates, integer, links, plain, strip_noise, years, date

_SPECIAL = re.compile(r"\{\{|\}\}|\[\[|\]\]|\|")
_ATTR = re.compile(r"""\b(rowspan|colspan)\s*=\s*["']?\s*(\d+)""", re.I)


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
    out, pos = [], 0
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
    """A cell's source text; header=True for '!' cells, own=True only in the grid square where the cell starts."""
    header = False
    own = True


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
_LEAGUE = re.compile(r"^(?:league|national league|domestic league|championship|regular season|division|league\b.*|campionato|liga)$", re.I)
_TOTAL = re.compile(r"^(?:career |overall |combined |all )?(?:total|totals|overall|all competitions)", re.I)


def career_table(text):
    """Season rows from the 'Career statistics' table: [{team, name, loan, season, start, division, league_apps, league_goals,
    league_assists, apps, goals, assists}]. Subtotal rows are returned separately so they can be checked against the seasons."""
    x = strip_noise(text)
    best = ([], [])
    for start, end, src in find_tables(x):
        if "span" not in src and "eason" not in src:
            continue
        rows = grid(src)
        n, cols = headings(rows)
        if not n or len(rows) <= n:
            continue
        low = [[t.lower().strip(" .*") for t in c] for c in cols]
        has = lambda rx, skip=(): next((j for j, c in enumerate(low) if j not in skip and any(re.fullmatch(rx, t) for t in c)), None)
        club = has(r"clubs?|teams?|club/team|club name|team name")
        season = has(r"seasons?|years?|season/year")
        if club is None or season is None or club == season or any("national team" in t for c in low[:3] for t in c):
            continue
        if any(re.fullmatch(r"from|to|record|win ?%|win percentage|w|d|l", t) for c in low for t in c):
            continue
        if any(re.fullmatch(r"pim|fgm|fga|\+/[-–−]|[pr]pg|tds?", t) for c in low for t in c):       # ice hockey, American football, basketball
            continue
        kinds, tops = {}, {}
        for j, c in enumerate(cols):
            if j in (club, season):
                continue
            k = next(((name, t) for t in c for name, rx in (("apps", _APPS), ("goals", _GOALS), ("assists", _AST)) if rx.match(t.strip()) and not (name == "assists" and len(c) == 1)), None)
            if k:
                kinds[j], tops[j] = k[0], next((t for t in c if t != k[1]), "")
        div = has(r"divisions?|level|tier|league|competition|league name|league division|league level", (club, season, *kinds))
        groups = {}
        for j, k in kinds.items():
            groups.setdefault(tops[j].strip(), {}).setdefault(k, j)
        league = next((g for t, g in groups.items() if _LEAGUE.match(t)), None) or groups.get("")
        total = next((g for t, g in groups.items() if _TOTAL.match(t)), None)
        if not league and not total:
            continue
        if not league and groups:                     # headings such as 'Premier League' name the league itself
            first = next(iter(groups.values()))
            league = first if first is not total else None
        out, subs = [], []
        cups = [g["apps"] for g in groups.values() if g is not league and g is not total and "apps" in g]
        for r in rows[n:]:
            if len(r) <= max(club, season):
                continue
            get = lambda g, k: integer(r[g[k]]) if g and k in g and g[k] < len(r) else None
            vals = {"league_apps": get(league, "apps"), "league_goals": get(league, "goals"), "league_assists": get(league, "assists"),
                    "apps": get(total, "apps"), "goals": get(total, "goals"), "assists": get(total, "assists")}
            if vals["apps"] and vals["apps"] == vals["league_apps"] and not any(plain(r[j]).strip(" ?") for j in cups if j < len(r)):
                vals.update(apps=None, goals=None, assists=None)       # the cup columns are blank: whoever wrote the table knew only the league, and its "total" is no total
            label, sea = plain(r[club]), plain(r[season])
            L = links(r[club])
            if re.match(r"(?i)(career|grand|overall|combined|senior|club)?\s*total", sea) or re.match(r"(?i)(career|grand|overall|combined|senior|club)?\s*total", label):
                if not re.match(r"(?i)(career|grand|overall|combined|senior|club)?\s*total", label):
                    subs.append({"team": L[0][0] if L else None, "name": re.sub(r"\s*\(.*?\)\s*$", "", label), **vals})
                continue
            y, lab = season_of(r[season])
            if not y or not label:
                continue
            out.append({"team": L[0][0] if L else None, "name": re.sub(r"\s*\((?:[^()]*)\)\s*$", "", label), "loan": bool(re.search(r"\bloan\b", label, re.I)), "season": lab, "start": y,
                        "division": plain(r[div])[:60] if div is not None and div < len(r) and not re.fullmatch(r"[\s—–\-]*", plain(r[div])) else None,
                        "division_page": (links(r[div]) or [[None]])[0][0] if div is not None and div < len(r) else None,
                        "season_page": (links(r[season]) or [[None]])[0][0], **vals})
        for group in (out, subs):                     # later mentions of a club are often not linked again
            for r in group:
                if not r["team"]:
                    r["team"] = next((q["team"] for q in out if q["team"] and q["name"] == r["name"]), None)
        if len(out) > len(best[0]):
            best = (out, subs)
    return best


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
