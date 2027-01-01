"""One person at a time: put Wikipedia, Wikidata and Transfermarkt side by side and decide what goes in the database.

The rules, in one place:
  * A club goes in when Wikipedia's infobox or season table lists it, or Transfermarkt has him playing a match for it.
    A club that only Wikidata or a category mentions goes in only if a second record backs it; otherwise it's written to data_issues.
  * Numbers come from the infobox. When it disagrees with the others, the figure two sources share wins, and the clash is logged.
  * Youth football never counts as "played for".
"""
import re
from collections import Counter, defaultdict

from context import tidy
from names import fold, norm, same_man
from teams import BRITISH, as_year, iso_date
from titles import NOW, sports_words

LOAN = "Q2914547"
NOT_REAL = re.compile(r"\b(?:guest|war ?time|trial|triall?ist|friendl|testimonial|unofficial|exhibition|tour|amateur trial)\b", re.I)
INDOOR = re.compile(r"\b(?:indoor|futsal|beach)\b", re.I)
SECOND_XI = re.compile(r"^\W*(?:res(?:erves?)?\.?|(?:b|second|reserves?|amateur|youth) team|academy|youth)\W*$", re.I)
SMALL_GAME = re.compile(r"\bfutsal(?:er)?\b|\bbeach[- ](?:soccer|football(?:er)?)\b", re.I)
WD_POSITION = {"Q201330": "Goalkeeper", "Q336286": "Defender", "Q268258": "Defender", "Q90173132": "Defender", "Q193592": "Midfielder", "Q280658": "Forward"}     # goalkeeper, defender, centre-back, full-back, midfielder, forward; the others are read from their names
WD_WING = "Q8025128"        # "wing half" by name, but 93 of 100 men born since 1940 who have it are wingers. Of the older ones half are, so there it says nothing
TM_POSITION = {"Goalkeeper": "Goalkeeper", "Defender": "Defender", "Midfield": "Midfielder", "Attack": "Forward"}
CAT_POSITION = [("Goalkeeper", r"goalkeepers"), ("Defender", r"defenders|fullbacks|sweepers|central defenders"), ("Midfielder", r"midfielders"), ("Forward", r"forwards|wingers|strikers")]
SENIOR_TYPES = ("club", "reserve", "college", "other", "representative")


STATES = dict(x.split(" ", 1) for x in "AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland|MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey|NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island|SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|WV West Virginia|WI Wisconsin|WY Wyoming".split("|"))
_STATE_NAMES = {*STATES.values(), "D.C.", "D.C", "DC", "District of Columbia", "Puerto Rico", "American Samoa", "Guam", "U.S. Virgin Islands"}
_USA = re.compile(r"^(?:U\.?S\.?(?:A\.?)?|United States(?: of America)?)$", re.I)


def with_state(place, state_of=lambda town: None):
    """A birth place in the United States with its state: "Petersburg, NJ, United States" → "Petersburg, New Jersey, United States"; "Brooklyn" → "Brooklyn, New York" when state_of knows the town. Also gives the town and its state: (place, town, state)."""
    parts = [x.strip() for x in place.split(",") if x.strip()]
    parts = parts[:1] + [STATES.get(x.replace(".", "") if len(x) <= 4 else x, x) for x in parts[1:]]
    at = next((i for i, x in enumerate(parts) if x in _STATE_NAMES and (i or len(parts) == 1 or _USA.match(parts[1]))), None)
    town = fold(parts[0]) if parts and at != 0 and not _USA.match(parts[0]) else None
    state = parts[at] if at is not None else None
    if town and not state and (known := state_of(town)):
        end = next((i for i, x in enumerate(parts) if _USA.match(x)), len(parts))
        parts.insert(end, known)
    return ", ".join(parts), town, state


def add_up(values):
    """Sum of the known values; None when nothing is known."""
    v = [x for x in values if x is not None]
    return sum(v) if v else None


def to_int(v):
    try:
        n = int(float(v))
        return n if 0 <= n < 5000 else None
    except (TypeError, ValueError):
        return None


class Issues:
    """Collects disagreements: what was used, what was rejected."""

    def __init__(self):
        self.rows = []

    def add(self, table, row, team, field, used, rejected, used_from, other_from, severity):
        self.rows.append((table, row, team, field, None if used is None else str(used)[:200], None if rejected is None else str(rejected)[:200], used_from, other_from, severity))


def small_game(p):
    """"futsal" or "beach soccer" when the first sentence of his page calls him a player of that game and says nothing of football."""
    first = re.search(r"\b(?:is|was)\b.*?(?:\.(?=\s|$)|==|$)", re.sub(r"\([^()]*\)", "", (p or {}).get("lead") or ""), re.S)
    game = first and SMALL_GAME.search(first[0])
    if not game or re.search(r"(?i)football|soccer", SMALL_GAME.sub("", first[0])):
        return None
    return "futsal" if game[0].lower().startswith("futsal") else "beach soccer"


def scores_too_often(p):
    """A man whose career box holds goals that no goalkeeper scores (Christian Patiño, 1.68 m, 29 goals), and not so many that they could be the ones he let in."""
    box = [s for s in (p.get("senior") or []) + (p.get("national") or []) if s.get("apps")]
    return 5 <= sum(s.get("goals") or 0 for s in box) <= 0.45 * sum(s["apps"] for s in box)


def doubtful_keeper(ranked, told):
    """Further positions on the other side of the goalkeeper's line that one category, Wikidata or Transfermarkt alone gives. A goalkeeper who was
    also a forward is rare (Jorge Campos); a midfielder who once had to stand in goal (Enzo Pérez) is no goalkeeper."""
    return [x for x in ranked[1:] if (x == "Goalkeeper") != (ranked[0] == "Goalkeeper") and told[x] in ("C", "D", "T")]


FAMOUS = 95                                            # a club with Wikipedia pages in that many languages: the kind somebody writes into a page as a joke
SOVIET = re.compile(r"(?:Armenia|Azerbaijan|Belarus|Georgia|Kazakhstan|Kyrgyzstan|Moldova|Tajikistan|Turkmenistan|Ukraine|Uzbekistan) national football team")


def most_goals(apps, keeper, back):
    """More goals than this in so many matches is a slip of the pen, or what a goalkeeper let in."""
    return min(0.3 * apps + 5, 0.55 * apps + 1) if keeper else max(apps, 5) if back else 1.6 * apps + 6        # René Higuita did score 11 in 20


def clean_goals(ev, pos, born, pid, issues):
    """Takes out goals nobody can have scored. Italian pages, and Wikidata after them, count the goals a goalkeeper let in: Stefano Visi didn't score 491. So for a goalkeeper a figure that only Wikidata gives is used only when it is so small that he can't have let in so few."""
    mine = [w for e in ev.values() for w in e.wd if w["apps"] and w["goals"] is not None]
    keeper = pos == "Goalkeeper" or not pos and not any(e.spells for e in ev.values()) and (any(w["apps"] >= 20 and w["goals"] > 0.8 * w["apps"] for w in mine) or
                                                                                            sum(w["apps"] for w in mine) >= 30 and sum(w["goals"] for w in mine) > 0.6 * sum(w["apps"] for w in mine))
    table = sum(max(r.get("goals") or 0, r.get("league_goals") or 0) for e in ev.values() for r in e.seasons)
    sheets = keeper and table >= 3 and table > 2 * sum(s["goals"] or 0 for e in ev.values() for s in e.spells) + 2           # his season table counts clean sheets (Shaka Hislop)
    back = pos in ("Defender", "Midfielder") and (born or 0) >= 1930
    same = Counter((s["apps"], s["goals"]) for e in ev.values() for s in e.spells)
    filler = {k for k, n in same.items() if n >= 3 and k[0] and k[0] == k[1] and k[0] >= 20}       # "99 matches, 99 goals" at seven clubs
    for t, e in ev.items():
        for rows, src, a, g in ((e.spells, "W", "apps", "goals"), (e.wd, "D", "apps", "goals"), (e.seasons, "S", "league_apps", "league_goals"), (e.seasons, "S", "apps", "goals"), (e.caps, "S", "apps", "goals"), (e.lists, "L", "apps", "goals")):
            for s in rows:
                if (s.get(a), s.get(g)) in filler:
                    s[a] = s[g] = None
                elif s.get(g) and (keeper and src == "D" and s[g] > (0.1 * s[a] if (s[a] or 0) >= 15 else 0) or sheets and src == "S" or s.get(a) is not None and s[g] > most_goals(s[a], keeper, back)):
                    issues.add("player_teams", pid, t, "league_goals", None, f"{s[g]} in {s.get(a)} matches", None, src, 1 if keeper else 2)
                    s[g] = None


