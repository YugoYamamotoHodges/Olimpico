"""Shirt numbers: squad lists on season pages, tournament pages, club pages and the squad navigation boxes.

read_squads(page) -> [{"kind", "title", "headings", "rows": [{no, title, name, pos, nat, dob, caps, goals, club, club_title}]}]
Which team and season a list belongs to is worked out in build.py from the page title and headings.
"""
import re

from tables import find_tables, grid, headings
from templates import SEASON_BOX
from wikitext import date, find_templates, integer, links, plain, read_template, strip_noise

ROW = re.compile(r"\{\{\s*((?:nat[ _]+)?fs(?:2|[ _]+[gr])?[ _]*player2?(?:[ _]+(?:no[ _]+caps|sort))?|[ed]fsh?[ _]+player\d?|extended[ _]+football[ _]+squad[ _]+player|(?:football|soccer)[ _]+squad2?[ _]+player\d?(?:[ _]+sort)?|football[ _]+team[ _]+player"
                 r"|national[ _]+(?:football[ _]+)?squad[ _]+(?:player|no)[^|{}\n]*|nat[ _]+fs[^|{}\n]*player[^|{}\n]*|fb[ _]+(?:si|ss|mfs|nc|fys|rs)[x\d]?[ _]+player(?:[ _]*\d)?|football[ _]squad[ _]manager|fsp)\s*\|", re.I)
HEAD = re.compile(r"^(={2,5})\s*(.*?)\s*\1\s*$", re.M)
_BADGE = re.compile(r"^(?:captain|vice[- ]captain|loan|injur|player|goalkeeper|defender|midfielder|forward|association football|flag)", re.I)


def number(text):
    n = integer(text)
    t = plain(text or "")
    return n if n is not None and 0 <= n <= 999 and re.match(r"^\D{0,3}\d{1,3}\b", t) else None


def _person(value):
    """(article title, shown name) of the player in a cell, ignoring captain and loan links."""
    for t, lab in links(value):
        if not _BADGE.match(t) and not re.search(r"(?i)F\.C\.|national.*team|^\d{4}", t):
            return t, lab
    name = re.sub(r"\s*\([^()]*\)|\s*\[[^\[\]]*\]", "", plain(value)).strip(" *†‡#^")
    return None, name


def _headings(x):
    out, stack = [], []
    for m in HEAD.finditer(x):
        lvl = len(m.group(1))
        stack = [(l, t) for l, t in stack if l < lvl] + [(lvl, plain(m.group(2)))]
        out.append((m.start(), [t for _, t in stack]))
    return out


def _at(heads, pos):
    last = []
    for p, h in heads:
        if p > pos:
            break
        last = h
    return last


def template_rows(x):
    """[(position in text, template name, row)]"""
    out = []
    for m in ROW.finditer(x):
        t = read_template(x, m.start())
        if not t:
            continue
        name, params, _ = t
        d, n = {}, 0
        for k, v in params:
            if k is None:
                n += 1
                k = str(n)
            d[k.lower().strip()] = v
        kind = re.sub(r"[ _]+", " ", name.lower()).strip()
        if kind.startswith("fb "):
            who, no = d.get("p", ""), d.get("n", "")
        else:
            who, no = d.get("name") or d.get("player") or "", d.get("no", "")
        if not who and kind.startswith("national") and d.get("2"):
            no, who = d.get("1", ""), d.get("2", "")
        if not who and (d.get("first") or d.get("last")):      # the sortable rows give the two names apart
            both = f"{plain(d.get('first', ''))} {plain(d.get('last', ''))}".strip()
            page = plain(d.get("link", "")) or both + (f" ({plain(d['dab'])})" if d.get("dab") else "")
            who = both if d.get("nolink") else f"[[{page}|{both}]]"
        title, shown = _person(who)
        if not shown:
            continue
        row = {"no": number(no), "title": title, "name": shown, "pos": plain(d.get("pos", ""))[:12].upper() or None, "nat": plain(d.get("nat", "") or d.get("nb", ""))[:40] or None}
        if d.get("age"):
            row["dob"], row["dob_precision"] = _squad_dob(d["age"])
        for k in ("caps", "goals"):
            if d.get(k):
                row[k] = integer(d[k])
        if d.get("club"):
            L = links(d["club"])
            row["club_title"], row["club"] = L[0] if L else (None, plain(d["club"])[:60])
            row["club_nat"] = plain(d.get("clubnat", ""))[:30] or None
        if d.get("other"):
            row["other"] = plain(d["other"])[:80]
        out.append((m.start(), kind, row))
    return out


def _squad_dob(v):
    """{{birth date and age2|1992|6|9|1962|1|25|df=y}}: the first date is the tournament's, the second the birth."""
    for name, d, _, _ in find_templates(v, r"birth[ _-]+date[ _]+and[ _]+age2|bda2"):
        nums = [plain(d.get(str(i), "")) for i in range(1, 7)]
        if all(re.fullmatch(r"\d{1,4}", n) for n in nums):
            y, m, dd = nums[3:]
            return (f"{int(y):04d}-{int(m):02d}-{int(dd):02d}", "day") if 1 <= int(m) <= 12 and 1 <= int(dd) <= 31 else (None, None)
    return date(v)


