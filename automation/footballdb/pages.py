"""Turning one Wikipedia page into plain facts: a person, a club, a national team, a ground or a squad list.

Input is a page record {id, ns, t: title, rev, ts, x: source text}. Output is a dict of simple values; club and team
names stay as article titles here and are matched to ids later, in build.py. No network or database access.
"""
import re

from names import fold as norm
from templates import CLUB_BOX, NATIONAL_BOX, PERSON_BOX, VENUE_BOX
from wikitext import (boxes_around, categories, date, dates, find_templates, height_cm, integer, links, plain, spans, strip_noise, years)

# ---------- people ----------
_DASH = re.compile(r"^\s*(?:-|\u2212|\u2013|\u2012|\u2014|&[mn]dash;)\s*(?=\d)")            # "–12" matches
_LOAN = re.compile(r"\bloans?\b|\bcedido\b|\bon-?loan\b|\bdual[- ]?regist", re.I)
_ROLES = [                                            # first match wins: what a "manager" line really was
    ("assistant", r"assist|\basst|\ba'?s'?s't|\bass(?:it|\.|\b)|\bnumber two\b|\bno\. ?2\b|right[- ]hand|\bassociate|co-?trainer\b"),
    ("goalkeeping coach", r"goalkeep|\bgk\b|\bgoalie|\bgoalk|\bkeepers?\b"),
    ("executive", r"director|president|chair|\bceo\b|general manager|\bgm\b|executive|secretary|co-?ordinator|coordinat|advis|consult|ambassador|sport(?:s|ing)? manager|technical manager|head of|owner|board|administrat|team manager|football manager\)|chief|\bvice\b|\bvp\b|supervis|delegate|team leader|commercial"),
    ("scout", r"scout|recruit|analyst|analysis|observer|opposition"),
    ("coach", r"fitness|physical|physio|conditioning|set[- ]piece|first[- ]team coach|forwards? coach|defen[cs]\w+ coach|attack\w* coach|strik\w+ coach|technical coach|individual|skills? coach|video|\btrainer coach\b|\bstaff\b|\b(?:1st|first) team\b|develop|mental|collaborat|techni|tactic|transition|athletic|therap|massage|strength|specialist|mentor|trainee|\bintern\b|loans? (?:player )?(?:manager|coach)|\bloan player|^\s*(?:senior )?coach\s*$"),
    ("youth", r"youth|academy|junior|juvenil|\bu-?\s?\d\d\b|under[- ]?\d\d|\bcadet|primavera|school|\bcantera|\binfant|berretti|\bboys\b"),
    ("reserves", r"reserve|\bb[- ]team|\bii\b|second team|\b2nd team|amateurs"),
    ("women", r"wom[ae]n|ladies|female|girls|fem[ei]n"),
    ("caretaker", r"care-?\s?tak|carat|interim|\btemporary|\bacting\b|\bint\.|stand[- ]?in|provisional|ad interim|\bc\b"),
    ("other sport", r"indoor|futsal|beach|(?:seven|five|7|5)-a-side"),
    ("player-manager", r"play(?:er|ing)|joint|co-?manager|co-?coach|co-?head|dual"),
]


def role_of(extra):
    """What the bracketed words after a managed club say he was: '(assistant)', '(caretaker)' … No words means head coach."""
    for role, rx in _ROLES if extra else ():
        if re.search(rx, extra, re.I):
            return role
    return "manager"


def _role(label, after_link=False):
    """(role, the words that say so). What follows a linked club counts too: "[[River Plate]] Youth Team"; without a link only brackets do, since the rest is the club's name."""
    extra = " ".join(re.findall(r"\(([^()]*)\)", label)).strip()
    if after_link and not extra:
        extra = re.sub(r"^[\W_]+|[\W_]+$", "", re.sub(r"\(|\)", " ", label))
        if role_of(extra) == "manager":               # a town or a country, nothing about his job
            extra = ""
    elif not after_link and not extra and (m := re.search(r"(?i)\b(?:U-?\s?\d\d|under-?\s?\d\d|youth(?: team)?|reserves?|academy|assistant)\s*$", label)):
        extra = m.group()
    return role_of(extra), extra


def _numbered(d, base):
    """[(number, value)] of clubs1, clubs2 … in order; a bare 'clubs' counts as number 0."""
    out = [(int(m.group(1) or 0), v) for k, v in d.items() if (m := re.fullmatch(base + r"(\d*)", k)) and v]
    return sorted(out)