def vote(cands, order, close=0):
    """cands: {source: value}. The value two sources share wins; otherwise the first source in order. Returns (value, source, [disagreeing sources])."""
    have = [(s, cands[s]) for s in order if cands.get(s) is not None]
    if not have:
        return None, None, []
    best = have[0]
    if len(have) > 1:
        score = {s: sum(abs(v - w) <= close if isinstance(v, (int, float)) else v == w for _, w in have) for s, v in have}
        top = max(score.values())
        if top > 1 and score[best[0]] < top:
            best = next((s, v) for s, v in have if score[s] == top)
    far = [s for s, v in have if (abs(v - best[1]) > close if isinstance(v, (int, float)) else v != best[1])]
    return best[1], best[0], far


class Evidence:
    """Everything known about one player at one team."""
    __slots__ = ("team", "src", "spells", "wd", "seasons", "totals", "tm", "tm_squads", "ins", "outs", "lists", "numbers", "youth", "notes", "caps")

    def __init__(self, team):
        self.team, self.src, self.spells, self.wd, self.seasons, self.totals = team, set(), [], [], [], []
        self.tm, self.tm_squads, self.lists, self.numbers, self.youth, self.notes, self.caps = [], [], [], [], False, set(), []
        self.ins, self.outs = [], []                   # exact dates he joined and left, from Transfermarkt's list of transfers


def century(start, end, born=None):
    """'1889–1990', '1893–1994' for a man born in 1973, '2008–2098': one of the two years has slipped, mostly by a hundred. Nobody spends 45 years at one club."""
    if start and end and end - start > 45:
        if born and start < born:
            start = start + 100 if start + 100 <= end else None
        elif end - 100 >= start:
            end -= 100
        else:
            end = None
    if born and start and start < born + 5:
        start = None
    return start, end if not end or end <= NOW + 1 else None


_COMMON = {"university", "universities", "college", "colleges", "of", "the", "at", "and", "state", "tech", "st", "saint", "san", "santa", "new", "north", "south", "east", "west", "northern", "southern", "eastern", "western", "central"}
_COUNTRYMEN = re.compile(r"(?i)^(?:(?:black )?(?:american|canadian|australian|south african|papua new guinean|american samoan|marshallese|puerto rican)|.*\b(?:expatriate|virgin islands|international|olympic|descent|all-american)\b.*)$")


def college_of(cat):
    """"UCLA Bruins men's soccer players" -> "UCLA Bruins". "Canadian men's soccer players" had no college in common."""
    m = re.match(r"(.+?) men's soccer players$", cat)
    return m[1] if m and not _COUNTRYMEN.match(m[1]) else None


def colleges(youth, p, ctx):
    """Marks the rows that are a university's team. The box has a place of its own for them, but half of the pages put them among the youth clubs. Wikipedia's categories ("NC State
    Wolfpack men's soccer players") know better, and they name the teams that the box leaves out."""
    words = lambda name: set(fold(name).split()) - _COMMON
    filed = {n: ctx.cat_team.get(c) for c in p.get("cats", []) if (n := college_of(c))}
    american = bool(filed) or any(re.match(r"(?:American|Canadian) (?:expatriate )?men's soccer players", c) for c in p.get("cats", []))
    kind = lambda y: ctx.teams[y["team"]]["kind"] if y["team"] else None
    same = lambda y, n: (mine := words(y["name"] or "")) and (kind(y) != "club" and (mine <= words(n) or len(mine) > 1 and fold(n).split()[-1] in mine) or len(mine) > 1 and mine == words(n))      # "UCLA" or "Connecticut Huskies", but not the "Boston Bolts"
    for y in youth:
        name = y["name"] or ""
        y["college"] = not re.search(r"(?i)\b(?:high|secondary|grammar|technical|middle) school|\bacademy\b", name) and (y["college"] or kind(y) == "college" or kind(y) not in ("club", "reserve")
                       and bool(re.search(r"(?i)\buniversity\b(?! (?:high )?school)", name) or american and re.search(r"(?i)\bcollege\b", name)))
    pairs = sorted(((len(words(y["name"]) & words(n)), len(set(fold(y["name"]).split()) & set(fold(n).split())), -i, n) for i, y in enumerate(youth) for n in filed if same(y, n)), reverse=True)
    done = set()
    for _, _, i, n in pairs:                           # the closest pairs first
        if n in filed and -i not in done:
            youth[-i].update(college=True, team=youth[-i]["team"] or filed.pop(n, None))
            filed.pop(n, None)
            done.add(-i)
    spare = [y for i, y in enumerate(youth) if y["college"] and i not in done]
    if len(filed) == 1 == len(spare):                  # "University of Southern California" and the "USC Trojans": one and the same
        spare[0]["team"] = spare[0]["team"] or next(iter(filed.values()))
        filed = {}
    youth += [{"team": t, "name": n, "start": None, "end": None, "college": True} for n, t in filed.items()]