_NO = re.compile(r"^(?:no\.?|number|#|№|squad\s*(?:no\.?|number|#)|shirt\s*(?:no\.?|number)|n\.?|nº|n°|jersey\s*(?:no\.?|number)|kit\s*(?:no\.?|number)|shirt|num\.?)$", re.I)
_NAME = re.compile(r"^(?:players?|names?|player name|footballer)$", re.I)
_BAD_TABLE = re.compile(r"^(?:date|opponents?|opposition|venue|result|score|round|from|to|transferred|fee|rank|rnk|r\.?|contract|end date|moving to|moving from|minute|year|manager)$", re.I)


def table_rows(x):
    """Squad tables with a number column: [(position, [rows])]. Transfer, match and ranking tables are left out."""
    out = []
    for start, _, src in find_tables(x):
        if not re.search(r"(?i)\bno\b|number|#|№", src[:3000]):
            continue
        g = grid(src)
        n, cols = headings(g)
        if not n or len(g) - n < 5:
            continue
        flat = [[t.strip(" *") for t in c] for c in cols]
        no = next((j for j, c in enumerate(flat) if any(_NO.match(t) for t in c)), None)
        nm = next((j for j, c in enumerate(flat) if any(_NAME.match(t) for t in c)), None)
        if no is None or nm is None or no > 3 or any(_BAD_TABLE.match(t) for c in flat for t in c):
            continue
        pos = next((j for j, c in enumerate(flat) if any(re.match(r"(?i)^pos", t) for t in c)), None)
        nat = next((j for j, c in enumerate(flat) if any(re.match(r"(?i)^nat", t) for t in c)), None)
        rows = []
        for r in g[n:]:
            if len(r) <= max(no, nm) or not r[nm].own and not r[no].own:
                continue
            num = number(r[no])
            title, shown = _person(r[nm])
            if not shown or re.fullmatch(r"(?i)totals?|own goals?|goalkeepers?|defenders?|midfielders?|forwards?|players?|names?|[\d\s–—-]*", shown):
                continue
            rows.append({"no": num, "title": title, "name": shown, "pos": plain(r[pos])[:12].upper() or None if pos is not None and pos < len(r) else None,
                         "nat": plain(r[nat])[:40] or None if nat is not None and nat < len(r) else None})
        good = [r for r in rows if r["no"] is not None]
        if len(good) >= 5 and len({r["no"] for r in good}) >= len(good) * 0.6:
            out.append((start, rows))
    return out


def read_squads(page):
    x = strip_noise(page["x"])
    heads = _headings(x)
    lists = {}
    for pos, kind, row in template_rows(x):
        h = tuple(_at(heads, pos))
        lists.setdefault(("template", h), []).append(row)
    out = [{"kind": k, "headings": list(h), "rows": rows} for (k, h), rows in lists.items()]
    if page["ns"] == 0:
        for pos, rows in table_rows(x):
            out.append({"kind": "table", "headings": _at(heads, pos), "rows": rows})
    return out


# ---------- season pages ----------


def read_season(page):
    """A club's season page: which club, which season, manager, ground, league finish, top scorers."""
    x = strip_noise(page["x"])
    boxes = find_templates(x, SEASON_BOX)
    if not boxes:
        return None
    d = boxes[0][1]
    cups = []
    for i in range(1, 13):
        if d.get(f"cup{i}"):
            L = links(d[f"cup{i}"])
            cups.append({"name": plain(d[f"cup{i}"])[:60], "title": L[0][0] if L else None, "result": plain(d.get(f"cup{i}result", ""))[:80] or None})
    club = links(d.get("club", ""))
    return {"page_id": page["id"], "title": page["t"], "ts": page["ts"], "club": club[0][0] if club else None, "club_name": plain(d.get("club", ""))[:80] or None, "season": plain(d.get("season", ""))[:20] or None,
            "managers": links(d.get("manager", ""))[:4], "manager_text": plain(d.get("manager", ""))[:200] or None, "stadiums": links(d.get("stadium", ""))[:4], "stadium_text": plain(d.get("stadium", ""))[:120] or None,
            "league": (links(d.get("league", "")) or [[None, plain(d.get("league", ""))[:60] or None]])[0], "league_result": plain(d.get("leagueresult", ""))[:60] or None, "cups": cups,
            "league_top_scorer": [links(d.get("leaguetopscorer", ""))[:3], plain(d.get("leaguetopscorer", ""))[:120]], "season_top_scorer": [links(d.get("seasontopscorer", ""))[:3], plain(d.get("seasontopscorer", ""))[:120]],
            "average_attendance": integer(d.get("averageattendance", "")), "squads": read_squads(page)}
