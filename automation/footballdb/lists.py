"""List pages and navigation boxes: 'List of Arsenal F.C. players', 'List of Chelsea F.C. managers', 'AC Milan managers',
'Spain squad 2010 FIFA World Cup'. They are second opinions on who played for or managed a team."""
import re

from squads import _person, template_rows
from tables import _TOTAL, find_tables, grid, headings
from wikitext import date, find_templates, integer, links, plain, spans, strip_noise, title_of, years

LIST_PLAYERS = re.compile(r"^List of (.+?) (?:men's )?(?:players|footballers|soccer players|international footballers|international players|internationals|captains|club captains)(?: \(.*\))?$")
CLUB_RECORDS = re.compile(r"^(?:List of )?(.+?) records(?: and statistics)?$")
LIST_MANAGERS = re.compile(r"^List of (.+?) (?:managers|head coaches|coaches|managers and head coaches|coaches and managers|managers and coaches)$")
_PLAYER_COL = re.compile(r"^(?:names?|players?|player name|footballer|full name)$", re.I)
_APPS_COL = re.compile(r"^(?:total |league |number of |overall |all )?(?:apps?|appearances?|games(?: played)?|matches|caps?|played|gp|mp|apps\.?)\b", re.I)
_GOALS_COL = re.compile(r"^(?:total |league |number of |overall |all |international )?(?:goals?|gls)\b(?!.*conceded)", re.I)
_YEARS_COL = re.compile(r"^(?:club |playing |international |.* )?(?:careers?|years?.*|periods?|tenures?|spells?|seasons?|dates?|span|playing era|from.*to|active)$", re.I)
_NOT_SENIOR = re.compile(r"women|ladies|w\.?f\.?c|under[- ]\d\d|youth|academy|reserves|futsal|rugby|cricket|hockey|basketball|gridiron|american football|australian|aussie|baseball|afl\b|vfl\b|nfl\b", re.I)

_HEADING = re.compile(r"^(={2,5})\s*(.+?)\s*\1\s*$", re.M)
_NO_PLAYERS = re.compile(r"(?i)\bwomen|never played|did not play|yet to (?:play|make)|youth international|\breserves?\b|academy")
_NO_MANAGERS = re.compile(r"(?i)\bwomen|assistant|support staff|current (?:coaching )?staff|chairm[ae]n|\bdirectors?\b|president|captains?\b")
_STAND_IN = re.compile(r"(?i)caretaker|interim|\bacting\b")


def _section(x, pos):
    """The headings above a table: 'Managers > Caretaker managers'."""
    path = {}
    for m in _HEADING.finditer(x, 0, pos):
        path = {k: v for k, v in path.items() if k < len(m.group(1))}
        path[len(m.group(1))] = plain(m.group(2)).strip()
    return " > ".join(path[k] for k in sorted(path))