def career(p, pid, wd, tm, ctx, issues, around, born=None, nations=()):
    """Returns {team_id: Evidence}, [ordered spells], [youth spells]"""
    ev = {}
    get = lambda t: ev.setdefault(t, Evidence(t))
    local = {}
    if p:
        for part in ("senior", "national", "youth", "college"):
            for s in p.get(part, []):
                t = ctx.link_id(s["team"], s["name"])
                if t and not (part == "senior" and ctx.teams[t]["kind"] == "national" and not ctx.alike(s["name"], t)):
                    local.setdefault(fold(s["name"]), t)
        for r in p.get("seasons", []):
            t = ctx.link_id(r["team"], r["name"])
            if t:
                local.setdefault(fold(r["name"]), t)
    for t, *_ in wd["P54"] if wd else []:
        t = ctx.same.get(t, t)
        if t in ctx.teams:
            for nm in ctx.teams[t]["match_names"]:
                if t in around[1] or " " in nm:        # one word alone ("Sopot") doesn't prove a club in a country nothing else points to
                    local.setdefault(nm, t)

    order, youth, instead = [], [], {}               # instead: a club another source means when it speaks of the club on his page
    if p:
        table = []                                     # [row of the season table, its club]
        for s in p["senior"] + [dict(x, national=True) for x in p["national"]]:
            t, how = ctx.resolve(s["team"], s["name"], local, around, s.get("note"), s["start"], bool(s.get("national")), NOW if s["open"] else s["end"])
            if how in ("name only", "same name") and (x := same_spell(s, wd, local, ctx, around[1])):
                t, how = local.setdefault(fold(s["name"]), x), "Wikidata's list"
            elif how == "same name":
                local.setdefault(fold(s["name"]), t)
            info = ctx.teams.get(t)
            if not info or info["kind"] is None:      # a women's team or something that isn't a team
                continue
            row = {"team": t, "start": s["start"], "end": s["end"], "open": s["open"], "loan": bool(s.get("loan")), "apps": s["apps"], "goals": s["goals"], "note": s.get("note"), "how": how, "shown": s["name"], "quiet": bool(s.get("quiet")), "src": {"W"}, "start_date": None, "end_date": None}
            for a, b in (("apps", 1500), ("goals", 1200)):
                if row[a] is not None and row[a] > b:
                    row[a] = None
            row["start"], row["end"] = century(s["start"], s["end"], born)
            if (row["start"], row["end"]) != (s["start"], s["end"]):
                issues.add("player_teams", pid, t, "years", f"{row['start'] or ''}–{row['end'] or ''}", f"{s['start']}–{s['end']}", "W", "W", 1)
            if row["start"] and row["end"] and row["end"] < row["start"]:
                issues.add("players", pid, t, "years", None, f"{row['start']}–{row['end']}", None, "W", 1)
                row["end"] = None
            if born and row["end"] and 6 <= row["end"] - born <= 15 and not row["apps"] and not s.get("national"):      # over by the time he was fifteen: his boys' team, whatever the page calls it
                youth.append({"team": t, "name": s["name"], "start": row["start"], "end": row["end"], "college": False})
                get(t).youth = True
                continue
            if not row["note"] and info["kind"] in ("club", "national") and (game := SMALL_GAME.search(s["name"] or "")):
                row["note"] = game[0].lower()          # "AC Milan (beach soccer)", with a link to AC Milan
            order.append(row)
        for r in p.get("seasons", []):
            if (r["league_apps"] or 0) > 75 or (r["apps"] or 0) > 110 or (r["league_goals"] or 0) > 90:
                continue                              # a year or a total has slipped into the wrong column
            t, _ = ctx.resolve(r["team"], r["name"], local, around, year=r["start"])
            if t in ctx.teams and ctx.teams[t]["kind"]:
                table.append([r, t])
        by_category(order, table, p, ctx)
        two_to_one(order, table, p, wd, ctx)
        for a, b, marks in namesake_abroad(order, table, p, wd, tm, ctx, nations):
            issues.add("player_teams", pid, b, "team", ctx.teams[b]["title"] or ctx.name_of(b), ctx.teams[a]["title"] or ctx.name_of(a), marks, "W", 1)
        by_league(order, table, p, wd, tm, ctx)
        listed = {ctx.cat_team.get(c) for c in p.get("cats", [])} - {None}
        named = listed | {ctx.in_time(ctx.same.get(x[0], x[0]), as_year(x[1]), as_year(x[2])) for x in (wd["P54"] if wd else ())}
        if tm:
            named |= {ctx.tm_club(r["club_id"], int(r["season"])) for r in tm["seasons"]} | {ctx.tm_club(r[k], int(r["date"][:4])) for r in tm["moves"] for k in ("to_club_id", "from_club_id")}
        moved = one_club(order, table, tm, ctx, listed, named)
        second_team(order, table, ctx, tm)
        for row in order:
            e = get(row["team"])
            e.src.add("W")
            e.spells.append(row)
        for part in ("youth", "college"):
            for s in p[part]:
                t = ctx.link_id(s["team"], s["name"])
                if t and ctx.teams[t]["kind"] is None:
                    continue
                youth.append({"team": t, "name": s["name"], "start": s["start"], "end": s["end"] if not s["open"] else None, "college": part == "college"})
                if t:
                    get(t).youth = True
                    if up := ctx.teams[t].get("parent"):   # linked to the academy's own page: he was a youth player of that club
                        get(up).youth = True
        colleges(youth, p, ctx)
        for r, t in table:
            e = get(t)
            e.src.add("S")
            e.seasons.append(r)
        for r in p.get("season_totals", []):
            t = ctx.link_id(r["team"], r["name"]) or local.get(fold(r["name"]))
            if t:
                get(moved.get(t, t)).totals.append(r)
        for r in p.get("caps_by_year", []):
            t = ctx.team_id(r["team"]) or local.get(fold(r["name"] or ""))
            if not t:                                 # tables with no team column belong to his one senior national team
                nat = [x["team"] for x in order if ctx.teams[x["team"]]["kind"] == "national"]
                t = nat[0] if len(set(nat)) == 1 else None
            if t and ctx.teams[t]["kind"] == "national":
                e = get(t)
                e.src.add("S")
                e.caps.append(r)
        for c in p.get("cats", []):
            t = ctx.cat_team.get(c)
            if t:
                get(t).src.add("C")
    for t, row in ctx.listed.get(p["title"] if p else pid, ()):
        y = row.get("end") or row.get("start")
        if born and y and not 13 <= y - born <= 60:           # the list links to a namesake
            continue
        get(t).src.add("L")
        get(t).lists.append(row)
    boxed = {o["team"] for o in order}
    if wd:
        listed = {ctx.in_time(ctx.same.get(x[0], x[0]), as_year(x[1]), as_year(x[2])) for x in wd["P54"]}
        for t, start, end, apps, goals, number, how, rank in wd["P54"]:
            t = ctx.in_time(ctx.same.get(t, t), as_year(start), as_year(end))
            if t in ctx.teams and boxed and t not in boxed and as_year(start) and ctx.teams[t]["kind"] == "club":       # the club that folded there, its successor here
                twin = {o["team"] for o in order if o["start"] == as_year(start) and o["team"] not in listed and ctx.teams[o["team"]]["kind"] == "club" and ctx.kin(t, o["team"])}
                t = twin.pop() if len(twin) == 1 else t
            info = ctx.teams.get(t)
            if not info or info["kind"] is None or rank == "deprecated":
                continue
            a, b, n = as_year(start), as_year(end), to_int(apps)
            if born and a and a < born + 5:                   # a namesake's club
                continue
            e = get(t)
            e.src.add("D")
            if n and a and n > 70 * ((b or NOW) - a + 1):      # his career total typed in for one club
                n = goals = None
            e.wd.append({"start": a, "end": b, "start_date": exact(start), "end_date": exact(end), "apps": n, "goals": to_int(goals), "number": to_int(number), "loan": how == LOAN})
    if tm:
        astray = other_side(tm, order, {t for t, e in ev.items() if e.src or e.youth}, ctx)
        tm = {k: [r for r in v if r["club_id"] not in astray] if k in ("seasons", "squads") else v for k, v in tm.items()} if astray else tm
        clubs = {ctx.tm_club(r["club_id"], int(r["season"])) for r in tm["seasons"]}
        for r in tm["seasons"]:
            t, y = ctx.tm_club(r["club_id"], int(r["season"])), int(r["season"])
            if t and boxed and t not in boxed and t not in instead and ctx.teams[t]["kind"] == "club":
                twin = {o["team"] for o in order if o["team"] not in clubs and covers(o, y) and ctx.teams[o["team"]]["kind"] == "club" and ctx.kin(t, o["team"])}
                if len(twin) == 1:
                    instead[t] = twin.pop()
        for r in tm["seasons"]:
            t = instead.get(ctx.tm_club(r["club_id"], int(r["season"])), ctx.tm_club(r["club_id"], int(r["season"])))
            if t:
                e = get(t)
                e.src.add("T")
                e.tm.append(r)
        for r in tm["squads"]:
            t = instead.get(ctx.tm_club(r["club_id"], int(r["season"])), ctx.tm_club(r["club_id"], int(r["season"])))
            if t:
                get(t).tm_squads.append(r)
        for r in tm["moves"]:
            for num, side in ((r["to_club_id"], "ins"), (r["from_club_id"], "outs")):
                y, m = int(r["date"][:4]), int(r["date"][5:7])
                home = ctx.teams.get(ctx.tm_team.get(num)) or {}
                t = ctx.tm_club(num, y - (m < 3 * (side == "outs") if ctx.calendar.get(home.get("country")) else m < 6 if side == "ins" else m < 9))
                t = instead.get(t, t)
                if t and ctx.teams[t]["kind"] in ("club", "reserve", "college") and r["date"] <= ctx.today:
                    e = get(t)
                    e.src.add("T")
                    getattr(e, side).append(r["date"])
    return ev, order, youth


def other_side(tm, order, known, ctx):
    """Clubs for which the match records have him once or twice, while nobody else names them and no transfer leads there. When those matches were against a club of his, they stand under
    the wrong side: Mohammed Salisu "for" Getafe, in a cup match that he played for Valladolid. When his page has him at another club before and after, a namesake played them:
    Renato Santos of Flamengo "for" Moreirense. known: the clubs that another source names, and those of his youth. Returns the numbers of the clubs to leave out."""
    out, rows = set(), {}
    moved = {r[k] for r in tm["moves"] for k in ("to_club_id", "from_club_id")}
    for r in (*tm["seasons"], *tm["squads"]):
        rows.setdefault(r["club_id"], []).append(r)
    for c, rs in rows.items():
        t, n = ctx.tm_club(c, int(rs[0]["season"])), sum(r.get("apps") or 0 for r in rs)
        if not t or c in moved or t in known or n > 2 or any(ctx.teams[x].get("parent") == t for x in known if x in ctx.teams):
            continue
        first, last = min(r["first_date"] for r in rs), max(r["last_date"] for r in rs)

        def his(r):
            """Was the other side of this match his club? The box says so, or he played for it shortly before and after."""
            y, there = int(r["season"]), [x for x in rows.get(r["rival"], ()) if abs(int(x["season"]) - int(r["season"])) <= 1]
            return any(o["team"] == ctx.tm_club(r["rival"], y) and covers(o, y) for o in order) or any(x["last_date"] < first for x in there) and any(x["first_date"] > last for x in there)
        away = any(o["start"] and o["end"] and not o["open"] and ctx.teams[o["team"]]["kind"] in ("club", "reserve") and f"{o['start']}-08" <= first and last < f"{o['end']}-06" for o in order)
        if all(r.get("rival") and his(r) for r in rs) or n and away:
            out.add(c)
    return out


def covers(o, y, early=1):
    """Does this spell of the career box hold the season that began in year y? A man who came in January has a spell from the next year on."""
    return bool(o["start"]) and o["start"] - early <= y <= (NOW if o["open"] else o["end"] or o["start"])


def by_category(order, table, p, ctx):
    """[[Red Bull Bragantino|Bragantino]] in 2004, on a page filed under "Clube Atlético Bragantino players"."""
    filed = {ctx.cat_team.get(c) for c in p.get("cats", [])} - {None}
    boxed = {o["team"] for o in order}
    for o in order:
        b = ctx.filed_as(o["team"], o["start"], NOW if o["open"] else o["end"], filed, boxed, o["shown"])
        if b:
            for x in table:
                if x[1] == o["team"] and x[0]["start"] and o["start"] - 1 <= x[0]["start"] <= (NOW if o["open"] else o["end"] or o["start"]):
                    x[1] = b
            o["team"] = b