_NOISE_LINK = re.compile(r"^(?:Loan|Conscription|Military service|Draft|Indoor soccer|Guest|Player-coach|Player-manager|Caretaker|Interim|Assistant|Association football|Football player|Manager|Coach|Trial|On loan|Republic of Korea Auxiliary)", re.I)


def _club(value):
    """The club named in one infobox line: (article title or None, shown name, words in brackets)."""
    found = [(t, lab) for t, lab in links(value) if not _NOISE_LINK.match(t)]
    text = plain(value).strip()
    text = re.sub(r"^[→\->\s⇒➡►↳]+", "", text).strip()
    shown = re.sub(r"\s*\((?:[^()]*)\)\s*$", "", text).strip() if not found else (found[0][1] or found[0][0])
    return (found[0][0] if found else None), shown.strip(" *,;"), text


def _spells(d, prefix):
    """years/clubs/caps/goals quadruples for one part of a career ('' = senior, 'youth', 'college', 'national')."""
    team_key = "nationalteam" if prefix == "national" else prefix + "clubs" if prefix != "college" else "college"
    y, c, g = (dict(_numbered(d, prefix + x)) for x in ("years", "caps", "goals"))
    rows = []
    for n, val in _numbered(d, team_key):
        title, shown, text = _club(val)
        if not title and not re.search(r"[^\W\d_]{2}", shown or ""):
            continue
        s, e, open_ = years(y.get(n, ""))
        raw = plain(val)
        row = {"n": n, "team": title, "name": shown, "start": s, "end": e, "open": open_, "apps": integer(_DASH.sub("", c.get(n, ""))), "goals": integer(g.get(n, ""))}
        if raw.lstrip()[:1] in "→⇒➡►↳" and raw.strip() or _LOAN.search(text):
            row["loan"] = True
        extra = " ".join(re.findall(r"\(([^()]*)\)", text)) if not title or text != shown else ""
        if title:                                     # words outside the link label only
            extra = " ".join(re.findall(r"\(([^()]*)\)", text.replace(shown, "", 1)))
        if extra and not re.fullmatch(r"(?i)\s*(?:on )?loan\s*", extra):
            row["note"] = extra[:80]
        rows.append(row)
    return rows


def _manager_spells(d):
    clubs = _numbered(d, "managerclubs") or _numbered(d, "managerclub")
    y = dict(_numbered(d, "manageryears"))
    out = []
    for n, val in clubs:
        title, shown, text = _club(val)
        if not title and not re.search(r"[^\W\d_]{2}", shown or ""):
            continue
        role, extra = _role(text.replace(shown, "", 1), True) if title else _role(text)
        for s, e, open_ in spans(y.get(n, "")) or [(None, None, False)]:       # "1996, 2006–2009" is two spells
            out.append({"n": n, "team": title, "name": shown, "start": s, "end": e, "open": open_, "role": role, **({"note": extra[:80]} if extra else {})})
    return out


def base_title(t):
    """'Dick Smith (footballer, died 1909)' -> 'Dick Smith'"""
    return re.sub(r"\s*\([^()]*\)\s*$", "", t).strip() or t


_PARTICLES = {"van", "von", "de", "der", "den", "da", "do", "dos", "das", "di", "del", "della", "la", "le", "el", "al", "bin", "ben", "ten", "ter", "af", "av", "du", "zu", "'t", "d'", "of", "e", "y", "st.", "st", "mac", "o'"}


def split_name(shown, sortkey):
    """(first, last) of the name people know, using the page's sort key: 'Kocsis, Sandor' + 'Sándor Kocsis' -> ('Sándor', 'Kocsis').
    One-word names go in last: ('', 'Ronaldinho')."""
    words = shown.split()
    if len(words) < 2:
        return "", shown
    last = norm(sortkey.split(",")[0]).split() if sortkey and "," in sortkey else []
    n = [norm(w) for w in words]
    if last:
        joined = " ".join(last)
        for size in range(1, len(words)):             # surname at the end (Western order)
            if " ".join(n[-size:]) == joined:
                cut = len(words) - size
                while cut > 1 and words[cut - 1].lower() in _PARTICLES and words[cut - 1][:1].islower():
                    cut -= 1
                return " ".join(words[:cut]), " ".join(words[cut:])
        for size in range(1, len(words)):             # surname first (Korean, Chinese, Hungarian order)
            if " ".join(n[:size]) == joined:
                return " ".join(words[size:]), " ".join(words[:size])
    if sortkey and "," not in sortkey and norm(sortkey) == norm(shown):
        return "", shown                              # filed under the whole name: a nickname such as 'Dani Alves' is not, 'Juninho Paulista' is
    cut = len(words) - 1
    while cut > 1 and words[cut - 1].lower() in _PARTICLES:
        cut -= 1
    return " ".join(words[:cut]), " ".join(words[cut:])


