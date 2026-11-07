"""Cleaning rules shared by every source. Pure functions, so they're unit-tested offline (test_clean.py)."""
import re, unicodedata

SPECIAL = {"ø": "o", "ł": "l", "ß": "ss", "æ": "ae", "œ": "oe", "đ": "d", "ð": "d", "þ": "th", "ı": "i", "ħ": "h"}
STRIP = {"fc", "afc", "cf", "sc", "the", "vs", "v", "versus"}


def norm(s):
    """Same normalisation the game uses to compare names."""
    s = "".join(SPECIAL.get(c, c) for c in str(s or "").lower())
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " and ")
    s = re.sub(r"['’`.]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    parts = s.split()
    kept = [w for w in parts if w not in STRIP]
    return " ".join(kept or parts)


def clean_name(label, enwiki=None, fallback=None):
    """Display name: Wikidata label, else the Wikipedia title without '(footballer, born 1990)', else the other source's name.
    Returns None when nothing usable exists (the record is then dropped as a null)."""
    # Wikipedia's title first: it's reviewed more closely than Wikidata's label ("Andrcu Onana", "João Moutinh0")
    for cand in ((enwiki or "").replace("_", " "), label, fallback):
        if not cand:
            continue
        c = re.sub(r"\s*\(.*?\)\s*$", "", str(cand)).strip()
        if not c or re.fullmatch(r"Q\d+", c) or re.search(r"\d", c):
            continue
        return c
    return None


def clean_team_label(s):
    s = re.sub(r"\s*\(.*?\)\s*$", "", s or "").strip()
    s = re.sub(r"\s+(A\.F\.C\.|F\.C\.|AFC|FC)$", "", s)
    return re.sub(r"\s+(men's\s+)?national\s+(association\s+)?(football|soccer)\s+team$", "", s, flags=re.I).strip()


def to_int(x):
    try:
        n = int(float(x))
        return n if n >= 0 else None
    except (TypeError, ValueError):
        return None


def year(x):
    m = re.match(r"^[+-]?(\d{4})", str(x or ""))
    return int(m.group(1)) if m else None


class Membership:
    """One person at one team, merged across sources."""
    __slots__ = ("person", "team", "src", "apps", "goals", "start", "end", "flags", "youth")

    def __init__(self, person, team):
        self.person, self.team = person, team
        self.src, self.apps, self.flags, self.goals = set(), {}, set(), {}
        self.start = self.end = None
        self.youth = False

    def add(self, source, apps=None, start=None, end=None, goals=None):
        self.src.add(source)
        g = to_int(goals)
        if g is not None:
            self.goals[source] = self.goals.get(source, 0) + g if source == "wd" else max(g, self.goals.get(source, 0))
        a = to_int(apps)
        if a is not None:
            self.apps[source] = max(a, self.apps.get(source, 0)) if source != "wd" else self.apps.get(source, 0) + a
        s, e = year(start), year(end)
        if s and (not self.start or s < self.start):
            self.start = s
        if e and (not self.end or e > self.end):
            self.end = e

    @property
    def confidence(self):
        return len(self.src)

    def check(self):
        """Error flags. A flagged membership stays in the database but isn't answer-ready."""
        self.flags.clear()
        if self.start and self.end and self.start > self.end:
            self.flags.add("dates_reversed")
        if self.src == {"wd"} and self.apps.get("wd") == 0:
            self.flags.add("zero_apps_one_source")      # listed by Wikidata with 0 appearances and nobody else agrees: usually academy-only
        if self.youth:
            self.flags.add("no_first_team_games_since_2012")   # see build.py: academy-only players
        if self.src == {"tm"} and not self.apps.get("tm"):
            self.flags.add("tm_transfer_only")          # Transfermarkt shows a transfer in but no game for the club
        return self.flags

    @property
    def answer_ready(self):
        return not self.flags


def merge_people(records):
    """records: dicts with at least qid and/or tm. Merges duplicates of the same person; returns (people, conflicts).
    Same Wikidata id = same person. A Transfermarkt id pointing at two Wikidata ids is a conflict (kept apart, logged)."""
    by_qid, conflicts, tm_owner = {}, [], {}
    for r in records:
        key = r.get("qid") or ("tm:" + str(r["tm"]) if r.get("tm") else None)
        if not key:
            continue
        cur = by_qid.setdefault(key, {})
        for k, v in r.items():
            if v not in (None, "", []) and cur.get(k) in (None, "", []):
                cur[k] = v
        if r.get("tm") and r.get("qid"):
            o = tm_owner.setdefault(str(r["tm"]), r["qid"])
            if o != r["qid"]:
                conflicts.append((str(r["tm"]), o, r["qid"]))
    return by_qid, conflicts