def two_to_one(order, table, p, wd, ctx):
    """The box links to a club that didn't exist in those years or whose name differs by a letter (Al-Oruba, Al-Orouba), or it shows another club's name ("PKNS" leading to Selangor),
    while the page's own category and Wikidata both name that other club from the same year on: that one is meant. Links go wrong when pages are renamed; the other two don't follow the link."""
    said = {(ctx.in_time(ctx.same.get(x[0], x[0]), as_year(x[1]), as_year(x[2])), as_year(x[1])) for x in wd["P54"]} if wd else set()
    filed = {ctx.cat_team.get(c) for c in p.get("cats", [])}
    boxed, listed = {o["team"] for o in order}, {t for t, _ in said}
    for o in order:
        a = o["team"]
        if not o["start"] or a in listed or a in filed or ctx.teams[a]["kind"] != "club":
            continue
        found = {t for t, y in said if y == o["start"] and t in filed and t not in boxed and t in ctx.teams and ctx.teams[t]["kind"] == "club"
                 and ctx.teams[t]["country"] in (ctx.teams[a]["country"], None)}                       # namesake_abroad() settles the others
        if len(found) != 1:
            continue
        b = found.pop()
        first, last = ctx.lifetime(a)
        if (first and first > o["start"] or last and last < o["start"]) or ctx.near(a, b) or ctx.alike(o["shown"] or "", b, exact=True):
            for x in order:
                if x["team"] == a:
                    x["team"] = b
            for x in table:
                if x[1] == a:
                    x[1] = b


def by_league(order, table, p, wd, tm, ctx):
    """[[Mérida UD|Mérida]] in the La Liga of 1997: CP Mérida are meant, who stand in the table of that season. The rows move, and the spell of the box with them, when the linked
    club didn't exist then, when the name written here isn't one of its names, or when his categories, Wikidata or the match records name the other club too."""
    if not ctx.homonym:
        return
    named = {ctx.cat_team.get(c) for c in p.get("cats", [])} | {ctx.same.get(x[0], x[0]) for x in (wd["P54"] if wd else ())} | {ctx.tm_club(r["club_id"], int(r["season"])) for r in (tm["seasons"] if tm else ())}
    for a in dict.fromkeys(t for _, t in table):
        rows = [x for x in table if x[1] == a and x[0]["start"]]
        meant = defaultdict(list)
        for x in rows:
            if b := ctx.homonym(a, x[0]["name"], x[0]["division_page"], x[0]["division"], x[0]["start"]):
                meant[b].append(x)
        for b, those in meant.items():
            years, (first, last) = {x[0]["start"] for x in those}, ctx.lifetime(a)
            if not (b in named or first and first > min(years) or last and last < max(years) or all(fold(x[0]["name"]) not in ctx.teams[a]["match_names"] for x in those)):
                continue
            for x in those:
                x[1] = b
            left = {x[0]["start"] for x in rows if x[1] == a}
            for o in order:
                if o["team"] == a and any(covers(o, y) for y in years) and not any(covers(o, y, 0) for y in left):
                    o["team"], o["how"] = b, "his league"


_FRENCH = {"French Guiana", "Guadeloupe", "Martinique", "Réunion", "Mayotte", "New Caledonia", "Tahiti", "Saint Martin"}
_ENDINGS = {"city", "united", "town", "rovers", "wanderers", "county", "athletic", "albion", "borough", "utd"}         # no club's name on their own


def unknown(name, t, ctx):
    """The words of a written name that nothing known about this club contains."""
    info = ctx.teams[t]
    known = set(fold(" ".join([*info["match_names"], info["title"] or "", str((info["page"] or {}).get("ground") or "")])).split())
    return {w for w in sports_words(name or "") if w not in known and w not in ("al", "el")}


def fits(name, b, a, ctx):
    """Can the name written on a page mean club b as well as club a, where its link leads? "Al-Ansar" can; "Nacional de Madrid" can't mean Nacional of Madeira, nor "Hougang United" Leeds."""
    mine = set(sports_words(name or ""))
    names = [set(sports_words(n)) for n in ctx.teams[b]["match_names"]]
    if not mine or not any(n and not n <= _ENDINGS and (mine <= n or n <= mine) for n in names):
        return ctx.near(a, b)                          # Al-Oruba and Al-Orouba
    return not unknown(name, b, ctx) or bool(unknown(name, a, ctx))


def namesake_abroad(order, table, p, wd, tm, ctx, nations):
    """A link that leads to a club of the same name in another country: [[Liverpool F.C.|Liverpool]] for a season in Montevideo, [[Club Atlético Independiente|Independiente]] for a
    Panamanian of Independiente in La Chorrera. Who knows better: the match records (T), the league in the row of his table (S), the page's own categories (C), Wikidata's list (D).
    C and D count when nothing but the link speaks for the first club, and when his passport and his other clubs fit the other one."""
    club = lambda t: t in ctx.teams and ctx.teams[t]["kind"] == "club"
    land = lambda t: 142 if ctx.countries.row.get(c := ctx.teams[t]["country"], {}).get("name") in _FRENCH else c       # La Tamponnaise of Réunion has a second entry under France (Q142)
    filed = {t for c in p.get("cats", []) if club(t := ctx.cat_team.get(c))}
    said, played = defaultdict(set), defaultdict(set)
    for x in wd["P54"] if wd else ():
        if club(t := ctx.same.get(x[0], x[0])):
            said[t].add(as_year(x[1]))
    for r in tm["seasons"] if tm else ():
        if r["apps"] and club(t := ctx.tm_club(r["club_id"], int(r["season"]))):
            played[t].add(int(r["season"]))
    boxed, out = {o["team"] for o in order}, []
    for a in [t for t in dict.fromkeys([*(o["team"] for o in order), *(t for _, t in table)]) if club(t) and land(t) and t not in played]:
        rows = [x for x in table if x[1] == a and x[0]["start"]]
        items = [(o, o["start"], NOW if o["open"] else o["end"] or o["start"], o["shown"]) for o in order if o["team"] == a]
        items += [(None, min(ys), max(ys), name) for name in {x[0]["name"] for x in rows} if (ys := [x[0]["start"] for x in rows if x[0]["name"] == name and not any(covers(o, x[0]["start"]) for o, *_ in items)])]
        for o, start, end, name in items:
            here = [x for x in rows if not start or start - 1 <= x[0]["start"] <= end]
            lands = {ctx.league_land(x[0]["division_page"], x[0]["start"], a) for x in here} - {None} if ctx.league_land else set()
            can = defaultdict(set)
            for mark, teams in (("T", played), ("S", ctx.labels.seen.get(fold(name or ""), ()) if lands and land(a) not in lands else ()), ("C", filed), ("D", said)):
                for b in teams:
                    if b in boxed or not club(b) or not land(b) or land(b) == land(a) or start and not ctx.alive(b, start, end) or not fits(name, b, a, ctx):
                        continue
                    if mark == "T" and not any(not start or start - 1 <= y <= end for y in played[b]) or mark == "S" and land(b) not in lands \
                            or mark == "D" and start and any(said[b]) and not any(y and start - 1 <= y <= end + 1 for y in said[b]):
                        continue
                    can[b].add(mark)
            if not can:
                continue
            near = {*nations, *(land(x["team"]) for x in order if x["team"] != a and (not start or not x["start"] or x["start"] <= end + 4 and (NOW if x["open"] else x["end"] or x["start"]) >= start - 4))}
            near |= BRITISH if near & BRITISH else set()
            def sure(b, marks):
                if marks & {"T", "S"}:
                    return True
                if a in filed or a in said:
                    return False
                one, other = land(a) in near, land(b) in near
                if one and other and land(a) in nations and land(b) not in nations:
                    return False                       # a Uruguayan at Fénix: the one at home, whatever he is filed under
                if other and (start and ctx.cannot_be(a, start, end) or unknown(name, a, ctx) and not unknown(name, b, ctx)):
                    return True                        # Western United of Melbourne was founded in 2018; "River Plate Montevideo"
                return {"C", "D"} <= marks if one and other else other or not one and "C" in marks
            good = [b for b, marks in can.items() if sure(b, marks)]
            for strong in "TS":
                if len(good) > 1:
                    good = [b for b in good if strong in can[b]] or good
            if len(good) != 1:
                continue
            b = good[0]
            out.append((a, b, "".join(sorted(can[b]))))
            ctx.abroad.append((p["title"], name, start, end, *out[-1], a in filed, a in said))
            if o:
                o["team"], o["how"] = b, "abroad"
            for x in here:
                x[1] = b
    return out