POSITIONS = [("Goalkeeper", r"goal-?\s?keep|\bgk\b|\bkeeper|goalie"),
             ("Defender", r"defen[dcs]|full-?\s?back|cent(?:re|er)[- ]?(?:half|back)|(?:left|right|wing|half|half-)\s?-?back|sweeper|libero|stopper|\bcb\b|\blb\b|\brb\b|\bdf\b|\bback\b|central back|wingback|wing half"),
             ("Midfielder", r"mid-?\s?field|playmaker|play-?maker|\bmf\b|\bdm\b|\bcm\b|\bam\b|half-?back|wing[- ]half|\bhalf\b|enganche|regista|trequartista|volante|number 10"),
             ("Forward", r"forward|striker|winger|cent(?:re|er)[- ]forward|attack|\bfw\b|\bst\b|inside|outside|second striker|\bwing\b|poacher|\bcf\b|left wing|right wing")]


def positions(text):
    """The broad positions named in the infobox, in the order they are written."""
    t = plain(text).lower()
    t = re.sub(r"wing[- ]?half|half[- ]back", "midfielder", t)      # pre-war wing halves played in midfield
    t = re.sub(r"wing[- ]?backs?", "defender", t)
    t = re.sub(r"attacking[- ]mid", "mid", t)
    t = re.sub(r"defensive mid", "mid", t)
    found = []
    for name, rx in POSITIONS:
        if m := re.search(rx, t):
            found.append((m.start(), name))
    return [n for _, n in sorted(found)]


_BACK, _MID = r"(?:full[- ]?)?backs?\b", r"mid-?\s?field(?:er)?s?\b"
ROLES = [("Goalkeeper", r"goal-?\s?keep\w*|\bgk\b|\bkeeper|goalie"),
         ("Left wing-back", r"left[- ]?wing[- ]?backs?\b|\blwb\b"), ("Right wing-back", r"right[- ]?wing[- ]?backs?\b|\brwb\b"), ("Wing-back", r"\bwing[- ]?backs?\b|\bwb\b"),
         ("Left-back", rf"left[- ]?{_BACK}|left(?: side)?[- ](?:sided )?defender|\blb\b"), ("Right-back", rf"right[- ]?{_BACK}|right(?: side)?[- ](?:sided )?defender|\brb\b"),
         ("Centre-back", r"cent(?:re|er|ral)[- ]?backs?\b|cent(?:re|er|ral)[- ]?defen[dcs]\w*|\bcb\b|stopper"), ("Centre half", r"cent(?:re|er)[- ]?hal(?:f|ves)\b(?:[- ]?backs?\b)?"),
         ("Full-back", r"\bfull[- ]?backs?\b|\bfb\b"), ("Sweeper", r"sweeper|libero"),
         ("Defensive midfielder", rf"(?:defen[cs]ive|holding)[- ]?{_MID}|\bc?dm\b|volante|anchor"), ("Attacking midfielder", rf"(?:attacking|attack|offensive)[- ]?{_MID}|\bc?am\b|play-?\s?maker|enganche|trequartista"),
         ("Central midfielder", rf"cent(?:re|er|ral)[- ]?{_MID}|\bcm\b|regista"), ("Left midfielder", rf"left[- ]?(?:sided )?{_MID}|\blm\b"), ("Right midfielder", rf"right[- ]?(?:sided )?{_MID}|\brm\b"),
         ("Wide midfielder", rf"(?:wide|wing)[- ]?{_MID}"), ("Left half", r"left[- ](?:wing[- ])?half\b(?:[- ]?backs?\b)?"), ("Right half", r"right[- ](?:wing[- ])?half\b(?:[- ]?backs?\b)?"),
         ("Wing half", r"\bwing[- ]?hal(?:f|ves)\b(?:[- ]?backs?\b)?"), ("Half-back", r"\bhalf[- ]?backs?\b"),
         ("Left winger", r"left[- ]?wing(?:er)?s?\b|\blw\b"), ("Right winger", r"right[- ]?wing(?:er)?s?\b|\brw\b"), ("Winger", r"\bwing(?:er)?s?\b"),
         ("Outside left", r"outside[- ]left"), ("Outside right", r"outside[- ]right"), ("Outside forward", r"outside[- ]forward"),
         ("Inside left", r"inside[- ]left"), ("Inside right", r"inside[- ]right"), ("Inside forward", r"inside[- ]forward"),
         ("Second striker", r"(?:secondary|second|support(?:ing)?)[- ](?:striker|forward)s?\b|\bss\b"), ("Striker", r"strikers?\b|cent(?:re|er|ral)[- ]?forwards?\b|\bst\b|\bcf\b")]
