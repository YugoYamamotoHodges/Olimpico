"""A manager's career: head-coach spells with exact dates and records where a source has them, everything else as staff."""
import datetime
import re
from collections import defaultdict

from pages import role_of
from people import INDOOR, NOW, exact, fits
from teams import as_year
from titles import ONLY_A_NAME

TODAY = datetime.date.today().isoformat()

HEAD = ("manager", "caretaker", "player-manager")
# what Wikidata's "coach of" can say about the job; without one of these it may be any coach
WD_HEAD = {"Q3246315": "manager", "Q136659823": "manager", "Q379533": "player-manager", "Q1050607": "caretaker", "Q4676846": "caretaker", "Q4895105": "caretaker", "Q1413682": "caretaker"}
WD_STAFF = {"Q11703711": "assistant", "Q18052877": "assistant", "Q4809062": "assistant", "Q23835475": "assistant", "Q2445218": "goalkeeping coach", "Q599867": "youth", "Q1711289": "youth", "Q44408003": "youth", "Q44418152": "youth"}
OLD_TITLE = re.compile(r"^(?:senior |first[- ]team |club |football )?(?:secretary|coach|trainer|general manager|team manager|manager|technical (?:director|manager|advis[eo]r)|director of football|executive|sport(?:s|ing) (?:director|manager)|co-?ordinator)", re.I)


def _year(s):
    return int(s[:4]) if s else None


def _match(spells, team, start, end, slack=1, src=None):
    """The spell at this team that starts within a year of the given start, or overlaps it. Of two that fit equally well (twice in one year), the one this source hasn't spoken of yet."""
    same = [s for s in spells if s["team"] == team]
    if start:
        near = [s for s in same if s["start"] and abs(s["start"] - start) <= slack]
        if near:
            return min(near, key=lambda s: (abs(s["start"] - start), abs((s["end"] or NOW + 1) - (end or NOW + 1)), src in s["src"]))
        over = [s for s in same if s["start"] and s["start"] <= start <= (s["end"] or NOW + 1)]
        if over:
            return over[0]
        return None
    return same[0] if len(same) == 1 else None


def _there(s, first, last):
    """Was he in this job on some day between these two? What is known only as a year stands for all of it."""
    begun = (s["from"] if s["from"] and s["from_p"] != "year" else None) or f"{s['start'] or 0:04d}-01-01"
    ended = "9999" if s["open"] or not (s["to"] or s["end"]) else s["to"] if s["to"] and s["to_p"] != "year" else f"{s['end'] or _year(s['to'])}-12-31"
    return begun <= last and ended >= first


def only_spelt_differently(ctx, a, b):
    """a is only a name, b a club we know: 'Bangu AC' without a link is Bangu Atlético Clube, but 'São Bento-SC' is not the São Bento of São Paulo."""
    if a < ONLY_A_NAME or b >= ONLY_A_NAME:
        return False
    name, known = ctx.name_of(a), ctx.teams[b]
    small = {"fc", "afc", "cf", "sc", "ac", "ca", "cd", "sv", "fk", "nk", "sk", "ec", "aa", "club", "clube", "de", "do", "da", "of", "the"}
    words = lambda *names: {w for n in names if n for w in ctx.fold(n).split()}
    return not re.search(r"-[A-Z]{2}$", name) and words(name) - small <= words(known["title"], ctx.name_of(b), (known["page"] or {}).get("full_name"), known.get("label"))


def one_job(heads, ctx, mid, issues):
    """A club's list of managers starts before the club does (Cesena FC names the men of AC Cesena), and his statistics table may link the whole sports club or a namesake. The same years at two clubs
    that share a name or a history are one job: at the club his career box names, unless only the other existed then."""
    def close(a, b):
        ends = [NOW if s["open"] else s["end"] or s["start"] for s in (a, b)]
        return a["start"] and b["start"] and abs(a["start"] - b["start"]) <= 1 and abs(ends[0] - ends[1]) <= 1
    club = lambda t: ctx.teams[t]["kind"] == "club"
    weight = lambda s: ("W" in s["src"], len(s["src"]))
    for s in sorted(heads, key=weight):
        if "W" in s["src"] or not club(s["team"]):
            continue
        same = [x for x in heads if x["team"] != s["team"] and club(x["team"]) and weight(x) > weight(s) and close(x, s) and (x["team"] in ctx.line.get(s["team"], ()) or ctx.related(x["team"], s["team"]))]
        if len(same) != 1:
            continue
        x, other = same[0], s["team"]
        years = x["start"], NOW if x["open"] else x["end"] or x["start"]
        if ctx.cannot_be(x["team"], *years) and not ctx.cannot_be(other, *years) or only_spelt_differently(ctx, x["team"], other):
            x["team"], other = other, x["team"]
        issues.add("manager_spells", mid, x["team"], "team_id", ctx.name_of(x["team"]), ctx.name_of(other), "".join(sorted(x["src"])), "".join(sorted(s["src"])), 1)
        x["src"] |= s["src"]
        for a, b in (("from", "from_p"), ("to", "to_p")):
            if s[a] and (not x[a] or s[b] == "day" and x[b] != "day"):
                x[a], x[b] = s[a], s[b]
        x["wdl"] = x["wdl"] or s["wdl"]
        heads.remove(s)