def one_club(order, table, tm, ctx, listed=(), named=()):
    """The career box and the season table of a page speak of the same clubs. When a row of the table leads to a club that the box doesn't have that year, while the box has a club of
    that name or with the same matches which the table lacks, one club is meant: the link goes astray ([[Plymouth Argyle|Charlton Athletic]]), leads to the club that folded
    instead of its successor, or somebody has typed a wrong club into the box (Evian and RC Paris for Jonathan Clauss's years at Raon-l'Étape and in Linx). by_table() tells which one
    stands. listed, named: the clubs of his categories, and those with Wikidata's and Transfermarkt's. Changes order and table in place; returns {club: the club it became}."""
    club = lambda t: ctx.teams[t]["kind"] == "club"
    def alive(t, y, early=0):
        first, last = ctx.lifetime(t)
        return (first or 0) - early <= y <= (last or 9999)
    def alike(name, t):
        """"Maccabi Kabilio Jaffa" isn't Maccabi Tel Aviv, although many pages call that club just "Maccabi"."""
        return ctx.alike(name or "", t) and not unknown(name, t, ctx)
    # a number that stands for two clubs on Transfermarkt: the players of that season have settled which one it was
    for c in {r["club_id"] for r in tm["seasons"]} & ctx.tm_year.keys() if tm else ():
        both = {ctx.tm_team[c], *ctx.tm_year[c].values()}
        his = [o for o in order if o["team"] in both]
        for o in his:
            there = [y for r in tm["seasons"] if r["club_id"] == c and r["apps"] and covers(o, y := int(r["season"])) and (covers(o, y, 0) or not any(covers(x, y, 0) for x in his if x is not o))]
            meant = {ctx.tm_club(c, y) for y in there}
            if len(meant) == 1 and o["team"] not in meant and alive(t := meant.pop(), o["start"]):       # 2015-2018 at Belenenses isn't B-SAD, which began that summer
                o["team"] = t
    moved, years, boxed = {}, {}, {o["team"] for o in order}
    for r, t in table:
        years.setdefault(t, set()).add(r["start"])
    strays = {}
    for x in table:
        r, t = x
        if r["start"] and club(t) and not any(o["team"] == t and (covers(o, r["start"]) or not o["start"] and r["start"] <= (o["end"] or 0)) for o in order):
            strays.setdefault(t, []).append(x)

    def games(rows):
        return None if any(x[0]["league_apps"] is None for x in rows) else (sum(x[0]["league_apps"] for x in rows), sum(x[0]["league_goals"] or 0 for x in rows))

    def own(o, mine=None):
        """The rows of the table that stand under the club of this spell already, and belong to no other spell there. mine: the matches and goals of some rows under another club;
        when they are those of this spell and the rows here aren't, it has none of its own (Licá's half season at Belenenses, before his three years at B-SAD)."""
        held = lambda y: covers(o, y) and (covers(o, y, 0) or not any(q is not o and q["team"] == o["team"] and covers(q, y, 0) for q in order))
        rows = [x for x in table if x[1] == o["team"] and x[0]["start"] and held(x[0]["start"])]
        return [] if mine and mine[0] >= 5 and mine == (o["apps"], o["goals"]) != games(rows) else rows

    def partners(t, rows):
        """The spells of the box that these rows of the table speak of, under another club: the same name, or else the same matches and goals, or else a name that says more than the
        club's. A club that has a row of its own for the same season is another one. Returns them, which of the three has told, and whether the matches are the same."""
        ys, name = {x[0]["start"] for x in rows}, tidy(rows[0][0]["name"])
        free = [o for o in order if o["team"] != t and club(o["team"]) and all(covers(o, y) for y in ys) and not ys & years.get(o["team"], set())]
        age, only = lambda nm: re.findall(r"\bU-?\s?(\d\d)\b", nm or "", re.I), lambda x: ctx.teams[x]["box"] == "name"
        says = lambda o: ctx.alike(name, o["team"]) and ctx.is_side(name, t) == ctx.is_side(o["shown"], o["team"]) and age(name) == age(o["shown"])      # "Seattle Sounders FC U-23" aren't the Seattle Sounders
        alikes = [o for o in free if says(o) and (not unknown(name, o["team"], ctx) or only(t) and only(o["team"]))
                 or sports_words(name) and sports_words(name) == sports_words(o["shown"]) and ctx.is_side(name, t) == ctx.is_side(o["shown"], o["team"])
                 or only(t) and ctx.near(t, o["team"])]                                                          # "Waterside Kaori"
        mine, equal = games(rows), []
        for o in free if mine and mine[0] else ():
            more, slip = games(own(o, mine)), only(t) and only(o["team"]) or t not in named and o["team"] in named       # nobody else knows him at the club of these rows
            if more == (0, 0):
                equal += [o] * (mine[0] >= 5 - 4 * slip and (o["apps"], o["goals"]) == mine or slip and mine[0] >= 5 and abs((o["apps"] or 0) - mine[0]) <= 1 and o["goals"] == mine[1])
            elif mine[0] < 5:
                continue
            elif more and o["apps"] and (says(o) or only(t)):       # Lee Wilkie: 40 matches for Dundee and 68 for "Dundee United" are the 111 for Dundee in his box
                off = abs(o["apps"] - mine[0] - more[0]), abs((o["goals"] or 0) - mine[1] - more[1])
                equal += [o] * (off == (0, 0) or says(o) and off[0] <= 0.03 * o["apps"] and off[1] <= (o["apps"] >= 50))
        for how, found in (("name", alikes), ("matches", equal), ("more words", [o for o in free if says(o)])):
            if len({o["team"] for o in found}) == 1:
                found = [o for o in found if o in equal] or found
                return found, "name" if how == "matches" and any(says(o) for o in found) else how, all(o in equal for o in found)
            if found:
                break
        return [], None, False

    def in_their_league(t, u, rows):
        """Were these two clubs in the league that the rows give? None when nobody knows. A club that isn't in the league's own list, while the other one is, wasn't there."""
        said = [set(), set()]
        for r, _ in rows if ctx.fits else ():
            a, b = (ctx.fits(x, r["division_page"], r["division"], r["start"]) for x in (t, u))
            if (a == 2) != (b == 2):
                a, b = (2 if x == 2 else 0 for x in (a, b))
            for x, where in zip((a, b), said):
                where |= {x > 0} if x is not None else set()
        return [x.pop() if len(x) == 1 else None for x in said]

    def by_table(t, same, rows, how, equal, wrong=False):
        """Does the table's club stand, and not the box's? The one that existed that year does, then the one that was in the league of these rows. Where the league doesn't tell, the
        table needs a witness: a category of his for its club and nobody for the other, or a box without a link. wrong: the box of this page has named a club he never saw.
        how, equal: see partners(). None: two clubs, and each of them has forgotten the other one."""
        u, shown, y, name = same[0]["team"], tidy(same[0]["shown"]), rows[0][0]["start"], tidy(rows[0][0]["name"])
        here, there = in_their_league(t, u, rows)
        if how == "more words":                        # "MFK Košice" can be FC Košice, and "Hapoel Katamon Jerusalem" isn't Hapoel Jerusalem: only when the other one is out of the question
            return False if alive(u, y, 1) and not alive(t, y, 1) or here is False and there else None
        if all(ctx.team_id(x[0].get("team")) == u for x in rows):
            return bool(here) and there is False and alike(name, t)          # both link the same page: only the league can tell that another club of the name is meant
        if alive(t, y, 1) != alive(u, y, 1):
            return alive(t, y, 1)
        mine = alike(name, t) or any(ctx.team_id(x[0].get("team")) == t and set(sports_words(name)) <= set(sports_words(x[0]["team"])) for x in rows)
        his, strange = alike(name, u), ctx.alike(shown, t) and {w for w in unknown(shown, t, ctx) if not w.isdigit()}
        if here is not False and mine and t in listed and t not in boxed and equal and any(o["team"] == u and o not in same for o in order):
            return True                                # Bogdan Țîru: Farul Constanța is his later club, and these nine years were at Viitorul, as the category says
        if here is not False and mine and not his and t in listed and u in listed and t not in boxed and not (equal and here and there is False):
            return None
        if u in listed and t not in listed and strange and ctx.teams[t]["country"] != ctx.teams[u]["country"]:
            return False                               # Sebastián Ribas at "River Plate Montevideo", whom his table takes for River Plate in Argentina, league and all
        if ctx.teams[u]["box"] == "name" and t not in listed and strange:
            return False                               # "Tiro Federal BB" isn't Tiro Federal
        if here is not False and ctx.teams[u]["box"] == "name" and (mine and (here or t in listed) or here and t in named):
            return True
        if here == there:
            return mine and u not in named and t not in boxed and (t in listed or wrong and not his)
        if here is False or there:
            return False
        if here and there is False:
            if t in boxed and u in listed:
                return False if equal else None        # both clubs are his, and the box tells them apart
            return (mine or not his) and not (how == "matches" and t not in named and u in named)      # [[Plymouth Argyle|Charlton Athletic]]: the name that the reader sees goes first
        if there is False and ctx.teams[t]["box"] == "name":
            return mine and u not in named or (None if how == "matches" else False)      # Paul Scholes at "Royston Town", who never were in the Manchester League: Royton Town
        return mine and u not in named and t in (named if here else listed)

    def verdict(t, same, rows, *told):
        """by_table(), but a spell that has rows of its own keeps its club, unless the club didn't exist yet or any more. The third season of Emilio Butragueño's three in Celaya
        links another club of that town: nobody else knows him there, so it was the same one."""
        u, stands = same[0]["team"], by_table(t, same, rows, *told)
        if stands and any(own(o, games(rows)) for o in same) and alive(u, rows[0][0]["start"], 1):
            away = ctx.fits and any(ctx.fits(u, r["division_page"], r["division"], r["start"]) == 0 for r, _ in rows)      # Yokohama FC played in the second league, and the Marinos in the first
            return False if alike(tidy(rows[0][0]["name"]), u) and u in listed and t not in listed and t not in boxed and not away else None
        return stands

    pairs = [(t, rows, *found) for t, rows in strays.items() if (found := partners(t, rows))[0]]
    wrong = any(t in listed and not alike(rows[0][0]["name"], same[0]["team"]) and verdict(t, same, rows, *told) for t, rows, same, *told in pairs)
    for t, rows, same, *told in pairs:
        stands = verdict(t, same, rows, *told, wrong)
        if stands:
            for o in same:
                o["team"] = t
        elif stands is False:
            moved[t] = same[0]["team"]
            for x in rows:
                x[1] = moved[t]
    return moved