def read_player_list(page):
    """[{title, name, years: (start, end), apps, goals}] for one team's list page. apps can be league only or all matches, so it's a check, not a fact."""
    m = LIST_PLAYERS.match(page["t"])
    if not m or _NOT_SENIOR.search(page["t"]):
        return None
    x = strip_noise(page["x"])
    out = []
    for at, _, src in find_tables(x):
        g = grid(src)
        n, cols = headings(g)
        if not n or len(g) - n < 3 or _NO_PLAYERS.search(_section(x, at)):
            continue
        flat = [[t.strip(" *†‡.[]0123456789") for t in c] for c in cols]
        name = next((j for j, c in enumerate(flat) if any(_PLAYER_COL.match(t) for t in c)), None)
        if name is None:
            continue
        apps = [j for j, c in enumerate(flat) if any(_APPS_COL.match(t) for t in c)]
        goals = [j for j, c in enumerate(flat) if any(_GOALS_COL.match(t) for t in c)]
        tot = [j for j in apps if any(_TOTAL.match(t) or t.lower().startswith("total") for t in flat[j])]
        a = (tot or apps[-1:] or [None])[0]
        tg = [j for j in goals if any(_TOTAL.match(t) or t.lower().startswith("total") for t in flat[j])]
        b = (tg or [j for j in goals if a is not None and j > a] or goals or [None])[0]
        yc = [j for j, c in enumerate(flat) if j not in (name, a, b) and any(_YEARS_COL.match(t) for t in c)]
        fr = next((j for j, c in enumerate(flat) if any(re.fullmatch(r"(?i)from|start|joined|debut(?: year)?|first (?:season|cap|match)", t) for t in c)), None)
        to = next((j for j, c in enumerate(flat) if any(re.fullmatch(r"(?i)to|until|end|left|last (?:season|cap|match)", t) for t in c)), None)
        if a is None and not yc and fr is None:
            continue
        for r in g[n:]:
            if name >= len(r) or not r[name].own:
                continue
            title, shown = _person(r[name])
            if not shown or len(shown) < 2 or re.fullmatch(r"[\W\d_]+", shown):
                continue
            s = e = None
            if yc and yc[0] < len(r):
                s, e, _ = years(r[yc[0]])
            elif fr is not None and fr < len(r):
                s = years(r[fr])[0]
                e = years(r[to])[1] if to is not None and to < len(r) else None
            out.append({"title": title, "name": shown, "start": s, "end": e, "apps": integer(r[a]) if a is not None and a < len(r) else None, "goals": integer(r[b]) if b is not None and b < len(r) else None})
    if not out:                                       # plain bulleted lists: only the names
        for ln in x.split("\n"):
            if ln.startswith("*") and (L := links(ln)):
                title, shown = _person(ln)
                if title:
                    s, e, _ = years(" ".join(re.findall(r"\(([^()]*)\)", plain(ln))))
                    out.append({"title": title, "name": shown, "start": s, "end": e, "apps": None, "goals": None})
    return {"team": m.group(1), "rows": out} if out else None


def read_club_records(page):
    """The tables of players on "List of FC Porto records and statistics" ("Most appearances", "Top scorers"): every column of figures, without saying what it counts.
    The headings are of all kinds ("Total", "League", "408 (17)"), so totals.py finds that out from players it knows."""
    m = CLUB_RECORDS.match(page["t"])
    if not m or _NOT_SENIOR.search(page["t"]):
        return None
    x = strip_noise(page["x"])
    out = []
    for at, _, src in find_tables(x):
        g = grid(src)
        n, cols = headings(g)
        flat = [[t.strip(" *†‡.[]0123456789") for t in c] for c in cols]
        name = next((j for j, c in enumerate(flat) if any(_PLAYER_COL.match(t) for t in c)), None)
        if not n or name is None or _NO_PLAYERS.search(_section(x, at)):
            continue
        yc = next((j for j, c in enumerate(flat) if j != name and any(_YEARS_COL.match(t) for t in c)), None)
        rows = []
        for r in g[n:]:
            title = _person(r[name])[0] if name < len(r) and r[name].own else None
            if not title:
                continue
            s, e, _ = years(r[yc]) if yc is not None and yc < len(r) else (None, None, None)
            figures = {}
            for j, c in enumerate(r):
                if j not in (name, yc) and c.own and (v := re.fullmatch(r"\W*(\d{1,4})(?:\s*\((\d{1,4})\))?\W*", plain(c).replace(",", ""))):
                    figures[str(j)] = int(v[1])
                    if v[2]:
                        figures[f"{j}b"] = int(v[2])
            if figures:
                rows.append({"title": title, "start": s, "end": e, "figures": figures})
        if len(rows) >= 4:
            out.append({"section": _section(x, at), "heads": [" / ".join(c) for c in cols], "rows": rows})
    return {"team": m.group(1), "tables": out} if out else None


def read_caps_list(page):
    """The men with 100 caps or more, by FIFA's count: often newer than their own pages."""
    if page["t"] != "List of men's footballers with 100 or more international caps":
        return None
    for _, _, src in find_tables(strip_noise(page["x"])):
        g = grid(src)
        n, cols = headings(g)
        flat = [" ".join(c).strip().lower() for c in cols]
        if n and "player" in flat and "caps" in flat and len(g) > 100:
            p, c = flat.index("player"), flat.index("caps")
            rows = [{"title": t, "caps": v} for r in g[n:] if len(r) > max(p, c) and (t := _person(r[p])[0]) and (v := integer(r[c])) and v >= 100]
            return {"rows": rows} if rows else None
    return None


_CLUB_FIGURES = re.compile(r"\[\[([^\[\]|]+)(?:\|[^\[\]]*)?\]\]['}\s]*\((\d+)/(\d+)\)")