ROLE_IS = {"Goalkeeper": ("Goalkeeper",), **{r: ("Defender",) for r in ("Left-back", "Right-back", "Centre-back", "Full-back", "Sweeper")}, **{r: ("Defender", "Midfielder") for r in ("Left wing-back", "Right wing-back", "Wing-back", "Centre half")},
           **{r: ("Midfielder",) for r in ("Defensive midfielder", "Attacking midfielder", "Central midfielder", "Left midfielder", "Right midfielder", "Wide midfielder", "Left half", "Right half", "Wing half", "Half-back")},
           **{r: ("Forward", "Midfielder") for r in ("Left winger", "Right winger", "Winger", "Outside left", "Outside right", "Outside forward")}, **{r: ("Forward",) for r in ("Inside left", "Inside right", "Inside forward", "Second striker", "Striker")}}
_ROLE = re.compile("|".join(f"(?P<r{i}>{rx})" for i, (_, rx) in enumerate(ROLES)))
_SIDES = re.compile(r"\b(left|right)[- ]?(?:/|,|&|and|or)[- ]?(left|right)[- ]?((?:wing[- ]?)?(?:full[- ]?)?backs?\b|wing(?:er)?s?\b|mid-?field(?:er)?s?\b|half\b)")


def roles(text, broad=None):
    """The exact positions named in the infobox, each under one name: "Left back/CB" -> ["Left-back", "Centre-back"]. "Defender" alone says none. broad: the positions he counts as; a role that fits none of them is left out."""
    t = re.sub(r"[‐‑‒–—−]", "-", plain(text or "").lower()).replace(" / ", "/")
    t = _SIDES.sub(r"\1 \3, \2 \3", t)
    found = dict.fromkeys(ROLES[int(m.lastgroup[1:])][0] for m in _ROLE.finditer(t))
    return [r for r in found if r != "Goalkeeper" and (broad is None or set(ROLE_IS[r]) & set(broad))]


_CATEGORY = re.compile(r"\[\[\s*[Cc]ategory\s*:[^\]]*\]\]")
_ANY_CLUB = set("football soccer club clube clubs united city town sporting sport sports athletic atletico real deportivo deportes racing union association futbol futebol calcio associazione sociedad sociedade esporte esportivo sportive".split())


def unnamed(spells, text):
    """Marks the clubs of the career box that the rest of the page never names, not even in part. "Barcelona, 2006–07, 37 matches" with nothing about it in the text may be somebody's joke."""
    words = None
    for s in spells:
        mine = {w for x in (base_title(s["team"] or ""), s["name"] or "") for w in norm(x).split()}
        mine = {w for w in mine if len(w) > 3 and w not in _ANY_CLUB} or mine
        if words is None:
            words = set(norm(plain(text)).split())
        if mine and not mine & words:
            s["quiet"] = True
    return spells


_PERSONAL = {"birthdate": ("dateofbirth", "born"), "birthplace": ("placeofbirth", "cityofbirth"), "deathdate": ("dateofdeath", "died"), "birthname": (), "height": ()}