_OTHERS = {"fc cote bleue", "lelle sk", "usk anif"}       # clubs that went into the one their link leads to: another club, not its second team


def second_team(order, table, ctx, tm=None):
    """Rows that name the club while the division says it was the second team: [[Club Brugge KV|Club Brugge]] in the second division, where Club NXT
    played. Those matches count for the second team. When the box gives the club exactly these matches, it means the second team as well, unless the
    match records have him in the first team. A man on loan plays for the first team: there the division is the slip."""
    there, seen = {}, [(ctx.tm_club(r["club_id"], int(r["season"])), int(r["season"])) for r in tm["seasons"] if r["apps"]] if tm else []
    for x in table:
        r, t = x
        lent = any(o["team"] == t and o["loan"] and r["start"] and covers(o, r["start"]) for o in order) or fold(r.get("team") or "") in _OTHERS
        side = ctx.placed(t, r["division_page"], r["division"], r["start"])[0] if ctx.placed and r["start"] and not lent else t
        if side != t:
            x[1] = side
            there.setdefault((t, side), []).append(r)
    for (t, side), rows in there.items():
        if any(o["team"] == side for o in order):
            continue                                   # the box tells the two apart
        apps, goals = add_up(r["league_apps"] for r in rows), add_up(r["league_goals"] for r in rows)
        first = {r["start"] for r, x in table if x == t and (r["league_apps"] or r["apps"])} | {y for x, y in seen if x == t}
        for o in order:
            if o["team"] == t and o["apps"] and o["apps"] == apps and (o["goals"] or 0) == (goals or 0) and not any(covers(o, y) for y in first):
                o["team"], o["how"] = side, "his division"


def same_spell(s, wd, local, ctx, known):
    """A club that is only a name on his page: the one team in Wikidata's list for him that began in the same year and shares a word, or has the very same number of matches."""
    found = set()
    for t, start, end, apps, *_ in wd["P54"] if wd and s["start"] else []:
        t = ctx.same.get(t, t)
        if t in known and ctx.teams[t]["kind"] and t not in local.values() and as_year(start) == s["start"]:
            if ctx.alike(s["name"], t) or s["apps"] and s["apps"] >= 5 and to_int(apps) == s["apps"] and (not s["end"] or as_year(end) in (None, s["end"])):
                found.add(t)
    return next(iter(found)) if len(found) == 1 else None


def exact(v):
    d, prec = iso_date(v)
    return d if prec == "day" or d and d[5:] == "07-01" else None


def table_covers(e, first, last):
    """Does the season table hold every season of his time there?"""
    if not e.seasons or not first:
        return False
    years = sorted({r["start"] for r in e.seasons})
    end = last or NOW - 1
    return years[0] <= first and years[-1] >= end - 1 and all(b - a <= 2 for a, b in zip(years, years[1:]))


def all_matches(e, w_apps, whole, tm_apps=None, tm_full=False):
    """(appearances, goals, how much of his time there they cover) in all competitions. w_apps: the league matches of his career box. Season rows with as many league matches as the box miss nothing,
    also when he was there twice (Montella at Sampdoria); without that figure they have to follow each other (whole)."""
    rows, goals = add_up(r["apps"] for r in e.seasons), add_up(r["goals"] for r in e.seasons)
    league = add_up(r["league_apps"] for r in e.seasons)
    if league is not None and all(r["apps"] is not None for r in e.seasons) and (whole if w_apps is None else abs(league - w_apps) <= max(3, 0.03 * w_apps)):
        return rows, goals, "whole spell"
    sub = [r for r in e.totals if r["apps"] is not None]
    if sub and w_apps is not None and abs(sum(r["league_apps"] or 0 for r in sub) - w_apps) <= 3:
        return add_up(r["apps"] for r in sub), add_up(r["goals"] for r in sub), "whole spell"
    tm_goals = add_up(r["goals"] for r in e.tm)
    if tm_full and tm_apps is not None and (w_apps is None or tm_apps >= w_apps - 2):
        return tm_apps, tm_goals, "whole spell"
    best = max([(rows or 0, goals), (tm_apps or 0, tm_goals)], key=lambda x: x[0])
    return (*best, "part of it") if best[0] else (None, None, None)


def in_his_years(lists, ev, t, born):
    """May the man in a club's list of players be this one? Lists often link to somebody else of that name: George Tulloch (born 1938) didn't play for St Johnstone in 1979–1983."""
    spells = [s for x, e in ev.items() if x != t for s in e.spells if s["start"]]
    rows = [r for r in lists if r.get("apps") and r.get("start")]
    if not born or not spells or not rows:
        return False
    a, b = min(r["start"] for r in rows), max(r["end"] or r["start"] for r in rows)
    first, last = min(s["start"] for s in spells), max(NOW if s["open"] else s["end"] or s["start"] for s in spells)
    away = {y for s in spells if not s["loan"] for y in range(s["start"] + 1, NOW + 1 if s["open"] else s["end"] or s["start"])}         # the years when he was at another club from January to December
    there = len(away & {*range(a, b + 1)})
    return a >= 1946 and born + 16 <= a and b <= born + 41 and first - 2 <= a <= last + 2 and not (b > a and there * 2 > b - a + 1 and there > 1)