def read_scorer_list(page):
    """All-time scorers of a league that give each club: "Lazio (143/227)" on "List of Serie A players with 100 or more goals" is 143 goals in 227 matches."""
    if not re.search(r"scorers|100 or more goals", page["t"]) or _NOT_SENIOR.search(page["t"]) or re.search(r"(?i)\bcup\b|champions|uefa|libertadores|copa|\bcaf\b|\bafc\b|internation|by country", page["t"]):
        return None
    out = []
    for _, _, src in find_tables(strip_noise(page["x"])):
        g = grid(src)
        n, cols = headings(g)
        heads = [" ".join(c) for c in cols]
        name = next((j for j, c in enumerate(cols) if any(_PLAYER_COL.match(t.strip()) for t in c)), None)
        if name is None or not any("goals/apps" in h.lower() for h in heads):
            continue
        for r in g[n:]:
            title = _person(r[name])[0] if name < len(r) else None
            clubs = [(title_of(m[1]), int(m[2]), int(m[3])) for c in r for m in _CLUB_FIGURES.finditer(c)]
            if title and clubs:
                out.append({"title": title, "clubs": clubs})
    return {"rows": out} if out else None


def read_manager_list(page):
    m = LIST_MANAGERS.match(page["t"])
    if not m or _NOT_SENIOR.search(page["t"]):
        return None
    x = strip_noise(page["x"])
    out = []
    for at, _, src in find_tables(x):
        g = grid(src)
        n, cols = headings(g)
        where = _section(x, at)
        if not n or len(g) - n < 2 or _NO_MANAGERS.search(where):
            continue
        stand_in = bool(_STAND_IN.search(where.split(" > ")[-1]))
        flat = [[t.strip(" *†‡.[]") for t in c] for c in cols]
        name = next((j for j, c in enumerate(flat) if any(re.fullmatch(r"(?i)name|managers?|head coach(?:es)?|coach(?:es)?|manager name", t) for t in c)), None)
        fr = next((j for j, c in enumerate(flat) if any(re.fullmatch(r"(?i)from|start(?: date)?|appointed|began|date from", t) for t in c)), None)
        to = next((j for j, c in enumerate(flat) if any(re.fullmatch(r"(?i)to|until|end(?: date)?|departed|left|ended|date to", t) for t in c)), None)
        yc = next((j for j, c in enumerate(flat) if any(re.fullmatch(r"(?i)years?|tenure|period|seasons?|dates?|managerial career|career|reign|term", t) for t in c)), None)
        if name is None or (fr is None and yc is None):
            continue
        cell = lambda r, j: r[j] if j is not None and j < len(r) else ""
        stat = {k: next((j for j, c in enumerate(flat) if any(re.fullmatch(rx, t) for t in c)), None) for k, rx in
                (("played", r"(?i)p|g|m|pld|played|games|matches|gp"), ("won", r"(?i)w|won|wins"), ("drawn", r"(?i)d|drawn|draws"), ("lost", r"(?i)l|lost|losses"))}
        for r in g[n:]:
            if name >= len(r):
                continue
            title, shown = _person(r[name])
            if not shown or re.fullmatch(r"[\W\d_]+", shown) or re.match(r"(?i)total", shown):
                continue
            if fr is not None:
                f, fp = date(cell(r, fr))
                t, tp = date(cell(r, to))
                found = [(f, fp, t, tp, bool(re.search(r"(?i)present|current|incumbent", plain(cell(r, to)))))]
            else:
                found = [(f"{s}-01-01" if s else None, "year", f"{e}-01-01" if e else None, "year", o) for s, e, o in spans(cell(r, yc))]
            raw = cell(r, name) + " " + " ".join(str(c) for c in r[name + 1:name + 3])
            for f, fp, t, tp, open_ in found:
                if f:                                 # the matches won and lost belong to one stay only when the row holds one stay
                    out.append({"title": title, "name": shown, "from": f, "from_precision": fp, "to": t, "to_precision": tp, "open": open_,
                                "caretaker": stand_in or bool(re.search(r"(?i)caretaker|interim|\bacting\b|temporary|†|‡|\{\{dagger", raw)), **{k: integer(cell(r, j)) if j is not None and len(found) == 1 else None for k, j in stat.items()}})
    return {"team": m.group(1), "rows": out} if out else None