def read_person(page):
    """Everything the infobox, categories and footer templates say about a player or manager; None if there's no such infobox."""
    x = strip_noise(page["x"])
    boxes = find_templates(x, PERSON_BOX)
    cats = categories(x)
    if not boxes:
        return None
    d = {}
    for _, more, _, _ in boxes:                       # a few pages split the career over two boxes
        for k, v in more.items():
            if v and not d.get(k):
                d[k] = v
    around = boxes_around(x, boxes[0][2], boxes[0][3])
    for k, others in _PERSONAL.items():               # Platini, Weah and Shevchenko: the box of the politician holds the birth place
        says = (lambda v: date(v)[0]) if k.endswith("date") else plain
        if not says(d.get(k) or ""):
            d[k] = next((v for o in (k, *others) for v in (d.get(o), around.get(o)) if v and says(v)), d.get(k) or "")
    dob, prec = date(d.get("birthdate", ""))
    dod, dod_prec = date(d.get("deathdate", ""))
    if not dob:                                       # {{death date and age|died…|born…}} also holds the birth date
        dob, prec = date(d.get("deathdate", ""), 1)
    if not dob:
        for c in cats:
            if m := re.fullmatch(r"(\d{4}) births", c):
                dob, prec = f"{m.group(1)}-01-01", "year"
    sort = re.search(r"\{\{\s*DEFAULTSORT\s*[:|]\s*([^{}\n]+)\}\}", x, re.I)
    shown = base_title(page["t"])
    names = [s for s in plain(d.get("name", ""), keep_lines=True).split("\n") if s]
    first, last = split_name(shown, sort.group(1).strip() if sort else "")
    end = max((b[3] for b in boxes), default=0)
    lead = plain(x[end:end + 1500])[:400]
    p = {"page_id": page["id"], "title": page["t"], "rev": page["rev"], "ts": page["ts"], "known_as": shown, "first": first, "last": last,
         "box_name": names[0] if names else None, "full_name": plain(d.get("fullname", "")) or plain(d.get("birthname", "")) or None,
         "sort": sort.group(1).strip() if sort else None, "dob": dob, "dob_precision": prec, "birth_place": plain(d.get("birthplace", "")) or None,
         "birth_links": [t for t, _ in links(d.get("birthplace", ""))][:4],
         "dod": dod, "dod_precision": dod_prec, "height": height_cm(d.get("height", "")), "position_text": plain(d.get("position", ""))[:120] or None,
         "positions": positions(d.get("position", "")), "youth": _spells(d, "youth"), "college": _spells(d, "college"), "senior": _spells(d, ""),
         "national": _spells(d, "national"), "managed": _manager_spells(d), "current": _club(d["currentclub"])[:2] if d.get("currentclub") else None,
         "number": integer(d.get("clubnumber", "")), "total_apps": integer(d.get("totalcaps", "")), "total_goals": integer(d.get("totalgoals", "")),
         "club_update": date(d.get("clubupdate", "") or d.get("pcupdate", ""))[0], "nat_update": date(d.get("nationalteamupdate", "") or d.get("ntupdate", ""))[0],
         "cats": cats, "lead": lead, "templates": footer_templates(x[end:])}
    unnamed(p["senior"], _CATEGORY.sub("", x[:boxes[0][2]] + " " + x[end:]))
    return p


_TPL = re.compile(r"\{\{\s*([^{}|\n<>#:]{3,90}?)\s*(?=[|}\n])")


def footer_templates(x):
    """Names of the navigation boxes at the foot of a page: '… squad 1994 FIFA World Cup', 'AC Milan managers' …"""
    out = []
    for m in _TPL.finditer(x):
        n = re.sub(r"\s+", " ", m.group(1).replace("_", " ")).strip()
        if re.search(r"squad|managers|head coaches|coaches|winners|scorers|of the year|ballon|golden|hall of fame|award", n, re.I) and not re.match(r"(?i)cite|fs |nat fs|football squad (?:player|start|end|mid)|medal", n):
            out.append(n[:1].upper() + n[1:])
    return list(dict.fromkeys(out))


# ---------- clubs and national teams ----------
def _first(d, *keys):
    for k in keys:
        if d.get(k) and plain(d[k]):
            return d[k]
    return ""


def _colour(v):
    v = plain(v or "").strip("# ").upper()
    return "#" + v if re.fullmatch(r"[0-9A-F]{6}", v) else "#" + "".join(c * 2 for c in v) if re.fullmatch(r"[0-9A-F]{3}", v) else None


_NO_NICKNAME = re.compile(r"\d|^(?:since|until|till|from|former|formerly|before|after|as|used|by|among|official|officially|unofficial|unofficially|mainly|informal|informally|old|new|during|for|in|short|abbreviat\w*|women|men|women's|men's|pejorative|derogatory|disputed|historical|rarely|sometimes|also|see|e\.g|i\.e|plural|singular|mostly|now|no longer|both|local|common|commonly)\b|^(?:supporters?|fans|ultras|players?|team|club|nickname|AFL)$|\bis\b", re.I)
_MEANING = re.compile(r"^\W*(?:(?:lit(?:erally|eral)?|meaning|means|translat\w*(?: (?:as|to))?|in english|english|transl?|tr|eng|en)\b\W*)+", re.I)