def judge(pid, p, ev, ctx, issues, tm=None, born=None, footballer=True, fame=0):
    """Decide which teams stand, and with which numbers. Returns player_teams rows (dicts). footballer: something besides these lists says that he is one. fame: in how many languages he has a page."""
    rows = []
    has_box = bool(p and p.get("senior"))
    has_nat = bool(p and p.get("national"))
    moves = len(tm["moves"]) if tm else 0
    guests = {c.split(" wartime guest")[0].split(" guest")[0] for c in (p or {}).get("cats", ()) if c.endswith("guest players")}
    second = {ctx.teams[t].get("parent") for t, e in ev.items() if (e.spells or e.seasons) and ctx.teams[t]["kind"] in ("reserve", "youth")}
    false, only_named = 0, []                          # clubs in his career box that can't be right; clubs that only his categories name
    game = small_game(p)
    if game and (at := [bool(e.src & {"S", "C", "L", "T"}) for t, e in ev.items() if ctx.teams[t]["kind"] in ("club", "national")]) and sum(at) > len(at) / 2:
        game = None                                    # a footballer first, whatever his page calls him (Elinton Andrade)
    for t, e in ev.items():
        info = ctx.teams[t]
        kind = info["kind"]
        national = kind in ("national", "national youth")
        real = [s for s in e.spells if not (s["note"] and (NOT_REAL.search(s["note"]) or INDOOR.search(s["note"])))]
        if guests and "C" not in e.src and info.get("title") in guests:      # Eddie Hapgood at Chelsea in 1944, whose page says "guest" only in a category
            real = [s for s in real if s["start"] and not (1914 <= s["start"] <= 1919 or 1939 <= s["start"] <= 1946)]
        if kind == "club" and not e.src & {"S", "C", "L", "T"}:                    # "Ipswich Town (res.)" in the career box of Marcin Adamski, who was there on trial
            real = [s for s in real if not SECOND_XI.match(s["note"] or "")]
        tm_apps = add_up(r["apps"] for r in e.tm)
        listed_apps = max([r["apps"] for r in e.lists if r.get("apps") is not None] or [0])
        support = len({"A" if s in "WSC" else s for s in e.src})
        if game and kind in ("club", "national") and not e.src & {"S", "C", "L", "T"}:       # a big club's futsal or beach soccer team, linked as the club itself: Madjer at Roma, Falcão at Atlético Mineiro
            for s in e.spells:
                s["note"] = s["note"] or game
            issues.add("player_teams", pid, t, "played for", "left out", "listed", game, "".join(sorted(e.src)), 1)
            continue
        # --- does it stand?
        ok = bool(real) or "S" in e.src or bool(tm_apps)
        if not ok and e.spells:                       # only a guest, trial or indoor spell
            continue
        if not ok:
            boy = bool(born and e.wd) and all(w["start"] and w["start"] - born < 16 and not w["apps"] and (has_box or w["end"] and w["end"] - born <= 18 or w["start"] - born < 15 and "C" not in e.src and (w["end"] or 0) - born < 22) for w in e.wd)
            coach = bool(born) and e.src == {"D"} and all(w["start"] and w["start"] - born >= 42 and not w["apps"] for w in e.wd)
            if (e.youth or t in second or boy or coach) and not listed_apps:       # only in their academy or second team, or on the bench as a coach: not a senior player there
                continue
            backed = support >= 2 or ("C" in e.src and len(e.src) >= 2)
            complete = has_nat if national else has_box
            if backed and (not complete or "L" in e.src and listed_apps or "D" in e.src and "C" in e.src):
                ok = True
            elif not complete and e.src & {"L", "T"} or not complete and footballer and "D" in e.src:
                ok = True                             # there is no full career to check it against
            elif not complete and footballer and "C" in e.src and kind in ("club", "national"):
                ok = True
            elif kind == "club" and listed_apps and in_his_years(e.lists, ev, t, born) and not any(x != t and o.spells and ctx.teams[x]["match_names"] & info["match_names"] for x, o in ev.items()):
                ok = True                             # the club's own list has him with matches, the years fit the rest of his career, and he has no other club of that name (Santos of Cape Town)
            elif "D" in e.src or "L" in e.src or "T" in e.src and kind == "club":
                issues.add("player_teams", pid, t, "played for", "left out", "listed", "W", "".join(sorted(e.src)), 3 if kind in ("club", "national") and "D" in e.src and not {"C", "T"} & e.src or listed_apps else 2 if kind in ("club", "national") else 1)
            elif kind == "club" and e.src == {"C"}:
                only_named.append(t)
        never = False                                  # he was there, but something tells that he had no match
        if ok and e.src == {"W"} and kind == "club" and real:       # nothing but the career box names this club
            a, b = min([s["start"] for s in real if s["start"]] or [0]) or None, None if any(s["open"] for s in real) else max([s["end"] or s["start"] or 0 for s in real]) or None
            quiet, apps = all(s.get("quiet") for s in real), add_up(s["apps"] for s in real)
            fresh = not quiet and any(s["open"] for s in real) and (apps or 0) <= 25 and all(ctx.named(s["shown"], t) for s in real if s.get("shown"))       # he is still there, and a few matches can be this autumn's, after the match records end: Javison Idele at Atalanta, not "Young Reds Antwerp" with a link to Royal Antwerp
            silent = not fresh and ((t, a) in ctx.all_listed and not without_a_link(p, t, ctx) or tm_silent(t, a, b, ctx)) and (quiet or fame < 15)       # the match records lack a few men (Nacer Chadli at Standard Liège), and many people watch over a famous player's page
            joke = quiet and info.get("known", 0) >= FAMOUS and 1960 <= (a or 0) < NOW - 1 and not named_there(p, t, a, ctx)
            if apps and (silent or joke):
                issues.add("player_teams", pid, t, "played for", "left out", "listed", "not in the club's list or the match records" if silent else "nothing else names this club", "W", 3)
                false += 1
                continue
            never = silent or joke
        if ok and kind == "national" and SOVIET.match(info.get("title") or "") and (years := [y for s in real + e.wd for y in (s["start"], s["end"]) if y]) and max(years) < 1990:
            issues.add("player_teams", pid, t, "played for", "left out", "listed", "the side of a Soviet republic", "".join(sorted(e.src)), 2)       # at the Spartakiad: Ukraine's first match was in 1992
            continue
        if ok and kind == "national" and e.src in ({"W"}, {"D"}):      # the Olympic or youth side, or a place on the bench, often stands there as the national team
            capped, year = any(s["apps"] for s in real + e.wd), min([s["start"] for s in real + e.wd if s["start"]] or [0])
            complete = p is not None and (t, year) in ctx.all_listed and not without_a_link(p, t, ctx)
            if complete and capped and e.src == {"W"}:
                issues.add("player_teams", pid, t, "played for", "left out", "listed", "not in the country's list", "W", 2)
                continue
            never = not capped and (complete or e.src == {"D"} and has_box)       # his own page would have the caps
        if not ok:
            continue
        if moves >= 3 and kind == "club" and t in ctx.on_tm and not e.src - {"W", "S"} and e.spells and 2000 <= (e.spells[0]["start"] or 0) < int(ctx.today[:4]):
            issues.add("player_teams", pid, t, "played for", "listed", "not among his transfers", "W", "T", 3)
        # --- years
        w_first = min([s["start"] for s in real if s["start"]] or [0]) or None
        w_last = max([s["end"] or 0 for s in real] or [0]) or None
        is_open = any(s["open"] for s in real)
        d_first = min([s["start"] for s in e.wd if s["start"]] or [0]) or None
        d_last = max([s["end"] or 0 for s in e.wd] or [0]) or None
        s_first = min([r["start"] for r in e.seasons] or [0]) or min([r["year"] for r in e.caps] or [0]) or None
        s_last = (max([r["start"] for r in e.seasons] or [0]) or max([r["year"] for r in e.caps] or [0])) or None
        t_first = min([int(r["first_date"][:4]) for r in e.tm + e.tm_squads if r.get("first_date")] + [int(d[:4]) for d in e.ins] or [0]) or None
        t_last = max([int(r["last_date"][:4]) for r in e.tm + e.tm_squads if r.get("last_date")] + [int(d[:4]) for d in e.outs] or [0]) or None
        l_first = min([r["start"] for r in e.lists if r.get("start")] or [0]) or None
        l_last = max([r["end"] or 0 for r in e.lists] or [0]) or None
        first = w_first or s_first or d_first or l_first or t_first
        last = None if is_open else (w_last or (d_last if d_first else None) or l_last or (s_last + (0 if e.caps else 1) if s_last else None) or t_last)
        if e.tm and not w_first and not s_first:       # Wikidata's years may only be his time in the academy
            if born and first and first - born < 16:
                first = t_first
            last = max(last, t_last) if last and t_last else last
        if first and last and last < first:
            last = None
        if born and first and first - born < 13:       # a slip in the years, or in his birth date
            issues.add("player_teams", pid, t, "first_year", None, f"{first}, born {born}", None, "".join(sorted(e.src)), 1)
            first = min([y for y in (w_first, s_first, d_first, l_first, t_first) if y and 15 <= y - born <= 45 and (not last or y <= last)], default=None)
        if w_first and d_first and abs(w_first - d_first) > 2 and len(e.wd) >= len(real):
            issues.add("player_teams", pid, t, "first_year", w_first, d_first, "W", "D", 1)
        # --- league matches (or caps)
        w_apps = None if any(s["apps"] is None for s in real) else add_up(s["apps"] for s in real)
        w_goals = None if any(s["goals"] is None for s in real) else add_up(s["goals"] for s in real)
        d_apps = None if any(s["apps"] is None for s in e.wd) else add_up(s["apps"] for s in e.wd)
        d_goals = None if any(s["goals"] is None for s in e.wd) else add_up(s["goals"] for s in e.wd)
        whole = table_covers(e, w_first, None if is_open else w_last)
        if national:
            s_apps, s_goals = add_up(r["apps"] for r in e.caps), add_up(r["goals"] for r in e.caps)
        else:
            s_apps = add_up(r["league_apps"] for r in e.seasons) if whole else None
            s_goals = add_up(r["league_goals"] for r in e.seasons) if whole else None
        cand = {"W": w_apps, "S": s_apps, "D": d_apps}
        if national and ctx.tm_caps.get(pid) and ctx.tm_caps[pid][0] == t:
            cand["T"] = ctx.tm_caps[pid][1]
        gc = {"W": w_goals, "S": s_goals, "D": d_goals}
        if first:                                      # figures nobody can have: a career total or a typo. No number is better than a wrong one.
            most = max(60, 18 * ((last or NOW) - first + 1)) if national else 70 * ((last or NOW) - first + 1)
            for s in [s for s, v in cand.items() if v and v > most]:
                issues.add("player_teams", pid, t, "caps" if national else "league_appearances", None, cand[s], None, s, 2)
                cand[s] = gc[s] = None
        apps, a_src, a_far = vote(cand, "WSTD" if national else "WSD", 1)
        if "T" in cand:
            gc["T"] = ctx.tm_caps[pid][2]
        goals, g_src, g_far = vote(gc, "WSTD" if national else "WSD")
        if national and apps is None and e.src == {"L"}:      # "List of Guam international footballers" is all there is about him
            apps, goals = next(((r["apps"], r["goals"]) for r in e.lists if r.get("apps")), (None, None))
        if apps is None and e.seasons and not national:   # partial table: a lower bound is no use as a total, except to show he played
            pass
        for s in a_far:
            gap = abs(cand[s] - apps)
            if gap > 2 and (s != "D" or gap > 0.1 * max(apps, 10)):
                issues.add("player_teams", pid, t, "caps" if national else "league_appearances", apps, cand[s], a_src, s, 2 if s != "D" else 1)
        for s in g_far:
            if abs(gc[s] - goals) > 1 and (s != "D" or abs(gc[s] - goals) > 0.1 * max(goals, 10)):
                issues.add("player_teams", pid, t, "international_goals" if national else "league_goals", goals, gc[s], g_src, s, 2 if s != "D" else 1)
        if goals is not None and apps is not None and apps == 0 and goals > 0:
            goals = 0 if g_src != a_src else goals
        if goals and apps is not None and goals > 3 * apps + 3 or goals and goals > 700:
            issues.add("player_teams", pid, t, "league_goals", None, goals, None, g_src, 2)
            goals = None
        # --- all competitions
        all_apps = all_goals = assists = since = cover = None
        if national:
            all_apps, all_goals = apps, goals
            cover = "whole spell" if apps is not None else None
        else:
            tm_ast = add_up(r["assists"] for r in e.tm)
            all_apps, all_goals, cover = all_matches(e, w_apps, whole, tm_apps, tm_whole_spell(e, first, last, ctx))
            if all_apps is not None and apps is not None and all_apps < apps:
                all_apps = all_goals = cover = None    # fewer in all than in the league says nothing
            if tm_ast is not None:
                assists, since = tm_ast, min(int(r["season"]) for r in e.tm)
            table_ast = add_up(r["assists"] for r in e.seasons)
            if table_ast is not None and (assists is None or table_ast > assists) and all(r["assists"] is not None for r in e.seasons):
                assists, since = table_ast, min(r["start"] for r in e.seasons)
        # --- did he actually play?
        played = None
        if any(x for x in (apps, all_apps, tm_apps, listed_apps, s_apps, d_apps)):
            played = True
        elif not national and e.seasons and whole and all(r["apps"] == 0 for r in e.seasons):
            played = False
        elif not national and (tm or e.src == {"W"}) and not e.tm and tm_silent(t, first, last, ctx):
            played = False
        elif never or national and apps == 0:
            played = False
        rows.append({"player_id": pid, "team_id": t, "first_year": first, "last_year": last, "is_current": is_open, "spells": max(1, len(real) or len(e.wd)), "only_on_loan": bool(real) and all(s["loan"] for s in real),
                     "league_appearances": apps, "league_goals": goals, "all_appearances": all_apps, "all_goals": all_goals, "all_assists": assists, "totals_cover": cover, "assists_since": since, "main_number": None, "has_played": played,
                     "sources": "".join(s for s in "WSCLDT" if s in e.src), "n_sources": len(e.src), "confirmed": support >= 2 or ("C" in e.src and bool(e.src & {"W", "S"}))})
    if false and len(only_named) == 1:                 # somebody wrote another club over the right one: Nicolás Vikonis was with Puebla in the years that his box now gives to Real Madrid
        rows += judge(pid, {**p, "senior": []}, {only_named[0]: ev[only_named[0]]}, ctx, issues, tm, born, footballer, fame)
    return rows