# ---------- navigation boxes ----------
def _stays(text):
    """Each stay in '1996c, 1996–97, 2006–09': (start, end, still there, caretaker)."""
    out = []
    for piece in re.split(r"[,;&]|\band\b", text):
        for s, e, o in spans(piece):
            if s:
                out.append((s, e, o, bool(re.search(r"(?i)(?<=\d)c\b|\bc\b|caretaker|interim|\bint\b", piece))))
    return out


def read_navbox(page):
    """Squad and manager boxes. Squad: {kind, country/club, comp, rows}. Managers: {kind, team, rows: [title, name, start, end, open, caretaker]}"""
    name = page["t"].split(":", 1)[1]
    if _NOT_SENIOR.search(name):
        return None
    x = strip_noise(page["x"])
    x = re.sub(r"<noinclude>.*?</noinclude>", "", x, flags=re.S)
    if re.search(r"\bsquad\b", name):
        nat = find_templates(x, r"national[ _]+(?:football[ _]+)?squad")
        if nat:
            d = nat[0][1]
            rows = [{"no": int(k[1:]), "title": t[0], "name": t[1]} for k, v in d.items() if re.fullmatch(r"p\d{1,3}", k) and v and (t := _person(v))[1]]
            for _, _, r in template_rows(d.get("list", "")):
                rows.append({"no": r["no"], "title": r["title"], "name": r["name"]})
            if not rows:
                rows = [{"no": None, "title": t, "name": lab} for t, lab in links(d.get("list", ""))]
            comp = links(d.get("comp", ""))
            return {"kind": "national squad", "name": name, "country": plain(d.get("country", "")) or None, "team_link": plain(d.get("teamlink", "")) or None, "sport": plain(d.get("sport", "")).lower() or None,
                    "comp": plain(d.get("complink", "")) or (comp[0][0] if comp else None) or plain(d.get("comp", "")) or None, "comp_text": plain(d.get("comp", "")) or None, "coach": links(d.get("coach", ""))[:2], "rows": rows}
        rows = [r for _, _, r in template_rows(x)]
        if rows:
            box = find_templates(x, r"(?:football|soccer)[ _]+squad\d?\s*(?=[|\n])")
            return {"kind": "club squad", "name": name, "team_text": plain(box[0][1].get("teamname", "") if box else "") or None, "rows": [{k: r.get(k) for k in ("no", "title", "name")} for r in rows]}
        return None
    if re.search(r"(?i)\b(?:managers|head coaches|coaches)$", name):
        rows, seen = [], set()
        body = x
        for ln in re.split(r"\n\s*[*#•]|\n\||\{\{\s*[·•]\s*\}\}|(?<=\))\s*[·•]|&middot;|&bull;|\n", body):
            L = [(t, lab) for t, lab in links(ln) if not re.search(r"(?i)^list of|F\.C\.|\bFC\b|national.*team|^caretaker|managers?$|^association|^interim|coach$|^\d{4}", t)]
            if not L:
                continue
            txt = plain(ln)
            if len(L) > 2:                            # several names on one line: take each with the years that follow it
                for m in re.finditer(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]([^\[]*)", ln):
                    for s, e, o, c in _stays(plain(m.group(3))):
                        rows.append({"title": links(m.group())[0][0] if links(m.group()) else None, "name": plain(m.group(2) or m.group(1)), "start": s, "end": e, "open": o, "caretaker": c})
                continue
            stays = _stays(re.sub(r"[^()]*\(([^()]*)\)[^()]*", r"\1 ", txt) if "(" in txt else txt)
            whole = bool(re.search(r"(?i)<sup>\s*c|caretaker|interim|\(c\)|\bc\b\s*$|\{\{\s*sup\s*\|\s*c", ln + " " + txt)) or bool(re.search(r"(?<=\d)c\b|\bc\b(?=\W*$)", txt))
            for s, e, o, c in stays:
                for t, lab in L:
                    rows.append({"title": t, "name": lab, "start": s, "end": e, "open": o, "caretaker": c or whole and len(stays) == 1})
        return {"kind": "managers", "name": name, "team": re.sub(r"(?i)\s*(?:football\s+)?(?:managers|head coaches|coaches)$", "", name), "rows": rows} if len(rows) >= 2 else None
    return None