def split_names(value):
    """Nicknames as a list: line breaks, commas, slashes and 'or' separate them. A translation in brackets is a nickname too: "Les Lions Indomptables (The Indomitable Lions)"."""
    out, meant = [], []
    for line in plain(value, keep_lines=True).split("\n"):
        for part in re.split(r"\s*[,;/•·]\s*|\s+or\s+", re.sub(r"\([^()]*\)", "", line)):
            part = part.strip(" \"'“”‘’«»*.")
            if 1 < len(part) <= 50:
                out.append(part)
        for inner in re.findall(r"\(([^()]*)\)", line):
            inner = _MEANING.sub("", inner)
            several = re.split(r"\s*[,;/•·]\s*|\s+or\s+", inner)
            for part in several if all(re.match(r"\W*the\b", x, re.I) for x in several) else re.split(r"\s*[;/•·]\s*|\s+or\s+", inner):    # "The Reds, The Devils" are two, "The Yellow, Red & Blue" is one
                part = part.strip(" \"'“”‘’«»*.,:-–—")
                if 2 < len(part) <= 50 and len(re.findall(r"[A-Za-zÀ-ɏ]", part)) >= 0.6 * len(part) and not _NO_NICKNAME.search(part):
                    meant.append(part)
    return list(dict.fromkeys(out))[:12] + [x for x in dict.fromkeys(meant) if x not in out][:12]


CLUB_CAT = re.compile(r"^(?:defunct |former |men's |amateur |association |professional |semi-professional )*(?:football|soccer) clubs (?:in|established|disestablished)|^(?:football|soccer) clubs in", re.I)
GROUND_CAT = re.compile(r"^(?:defunct |former |multi-purpose )*(?:association )?(?:football|soccer) (?:venues|stadiums|grounds) (?:in|completed)|^(?:UEFA Euro|FIFA World Cup|Premier League|English Football League|La Liga|Serie A|Bundesliga|Ligue 1|Eredivisie) .*(?:stadiums|venues)$", re.I)


def without_box(x, cats, wanted):
    """A page with no box of the right kind still counts when its categories say what it is. Returns the box list the readers expect: empty values, and the text after any other box."""
    if not any(wanted.search(c) for c in cats):
        return None
    other = find_templates(x, r"infobox")
    return [("", {k: v for k, v in other[0][1].items() if k in ("name", "location", "capacity", "seatingcapacity", "opened", "closed", "surface", "owner", "founded")}, other[0][2], other[0][3])] if other else [("", {}, 0, 0)]


def _year_from(cats, words, pick=min):
    years = [m.group(1) for c in cats if (m := re.search(words, c, re.I))]
    return (pick(years) + "-01-01", "year") if years else (None, None)


def read_club(page):
    x = strip_noise(page["x"])
    cats = categories(x)
    boxes = find_templates(x, CLUB_BOX) or (without_box(x, cats, CLUB_CAT) if not re.match(r"(?i)list of|.* in european football|.*\brivalry\b|.*\bleague\b|.*\bcup\b", page["t"]) else None)
    if not boxes:
        return None
    d = boxes[0][1]
    born, died = dates(_first(d, "founded", "established")), dates(_first(d, "dissolved", "defunct"))
    founded, f_prec = born[0] if born else _year_from(cats, r"clubs established in (\d{4})")
    defunct = any(re.match(r"(?i)defunct|former .*(?:football|soccer) clubs", c) for c in cats)
    gone, g_prec = max(died) if died else _year_from(cats, r"clubs disestablished in (\d{4})", max) if defunct else (None, None)
    if gone and any(b[0] > gone for b in born):       # closed, then founded again
        gone = g_prec = None
    all_starts = sorted({b[0] for b in born} | {y for y in [_year_from(cats, r"clubs established in (\d{4})")[0]] if y})
    ground = _first(d, "ground", "stadium")
    mgr = _first(d, "manager", "coach", "headcoach", "mgr")
    names = [s for s in plain(d.get("clubname", "") or d.get("name", ""), keep_lines=True).split("\n") if s]
    return {"page_id": page["id"], "title": page["t"], "rev": page["rev"], "ts": page["ts"], "name": names[0] if names else base_title(page["t"]),
            "full_name": plain(d.get("fullname", "")) or None, "short_name": plain(d.get("shortname", "")) or None, "nicknames": split_names(d.get("nickname", "")),
            "founded": founded, "founded_precision": f_prec, "founded_all": all_starts, "dissolved": gone, "dissolved_precision": g_prec, "defunct": defunct,
            "grounds": links(ground)[:4], "ground_text": plain(ground, True)[:160] or None, "capacity": integer(d.get("capacity", "")),
            "managers": links(mgr)[:3], "manager_text": plain(mgr)[:120] or None, "manager_title": plain(d.get("mgrtitle", "") or d.get("managertitle", ""))[:60] or None,
            "owner": plain(d.get("owner", ""))[:160] or None, "chairman": plain(d.get("chairman", "") or d.get("president", ""))[:120] or None,
            "league_raw": d.get("league", "")[:160], "league": (links(d.get("league", "")) or [[None, plain(d.get("league", ""))[:80] or None]])[0], "season_page": plain(d.get("current", ""))[:80] or None,
            "home_shirt": _colour(d.get("body1")), "home_shorts": _colour(d.get("shorts1")), "home_socks": _colour(d.get("socks1")),
            "website": re.sub(r"^https?://", "", plain(d.get("website", "")))[:120] or None, "cats": cats, "lead": plain(x[boxes[0][3]:boxes[0][3] + 1500])[:400],
            "templates": footer_templates(x[boxes[0][3]:]), "stub_box": len(d) < 3}