def namesake(s, a, p, title, ctx, nations):
    """The club of the same name in another country that a link in his career box means: [[Alianza F.C. (Colombia)|Alianza]] for a year in El Salvador. Nothing else may speak for the linked
    club. The right one's own list of managers has him, or he is filed under its managers and it is in a country he has to do with."""
    club = lambda t: t in ctx.teams and ctx.teams[t]["kind"] == "club"
    land = lambda t: ctx.teams[t]["country"]
    listed = {t for t, _ in ctx.managed_lists.get(title, ()) if club(t)}
    filed = {t for c in p.get("cats", []) if club(t := ctx.cat_managed.get(c))}
    if not club(a) or not land(a) or a in listed | filed or any(ctx.cat_team.get(c) == a for c in p.get("cats", [])):
        return None
    boxed = {ctx.link_id(x["team"], x["name"]) for part in ("senior", "national", "managed") for x in p.get(part, [])}
    lands = {land(t) for t in boxed - {a} if t in ctx.teams} | set(nations)
    start, end = s["start"], NOW if s["open"] else s["end"] or s["start"]
    can = [b for b in (listed | filed) - boxed if land(b) and land(b) != land(a) and (b in listed or land(b) in lands) and fits(s["name"], b, a, ctx) and (not start or ctx.alive(b, start, end))]
    return can[0] if len(can) == 1 else None


def namesakes_on_a_list(heads, born, died):
    """Jobs that only a club's list gives, in years when he was a child, very old or dead: the "Dante" who managed Sport Recife in 1956 isn't the defender born in 1983."""
    return [s for s in heads if s["src"] == {"L"} and s["start"] and (born and not 21 <= s["start"] - born <= 80 or died and s["start"] > died)]


def no_longer_in_charge(rows):
    """The rows of manager_spells that pages nobody looks after still call current: Hearts of Oak got one manager in 2023 and the next in 2024.
    Two who came in one year may share the job, and a well-known one isn't pushed out by a name that only one page gives."""
    now = defaultdict(list)
    for r in rows:
        if r[7] and r[3] and r[8] in HEAD:
            now[r[2]].append((int(r[3][:4]), bool(r[15]), r))
    return [r for v in now.values() for year, sure, r in v if any(y > year and (s or not sure) for y, s, _ in v)]