def split_states(rows, ev, order, ctx, pid, issues):
    """Savo Milošević's page says "Serbia, 1994–2008, 102 caps". He won 101 of them for Serbia and Montenegro, which is another team in this database: the table of caps by year tells them apart, or else the years do."""
    era = ctx.states
    lines = [s for s in order if s["team"] in era and s["start"]]
    if not lines:
        return
    until = lambda s: NOW if s["open"] else s["end"] or s["start"]
    nation = lambda t: ctx.countries.row[ctx.teams[t]["country"]]["name"]
    def fits(s):                                       # the teams that existed in those years; 2006 alone proves neither side of the break
        there = [t for t, (a, b) in era.items() if s["start"] <= b and until(s) >= a and (s["team"] == t or nation(t) != "Montenegro" and (nation(t), nation(s["team"])) != ("Serbia", "Montenegro"))]
        return [t for t in there if not (len(there) > 1 and max(s["start"], era[t][0]) == min(until(s), era[t][1]) == 2006)]
    if all(fits(s) == [s["team"]] for s in lines):
        return
    apps, goals, years = Counter(), Counter(), {}
    for t in era:
        for r in ev[t].caps if t in ev else ():
            y = r["year"]
            x = t if era[t][0] <= y <= era[t][1] else next(z for z, (a, b) in era.items() if a <= y <= b)
            if r["apps"]:
                apps[x] += r["apps"]
                goals[x] += r["goals"] or 0
                years.setdefault(x, set()).add(y)
    total = add_up(s["apps"] for s in lines if s["apps"] is not None)
    whole = bool(apps) and total is not None and abs(sum(apps.values()) - total) <= 2
    by_team = {r["team_id"]: r for r in rows}
    played = set(apps) if whole else {t for s in lines for t in (fits(s) or [s["team"]])}
    for t in played:
        r = by_team.get(t)
        if not r:
            old = by_team.get(lines[0]["team"]) or next(iter(by_team[s["team"]] for s in lines if s["team"] in by_team), None)
            if not old:
                return
            r = by_team[t] = {**old, "team_id": t, "main_number": None}
            rows.append(r)
        src = ev.setdefault(t, Evidence(t)).src | {"S" if whole else "W"}
        r.update(sources="".join(x for x in "WSCLDT" if x in src), n_sources=len(src), confirmed=whole or len(src) > 1)
        a, b = era[t]
        mine = [s for s in lines if t in (fits(s) or [s["team"]])]
        r["first_year"] = min(years[t]) if whole else max(a, min(s["start"] for s in mine))
        r["last_year"] = max(years[t]) if whole else min(b, max(until(s) for s in mine))
        r["is_current"] = r["is_current"] and r["last_year"] >= NOW
        n, g = (apps[t], goals[t]) if whole else (sum(s["apps"] or 0 for s in mine), sum(s["goals"] or 0 for s in mine)) if len(played) == 1 else (None, None)       # nobody says how many were for whom
        r["league_appearances"] = r["all_appearances"] = n
        r["league_goals"] = r["all_goals"] = g
        r["has_played"], r["line_total"] = True, (total, add_up(s["goals"] for s in lines))
    for t in [t for t in by_team if t in era and t not in played]:       # the page's word for a team that came later or was gone. Lists of Serbia's internationals include those of the years before: such a man may be named, without figures
        if ev[t].src & {"C", "L"}:
            by_team[t].update(first_year=None, last_year=None, is_current=False, league_appearances=None, league_goals=None, all_appearances=None, all_goals=None, totals_cover=None, has_played=None, confirmed=False)
        else:
            rows.remove(by_team[t])
    issues.add("player_teams", pid, lines[0]["team"], "caps", " + ".join(f"{ctx.name_of(t)} {by_team[t]['league_appearances']}" for t in sorted(played)), total, "S" if whole else "W", "W", 1)
    for s in lines:                                    # the spells tell the same story
        t = s["team"] if s["team"] in played else sorted(played, key=lambda t: era[t])[-1]
        r = by_team[t]
        s.update(team=t, start=r["first_year"], end=None if s["open"] else r["last_year"], apps=r["league_appearances"], goals=r["league_goals"])


def tm_whole_spell(e, first, last, ctx):
    """Do the match records (2012–13 onward, some leagues only) hold every match of his time there?"""
    if not first or first < 2012 or not e.tm:
        return False
    years = {int(r["season"]) for r in e.tm}
    need = set(range(first, (last or NOW))) - ({first} if first not in years and first + 1 in years else set())
    return bool(years) and all(ctx.tm_season.get((e.team, y)) == "all" for y in need | years)


def without_a_link(p, team, ctx):
    """Does a list of the team's players have somebody of his surname without a link to a page, or of his whole name with a link to somebody else? It can be him: "Dominic Sullivan" in Manchester City's list is Dom Sullivan."""
    name = fold(re.sub(r"\s*\(.*\)$", "", p.get("title") or "")).split() if p else []
    return bool(name) and bool({name[-1], " ".join(name)} & ctx.unlinked.get(team, set()))


def named_there(p, team, year, ctx):
    """Does a list of the team's players have him without a link, in the years of his career box? "Dominic Sullivan, 1983" in Manchester City's list is Dom Sullivan."""
    name = norm(re.sub(r"\s*\(.*\)$", "", p.get("title") or "")) if p else ""
    return bool(name) and any(same_man(name, norm(other)) and (not year or not start or abs(start - year) <= 1) for other, start in ctx.no_page.get(team, ()))


def tm_silent(team, first, last, ctx):
    """The match records are complete for every season he can have been there, and he isn't in one of them: he never played."""
    if not first or not 2013 <= first < NOW:          # who came in 2012 may have played in the spring, before the records begin; who came this year, since they end
        return False
    return all(ctx.tm_season.get((team, y)) == "all" for y in range(first - 1, min(last or NOW, NOW - 1) + 1))