def read_national(page):
    x = strip_noise(page["x"])
    boxes = find_templates(x, NATIONAL_BOX)
    if not boxes:
        return None
    d = boxes[0][1]
    conf = _first(d, "confederation")
    code = plain(d.get("fifatrigramme", "")).strip()
    return {"page_id": page["id"], "title": page["t"], "rev": page["rev"], "ts": page["ts"], "name": plain(d.get("name", "")) or base_title(page["t"]),
            "nicknames": split_names(d.get("nickname", "")), "association": plain(d.get("association", ""))[:120] or None, "fifa_code": code if re.fullmatch(r"[A-Z]{3}", code) else None,
            "confederation": next((c for c in ("UEFA", "CONMEBOL", "CONCACAF", "CAF", "AFC", "OFC") if re.search(rf"\b{c}\b", plain(conf) + " " + conf)), None),
            "coach": links(_first(d, "coach", "headcoach", "manager"))[:2], "captain": links(d.get("captain", ""))[:2], "grounds": links(_first(d, "homestadium", "stadium"))[:3],
            "most_caps": plain(d.get("mostcaps", ""))[:120] or None, "top_scorer": plain(d.get("topscorer", ""))[:120] or None,
            "first_game": date_first(d.get("firstgame", "")), "home_shirt": _colour(d.get("body1")), "home_shorts": _colour(d.get("shorts1")), "home_socks": _colour(d.get("socks1")),
            "cats": categories(x), "lead": plain(x[boxes[0][3]:boxes[0][3] + 1500])[:400], "templates": footer_templates(x[boxes[0][3]:])}


def date_first(v):
    ys = re.findall(r"\b(1[89]\d\d|20\d\d)\b", plain(v))
    return int(ys[-1]) if ys else None


# ---------- grounds ----------
def _span(text):
    """The years in brackets after a tenant or former name: '(1998–present)' -> (1998, None, True)."""
    m = re.findall(r"\(([^()]*\d{4}[^()]*)\)", text)
    return years(m[-1]) if m else (None, None, False)