def managing(p, mid, title, wd, ctx, issues, around, nations=()):
    """Returns (head-coach spells, staff spells) as dicts, in order."""
    heads, staff = [], []
    local = {}
    for s in (p or {}).get("managed", []):
        t = ctx.link_id(s["team"], s["name"])
        if t:
            local.setdefault(ctx.fold(s["name"]), t)
    in_charge = lambda t, a, b: any(x == t and r["games"] >= 3 and a <= _year(r["last"]) and _year(r["first"]) <= b for x, r in ctx.tm_managers.get(mid, ()))
    for s in (p or {}).get("managed", []):
        note = s.get("note") or ""
        role = role_of(note) if note else s["role"]
        t, how = ctx.resolve(s["team"], s["name"], local, around, year=s["start"], national="maybe", until=NOW if s["open"] else s["end"])
        if not t or ctx.teams[t]["kind"] is None or role in ("women", "other sport") or INDOOR.search(note):
            continue
        if how == "link" and (b := namesake(s, t, p, title, ctx, nations)):
            issues.add("manager_spells", mid, b, "team_id", ctx.teams[b]["title"] or ctx.name_of(b), ctx.teams[t]["title"] or ctx.name_of(t), "L" if any(x[0] == b for x in ctx.managed_lists.get(title, ())) else "C", "W", 1)
            t = b
        if role == "manager" and ctx.not_on_list(t, title, p.get("known_as"), s["start"], s["end"]) and not in_charge(t, s["start"], NOW if s["open"] else s["end"] or s["start"]):
            role = "not on the club's list of managers"
            issues.add("manager_spells", mid, t, "managed", "left out", f"{s['start']} to {s['end'] or ''}", "L", "W", 2)
        if role in HEAD:
            heads.append({"team": t, "start": s["start"], "end": s["end"], "open": s["open"], "role": role, "src": {"W"}, "from": None, "to": None, "from_p": None, "to_p": None, "wdl": None})
        else:
            staff.append({"team": t, "name": s["name"], "role": role if role not in ("executive", "coach") else (note or role)[:40], "start": s["start"], "end": s["end"], "open": s["open"]})
    has_box = bool(heads or staff)

    def add(team, start, end, open_, role, src, **more):
        heads.append({"team": team, "start": start, "end": end, "open": open_, "role": role, "src": {src}, "from": None, "to": None, "from_p": None, "to_p": None, "wdl": None, **more})
        return heads[-1]

    def dates(s, f, fp, t, tp):
        if f and (s["from"] is None or fp == "day" and s["from_p"] != "day") and (not s["start"] or abs(_year(f) - s["start"]) <= 1):
            s["from"], s["from_p"] = f, fp
        if t and (s["to"] is None or tp == "day" and s["to_p"] != "day") and (not s["end"] or abs(_year(t) - s["end"]) <= 1):
            s["to"], s["to_p"] = t, tp

    # his own statistics table: exact dates, matches won, drawn and lost
    for r in (p or {}).get("manager_record", []):
        t, how = ctx.resolve(r["team"], r["name"], local, around, year=_year(r["from"]), national="maybe", until=_year(r["to"]))
        if not t or how == "name only" or ctx.teams[t]["kind"] is None:
            continue
        note = (r.get("note") or "").lower()
        if any(w in note for w in ("assistant", "youth", "u1", "u2", "women")):
            continue
        s = _match(heads, t, _year(r["from"]), _year(r["to"]), src="S")
        if not s:
            if any(x["team"] == t and x["start"] and abs(x["start"] - _year(r["from"])) <= 1 for x in staff):
                continue
            s = add(t, _year(r["from"]), _year(r["to"]), r["open"], "caretaker" if "caretaker" in note or "interim" in note else "manager", "S")
        s["src"].add("S")
        dates(s, r["from"], r["from_precision"], r["to"], r["to_precision"])
        w = tuple(r.get(k) for k in ("played", "won", "drawn", "lost"))
        if w[0] is not None and s["wdl"] is None and (None in w or w[1] + w[2] + w[3] == w[0]):
            s["wdl"] = w
    # manager lists and navigation boxes of the clubs
    for t, r in ctx.managed_lists.get(title or mid, ()):
        t = ctx.in_time(t, r["start"], r["end"])
        s = _match(heads, t, r["start"], r["end"], src="L")
        if s:
            s["src"].add("L")
            if r.get("caretaker") and s["role"] == "manager" and (r["end"] or 0) - (r["start"] or 0) <= 1 and "S" not in s["src"]:
                s["role"] = "caretaker"
        else:
            s = add(t, r["start"], r["end"], r["open"], "caretaker" if r.get("caretaker") else "manager", "L")
            same = next((x for x in staff if x["team"] == t and x["start"] and r["start"] and abs(x["start"] - r["start"]) <= 1), None)
            if same and not r.get("caretaker") and OLD_TITLE.search(same["role"]):       # "secretary", "coach": what the club's list calls its manager
                staff.remove(same)
                s["src"].add("W")
        if r.get("from"):
            dates(s, r["from"], r["from_precision"], r["to"], r["to_precision"])
        w = tuple(r.get(k) for k in ("played", "won", "drawn", "lost"))
        if s["wdl"] is None and None not in w and w[1] + w[2] + w[3] == w[0]:
            s["wdl"] = w
    # Wikidata, from both ends: "head coach" on the team, and "coach of" on the person, which by itself may mean any coach
    named = ctx.head_coach_of.get(mid, [])
    said = [(ctx.in_time(ctx.same.get(t, t), as_year(st), as_year(en)), st, en, how) for t, st, en, how, rank in (wd["P6087"] if wd else []) if rank != "deprecated"]
    for t, st, en, how in dict.fromkeys([(*x, "Q3246315") for x in named] + said):
        if t not in ctx.teams or ctx.teams[t]["kind"] is None:
            continue
        job = WD_HEAD.get(how) or ("manager" if how not in WD_STAFF and any(x[0] == t for x in named) else None)
        s = _match(heads, t, as_year(st), as_year(en)) if job or not how or how == "Q41583" else None
        if s:
            s["src"].add("D")
            dates(s, exact(st), "day", exact(en), "day")
        elif not has_box and as_year(st) and job:
            s = add(t, as_year(st), as_year(en), False, job, "D")
            dates(s, exact(st), "day", exact(en), "day")
        elif not has_box and as_year(st):
            staff.append({"team": t, "name": ctx.name_of(t), "role": WD_STAFF.get(how, "coach"), "start": as_year(st), "end": as_year(en), "open": False})
        elif has_box and as_year(st) and job and not any(x["team"] == t for x in staff):
            issues.add("manager_spells", mid, t, "managed", "left out", f"{st[:10]} to {(en or '')[:10]}", "W", "D", 2)
    # match reports since 2012
    for t, r in ctx.tm_managers.get(mid, ()):
        s = _match(heads, t, _year(r["first"]), _year(r["last"])) or next((x for x in heads if x["team"] == t and x["start"] and x["start"] <= _year(r["last"]) and (x["end"] or NOW) >= _year(r["first"])), None)
        if s:
            s["src"].add("T")
            if s["wdl"] is None and r["first"] > "2012-09-15" and s["start"] and s["start"] >= 2012 and ctx.tm_league.get(t):
                s["wdl"] = (r["games"], r["won"], r["drawn"], r["lost"])
        elif r["games"] >= (8 if any(x["team"] == t for x in staff) else 3) and r.get("known", True):          # an assistant who sat there for a game or two while the manager was suspended never had the job
            s = add(t, _year(r["first"]), _year(r["last"]), False, "manager" if r["games"] >= 10 and not any(x["team"] == t for x in staff) else "caretaker", "T")
            s["from"], s["to"], s["from_p"], s["to_p"] = r["first"], r["last"], "month", "month"
        for first, last, games in r.get("seasons", ()) if s else ():      # Jordi Cruyff stood in at Maccabi Tel Aviv in January 2017 and came back as manager that summer
            if games >= 5 and r.get("known", True) and not any(_there(x, first, last) for x in heads if x["team"] == t):
                x = add(t, _year(first), _year(last), False, "manager" if games >= 10 else "caretaker", "T")
                x["from"], x["to"], x["from_p"], x["to_p"] = first, last, "month", "month"
    one_job(heads, ctx, mid, issues)
    for s in heads:
        if s["from"] and s["to"] and s["to"] < s["from"]:
            s["to"], s["to_p"] = None, None
        if s["start"] and s["end"] and s["end"] < s["start"]:
            s["end"] = None
        if s["from"] is None and s["start"]:
            s["from"], s["from_p"] = f"{s['start']}-01-01", "year"
        if s["to"] is None and s["end"] and not s["open"]:
            s["to"], s["to_p"] = f"{s['end']}-01-01", "year"
        if s["from"] and s["to"] and s["to"] < s["from"]:       # same year, one of the two only known as a year
            s["to"], s["to_p"] = s["from"], "year"
        now = ctx.current_manager.get(s["team"])
        s["current"] = bool(s["open"]) and (not now or mid in now)
        if s["open"] and now and mid not in now:
            issues.add("manager_spells", mid, s["team"], "is_current", "no", "yes", "club page", "W", 2)
        if s["current"] and s["to"]:                   # Wikidata has a last day, his page says he is still there
            copied = getattr(ctx, "dump_date", None) or "9999"
            if s["to_p"] == "day" and copied <= s["to"] <= TODAY:
                s["current"] = False                   # he left after our copy of Wikipedia was made
            elif s["to_p"] == "year" and int(s["to"][:4]) >= NOW or s["to"] > TODAY or now:
                if s["to"][:4] < str(NOW):
                    issues.add("manager_spells", mid, s["team"], "end_date", None, s["to"], "W", "D", 1)
                s["to"], s["to_p"] = None, None        # the end of his contract, or a mistake: Diego Simeone "until 2024"
            else:
                s["current"] = False                   # nobody has looked after his page
        groups = len({"A" if c in "WS" else c for c in s["src"]})
        s["confirmed"] = groups >= 2
    heads.sort(key=lambda s: (s["from"] or "9999", s["to"] or "9999"))
    staff.sort(key=lambda s: (s["start"] or 9999, s["end"] or 9999))
    return heads, staff