def read_venue(page):
    x = strip_noise(page["x"])
    cats = categories(x)
    boxes = find_templates(x, VENUE_BOX) or (without_box(x, cats, GROUND_CAT) if not re.match(r"(?i)list of|.*\bseason\b", page["t"]) else None)
    if not boxes:
        return None
    d = boxes[0][1]
    opened, o_prec = date(_first(d, "opened", "built", "inaugurated"))
    if not opened:
        opened, o_prec = _year_from(cats, r"(?:venues|stadiums|grounds) (?:completed|built|established) in (\d{4})")
    closed, c_prec = date(_first(d, "closed", "demolished"))
    demolished, _ = date(d.get("demolished", ""))
    tenants = []
    raw = _first(d, "tenants", "tenant")
    lines = [ln for ln in re.split(r"<\s*/?\s*br\s*/?\s*>|\n|\{\{\s*(?:ubl|unbulleted list|plainlist|hlist|flatlist)\s*\||(?<=\}\})\s*,", raw, flags=re.I) if ln.strip()]
    for ln in lines:
        for piece in re.split(r"(?<=\))\s*,\s*(?=\[\[)|\|(?=\s*\[\[)", ln):
            s, e, o = _span(plain(piece))
            for t, lab in links(piece)[:3]:
                tenants.append({"team": t, "name": lab, "start": s, "end": e, "open": o})
    former = []
    for ln in plain(_first(d, "formernames", "formername"), keep_lines=True).split("\n"):
        nm = re.sub(r"\s*\([^()]*\)\s*", " ", ln).strip(" ,;")
        if 2 < len(nm) <= 80:
            s, e, _ = _span(ln)
            former.append((nm, s, e))
    c = re.search(r"\{\{\s*coord\s*\|([^{}]*)\}\}", x, re.I)
    seats = plain(d.get("seatingcapacity", "") or d.get("capacity", ""), keep_lines=True)
    if not boxes[0][0] and not seats:                 # no box: "It has a capacity of 6,984"
        m = re.search(r"(?i)\b(?:capacity (?:of|is|was)|holds?|seats|accommodates?|seating for)\s+(?:\w+\s+){0,3}?(\d{1,3}(?:,\d{3})+|\d{3,6})\b|\b(\d{1,3}(?:,\d{3})+|\d{3,6})(?:-seat|\s+(?:seats|people|spectators|capacity))", plain(x[boxes[0][3]:][:6000]))
        seats = (m.group(1) or m.group(2)) if m else ""
    return {"page_id": page["id"], "title": page["t"], "rev": page["rev"], "ts": page["ts"], "name": (plain(d.get("name", "") or d.get("stadiumname", ""), keep_lines=True).split("\n")[0] or base_title(page["t"])),
            "full_name": plain(d.get("fullname", ""))[:160] or None, "nicknames": split_names(d.get("nickname", "")), "former": former[:12], "location": plain(_first(d, "location", "address"))[:200] or None,
            "location_links": [t for t, _ in links(_first(d, "location"))][:4], "coords": coordinates(c.group(1)) if c else None, "capacity": venue_capacity(seats), "capacity_most": max(_seats(seats), default=None), "capacity_text": seats.replace("\n", "; ")[:200] or None,
            "opened": opened, "opened_precision": o_prec, "closed": closed, "closed_precision": c_prec, "demolished": demolished, "surface": plain(d.get("surface", ""))[:120] or None,
            "owner": plain(d.get("owner", ""))[:120] or None, "architect": plain(d.get("architect", ""))[:160] or None, "record_attendance": venue_capacity(re.sub(r"\([^()]*\)", "", plain(d.get("recordattendance", ""), keep_lines=True))),
            "record_attendance_text": plain(d.get("recordattendance", ""))[:200] or None, "tenants": tenants[:25], "cats": cats, "lead": plain(x[boxes[0][3]:boxes[0][3] + 1500])[:400]}


def _seats(line):
    n = [int(re.sub(r"\D", "", m)) for m in re.findall(r"(?<![\d.])\d{1,3}(?:[, ]\d{3})+|(?<![\d.])\d{3,6}\b", line)]
    return [v for v in n if 100 <= v <= 250000 and not 1850 <= v <= 2035]


def venue_capacity(text):
    """The football capacity when several are listed, the newest when they come with years, otherwise the first believable number."""
    best, dated, plain_first = None, [], None
    for ln in text.split("\n"):
        n = _seats(ln)
        y = re.search(r"\(\s*(\d{4})(?:\s*[–-]\s*(\d{4}|present|now)?)?[^()]*\)", ln)
        if n and y:
            dated.append((9999 if re.search(r"(?i)present|now", y.group()) or re.search(r"[–-]\s*\)", y.group()) else int(y.group(2) or y.group(1)), n[0]))
        if n and plain_first is None:
            plain_first = not y                       # today's figure on top, its history below
    if len(dated) > 1 and not plain_first:
        return max(dated, key=lambda d: d[0])[1]
    for ln in text.split("\n"):
        n = _seats(ln)
        if not n:
            continue
        if re.search(r"football|soccer", ln, re.I) and not re.search(r"american|college|gridiron|\bnfl\b", ln, re.I):
            return n[0]
        best = best or n[0]
    return best


def coordinates(args):
    """{{coord|51|33|18|N|0|6|30|W}} or {{coord|51.5|-0.1}} -> (lat, lon)"""
    a = [s.strip() for s in args.split("|") if s.strip()]
    a = [s for s in a if re.fullmatch(r"-?\d+(?:\.\d+)?|[NSEW]", s)]
    try:
        ns = next((i for i, s in enumerate(a) if s in "NS"), None)
        if ns is None:
            lat, lon = float(a[0]), float(a[1])
        else:
            ew = next(i for i, s in enumerate(a) if s in "EW")
            dms = lambda p: sum(float(v) / 60 ** i for i, v in enumerate(p[:3]))
            lat = dms(a[:ns]) * (-1 if a[ns] == "S" else 1)
            lon = dms(a[ns + 1:ew]) * (-1 if a[ew] == "W" else 1)
    except (ValueError, IndexError, StopIteration):
        return None
    return (round(lat, 5), round(lon, 5)) if -90 <= lat <= 90 and -180 <= lon <= 180 else None
