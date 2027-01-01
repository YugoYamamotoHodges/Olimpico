"""Step 5: put everything together into one relational database.

usage: python build.py --facts FACTS --pages PAGES --wikidata wikidata.sqlite --transfermarkt tm.sqlite --register-people reep_people.csv --register-teams reep_teams.csv --out football.db
       [--previous OLD.db] [--corrections corrections.csv]
"""
import argparse
import csv
import datetime
import functools
import gc
import glob
import multiprocessing
import os
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict

import adjust
import db
import leagues
import standings
import totals
from coaches import managing, namesakes_on_a_list, no_longer_in_charge
from context import SIDE, Context
from names import ONE_NAME, fold, korean_name, near_dates, norm, person_name, same_man, spelt_alike
from pages import base_title, positions, roles, split_name
from people import (CAT_POSITION, INDOOR, NOT_REAL, NOW, SMALL_GAME, TM_POSITION, WD_POSITION, WD_WING, Issues, add_up, career, clean_goals, doubtful_keeper, judge, scores_too_often, split_states, to_int, vote, with_state)
from tables import SEASON, season_of
from teams import BRITISH, OLD_STATE, ONCE_A_CLUB, PARTS, UK, WOMEN, Wiki, as_year, country_from_cats, iso_date, one_market, uk_nation, written_ground
from titles import CALENDAR, NO_WIKIDATA, ONLY_A_NAME, ONLY_TRANSFERMARKT, SEASON_NOW, ShortIds, name_id, read_file
from wikitext import neat

START = time.time()
FEMALE = ("Q6581072", "Q1052281", "Q43445")
_NEUTRAL_BOX = re.compile(r"(?i)football (?:official|biography)|soccer|\bCOA\b|medal|module|embed|emblem|korean name|chinese")      # boxes that don't say what somebody does for a living
_WOMAN_CAT = re.compile(r"(?i)women's (?:association )?foot|women's soccer|female (?:association )?foot|women's international foot|Women's Super League|NWSL|\bW\.?F\.?C\.? players|Damallsvenskan|Frauen|women's footballers|\(women\) players|\bLadies\b")
_WOMAN_PLAYER = re.compile(r"(?i)sportswomen|women's (?:association )?footballers|women's soccer players|women's (?:international|association football (?:goalkeepers|defenders|midfielders|forwards|fullbacks|wingers))|female (?:players|association footballers)|\(women\) players|women players")
_MAN_CAT = re.compile(r"(?i)\bmen's (?:association )?foot|\bmen's soccer|\bmen's international foot")
_FOOTBALLER = re.compile(r"(?i)footballers(?! who switched)|soccer players|association football (?:goalkeepers|defenders|midfielders|forwards|players(?! not categori[sz]ed)|wingers|fullbacks|central defenders|sweepers)|FIFA World Cup players")
# categories that name somebody's country: "English men's footballers", "Men's footballers from Georgia (country)", "England men's under-21 international footballers", "English football managers". A club's have no "men's": "S.L. Benfica footballers"
_NATION_CATS = [re.compile(r"^(.+?) (?:expatriate )?men's (?:association )?(?:footballers|soccer players)$"), re.compile(r"(?i)^(?:expatriate )?(?:men's )?(?:association )?(?:footballers|soccer players|football managers) from (.+)$"),
                re.compile(r"^(.+?) (?:pre-\d{4} )?men's (?:[\w'-]+ )*?international (?:footballers|soccer players)$"), re.compile(r"^(.+?) (?:expatriate )?(?:association )?(?:football|soccer) (?:managers|coaches)$")]
_BRITISH = re.compile(r"^(?:\d\d(?:th|st)-century )?(English|Scottish|Welsh)\b|\bfrom (Northern Ireland)$")


# Transfermarkt's league codes and the matching Wikipedia pages
TM_LEAGUES = {"GB1": "Premier League", "ES1": "La Liga", "IT1": "Serie A", "L1": "Bundesliga", "FR1": "Ligue 1", "NL1": "Eredivisie", "PO1": "Primeira Liga", "BE1": "Belgian Pro League", "TR1": "Süper Lig", "RU1": "Russian Premier League",
              "GR1": "Super League Greece", "SC1": "Scottish Premiership", "UKR1": "Ukrainian Premier League", "DK1": "Danish Superliga", "MLS1": "Major League Soccer", "BRA1": "Campeonato Brasileiro Série A", "SA1": "Saudi Pro League"}


def log(msg):
    print(f"[{time.time() - START:6.0f}s] {msg}", flush=True)


def chunks(seq, n):
    buf = []
    for x in seq:
        buf.append(x)
        if len(buf) == n:
            yield buf
            buf = []
    if buf:
        yield buf


def load_wikidata_people(con, ids):
    """{id: {'f': {prop: [values]}, 'P54': [...], 'P6087': [...]}} for one batch."""
    out = {}
    marks = ",".join("?" * len(ids))
    for i, p, v in con.execute(f"SELECT id, prop, value FROM facts WHERE id IN ({marks})", ids):
        d = out.setdefault(i, {"f": defaultdict(list), "P54": [], "P6087": []})
        if v not in d["f"][p]:
            d["f"][p].append(v)
    for r in con.execute(f'SELECT DISTINCT id, prop, target, start, "end", apps, goals, number, how, how2, rank, statement FROM dated WHERE id IN ({marks})', ids):
        d = out.get(r[0])
        if d is None or r[2] is None:
            continue
        if r[1] == "P54":
            d["P54"].append((r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[10]))
        elif r[1] == "P6087":
            d["P6087"].append((r[2], r[3], r[4], r[8] or r[9], r[10]))
    return out


def both(a, b):
    """Two Wikidata entries for one person, read as one."""
    if not a or not b:
        return a or b
    for p, values in b["f"].items():
        if not a["f"].get(p):
            a["f"][p] = values
    for part in ("P54", "P6087"):
        known = {r[0] for r in a[part]}
        a[part] += [r for r in b[part] if r[0] not in known]
    return a


def one(wd, prop):
    v = wd["f"].get(prop) if wd else None
    return v[0] if v else None


def birth_town(wd):
    """Wikidata's birth place, for pages that give none: "Fredrikstad Municipality" is Fredrikstad."""
    x = one(wd, "birth_place")
    return re.sub(r"(?i)^(?:municipality|commune|city) of (?:the )?|(?: city)? municipality$", "", x) if x else None


def country_for_sport(sport, said):
    """Wikidata's "country for sport", unless the categories of his page name other countries: Ahmed Ben Bella played in France and is Algerian."""
    return sport if len(sport) == 1 and (not said or sport[0] in said) else []


def career_spells(clubs, college, elsewhere):
    """The spells that make his career dates: (from, to, still there, team, loan). Beach soccer after the last club (Eric Cantona until 2006) and
    football at university are not part of it, unless there is nothing else."""
    return clubs or college or elsewhere


def second_teams(level, found):
    """Of the leagues in whose tables one club stands in one year, those that belong to its second team: two levels and more below the first, or of no known level (returned first); or
    one level below it in the same season, unless only that table gives a place. level: league -> its level, found: league -> (season, place)."""
    top = min(filter(None, level.values()), default=99)
    far = [lg for lg, x in level.items() if x and x - top >= 2 or not x and top <= 4]
    best = [found[lg] for lg, x in level.items() if x == top]
    return far, [lg for lg, x in level.items() if x == top + 1 and any(label == found[lg][0] and (place or not found[lg][1]) for label, place in best)]


def above_the_list(league, year, crowd, b):
    """The league that the players' own tables name when a mere list of clubs has the club in a lower one: the list means its second team (Lion City Sailors in the Singapore Football League)."""
    (top, n), *_ = crowd.most_common(1) or [(None, 0)]
    low, high = b.level_in(league, year), top and b.level_in(top, year)
    return top if n >= 4 and n >= 0.8 * sum(crowd.values()) and low and high and high < low and b.league_home.get(top) == b.league_home.get(league) else None


def stray_box(t, tables):
    """Does the box above this table belong to another section of the page? "Southern League", which stands under "2022 Southern League", says nothing about the table under "Championship phase"."""
    name = fold(t["box"][1] or "")
    under = lambda x: next((x["at"][:i + 1] for i, h in enumerate(x["at"]) if re.search(rf"\b{re.escape(name)}\b", fold(h))), None)
    home = [at for x in tables if x["box"] == t["box"] and (at := under(x))] if name else []
    return bool(home) and not any(t["at"][:len(at)] == at for at in home)


def of_the_second_team(row, at, labels, level):
    """Is the second season of one year the second team's? Club América were in the first league in 2005, 2006 and 2007, whose seasons are called 2005, 2006 …; the second
    league's 2006–07 was played by another side. Argentinos Juniors did go down in 2016: the first league has a 2016 and a 2016–17 too. at: (team, year) -> (league, level)."""
    team, label, year, *_ = row
    lg, here = at.get((team, year), (None, 99))
    steady = lambda y: at.get((team, y), (None, 0 if y > SEASON_NOW else 99))[1] <= here
    return bool(level) and level > here and labels[lg, year][label] < 3 and steady(year - 1) and steady(year + 1)


def calendar_seasons(labels):
    """(club, year) -> did its season of that year run from January to December? Where that season isn't known, the nearest one tells. It can change: La Liga began with a season
    called 1929 and went on with 1929–30, and Russia's leagues moved to the autumn in 2011. labels: club -> {year: "2010" or "2010–11"}"""
    @functools.lru_cache(maxsize=None)
    def one_year(club, year):
        known = labels.get(club)
        return bool(known) and len(known[year] if year in known else known[min(known, key=lambda y: (abs(y - year), y))]) == 4
    return one_year


def leagues_now(teams, seasons, tier):
    """Settles teams.league_id, the league a club plays in now, and returns how many were put right. A club that has gone plays nowhere. The box of a club can be years
    old ("Orduspor, Süper Lig"): where the list of this season's clubs is complete, the list decides. Only the box of a club whose league runs from January to
    December may be ahead of it: Fortaleza went down in December. tier: the level of each league."""
    on, lists, there, n = defaultdict(set), defaultdict(Counter), {}, 0
    for tid, label, y, lg, *_, src in seasons:
        if lg and y >= SEASON_NOW - 1:
            lists[lg][y] += "L" in src
            if y >= SEASON_NOW:
                on[lg].add(tid)
            if y == SEASON_NOW:
                there[tid] = lg, len(label) > 4
    full = {lg for lg, v in lists.items() if (tier.get(lg) or 9) < 5 and v[SEASON_NOW] >= max(8, 0.8 * v[SEASON_NOW - 1])}
    for r in teams:
        was, tid, (lg, autumn) = r["league_id"], r["team_id"], there.get(r["team_id"], (None, False))
        stale = was in full and tid not in on[was]
        if not r["is_active"] or r["team_type"] == "other":       # Flamengo's beach soccer team isn't in the Série A
            r["league_id"] = None
        elif r["team_type"] in ("club", "reserve") and was != lg and (not was or stale and (autumn or not lg) or autumn and lg in full):
            r["league_id"] = lg
        n += r["league_id"] != was
    return n


def number_from(row, p, born):
    """The day for which the shirt number in his career box holds: the day his page was last changed, unless he had left by then (Mattia Cassani, whose page still gives him Bari's 15). None: nobody can tell."""
    if row["last_year"] and (row["last_year"] < NOW or (row["first_year"] or NOW) < row["last_year"]):
        return f"{row['last_year']}-03-01"
    return p["ts"] if not born or NOW - born <= 46 or (p.get("club_update") or "") >= f"{NOW - 1}-07" else p.get("club_update")


def college_key(name):
    """One key for "Western Illinois Leathernecks" and "Western Illinois Leathernecks men's soccer"."""
    return re.sub(r"(?: mens)? (?:soccer|football)$", "", fold(name or ""))


def join_colleges(teams, name_of, rows, home):
    """A university's team that a page only names gets the one team of that name, if that is in the player's own country or its name tells (Kosuke Kimura of Japan at the "Western Illinois Leathernecks").
    teams: every team; rows: player_youth_spells; home: the country of each player. Returns how many."""
    named, n = defaultdict(set), 0
    for t, i in teams.items():
        if i["kind"] == "college":
            for x in {i["title"], name_of(t)} - {None, ""}:
                named[college_key(x)].add(t)
    for t, i in teams.items():                         # "Towson Tigers" in the career of a coach: the same university, not a club
        if i["kind"] == "club" and not i["title"] and t >= ONLY_A_NAME and college_key(name_of(t)) in named:
            i["kind"] = "college"
    for k, r in enumerate(rows):
        if r[6] and r[2] is None:
            hit = named.get(college_key(r[3]), set())
            hit = {t for t in hit if teams[t]["title"]} or hit
            if len(hit) == 1 and (teams[t := next(iter(hit))].get("country") in (None, home.get(r[0])) or not re.search(r"(?i)\b(?:university|college|school|institute)\b", r[3])):
                rows[k] = (*r[:2], t, *r[3:])
                n += 1
    return n


def wd_date(wd, prop):
    """Wikidata birth and death dates carry their precision: '1937-10-11T00:00:00Z|11' (11 = day, 10 = month, 9 = year)."""
    best = (None, None)
    for v in (wd["f"].get(prop, []) if wd else []):
        d, _, prec = v.partition("|")
        if not re.match(r"^\d{4}-\d\d-\d\d", d):
            continue
        p = {"11": "day", "10": "month", "9": "year"}.get(prec)
        if p and (best[0] is None or p == "day" and best[1] != "day"):
            best = (d[:10] if p == "day" else d[:7] + "-01" if p == "month" else d[:4] + "-01-01", p)
    return best


def exact_day(year, transfer, wikidata):
    """The day a spell began or ended. Transfermarkt's date comes first, unless it is the default 1 July or 1 January and Wikidata knows better."""
    if wikidata and (not year or int(wikidata[:4]) != year):
        wikidata = None
    if transfer and (transfer[5:] not in ("07-01", "06-30", "01-01") or not wikidata):
        return transfer
    return wikidata


def pick_dob(pid, cands, issues, table, busy=None, began=None, births=None):
    """The birth date that most sources share, full dates before bare years. busy: a year in the middle of his career; nobody plays at 8 or at 65, so a date
    that says so belongs to somebody else or is a slip. births: the year in the page's own category "1971 births", a second opinion on the box above it, which
    passers-by like to change. began: when his first senior spell started; a date that makes him a child then counts for less."""
    have = [(s, d, p) for s, (d, p) in cands.items() if d]
    if busy:
        odd = [h for h in have if not 10 <= busy - int(h[1][:4]) <= 60]
        have = [h for h in have if h not in odd]
        for s, d, _ in odd:
            issues.add(table, pid, None, "date_of_birth", have[0][1] if have else None, d, f"career around {busy}", s, 2)
    if not have:
        return None, None
    votes = Counter(int(d[:4]) for _, d, _ in have)
    if births:
        votes[births] += 1
    if began:
        for y in votes:
            votes[y] -= 1.5 * (not 13 <= began - y <= 45)
    best = [h for h in have if h[2] == "day"] or have
    top = max(votes[int(h[1][:4])] for h in best)
    best = [h for h in best if votes[int(h[1][:4])] == top]
    same = Counter(d for _, d, _ in best)
    _, d, prec = max(best, key=lambda h: (same[h[1]], h[2] == "month"))
    by = "".join(s for s, x, _ in have if x == d) + ("C" if births == int(d[:4]) else "")
    for s, x, p in have:
        if x != d and (p == "day" == prec or x[:4] != d[:4]):
            issues.add(table, pid, None, "date_of_birth", d, x, by, s, 2 if x[:4] != d[:4] else 1)
    if births and births != int(d[:4]):
        issues.add(table, pid, None, "date_of_birth", d, births, by, "C", 1)
    return d, prec


def commonest_nation(seen, rows):
    """'English' stands for England although a third of the capped English players chose Jamaica, Ireland or Grenada; 'Russian' for Russia although many of them were capped by the Soviet Union."""
    total = sum(seen.values())
    if not total:
        return None
    (best, n), *_ = seen.most_common(1)
    if n < 0.5 * total:
        now = Counter({c: k for c, k in seen.items() if not rows[c]["is_former"]})
        seen = now if now and max(now.values()) >= 0.15 * total else seen
    (best, n), *rest = seen.most_common(2)
    return best if n >= 3 and (not rest or n >= 1.5 * rest[0][1]) else None


def births_in(cats):
    """1971 from the category "1971 births"."""
    return next((int(m.group(1)) for c in cats if (m := re.match(r"(\d{4}) births$", c))), None)


BUILDER = None


def _reopen():
    """A database connection can't be shared between processes."""
    BUILDER.open()


def _share(job):
    return BUILDER.share(*job)


class Builder:
    def __init__(self, a):
        self.a = a
        self.issues = Issues()
        self.out = defaultdict(list)
        self.home_names = None                         # country -> its leagues by name, see named_at_home()
        self.league_life = {}                          # league -> the start years of its first and last season
        self.league_home = {}                          # league -> its country
        self.guests = {}                               # club -> the countries in whose leagues it played
        self.league_kind, self.league_levels = {}, {}  # league -> "league", "cup", …; league -> [(level, first season, last season)]
        self.unnamed = {}                              # country -> its name, where the words for a division once meant another one than today's page (leagues.division)
        self.league_tables = defaultdict(dict)         # (team, year) -> {league in whose table it stands: (season, place)}
        self.nameless = {}                             # managers without a page, known from match reports and the clubs' lists
        self.same_year = defaultdict(list)             # (team, year) -> [(league, season, place)]: the other season that began that year, "1929–30" after "1929"
        self.league_grounds = defaultdict(dict)        # (team, year) -> {league: pages of the grounds its list of teams names}
        self.in_league = defaultdict(set)              # (league, year) -> the teams in its table
        self.cat_leagues = {}                          # category of players -> league
        self.league_titles, self.league_names = {}, {}            # league -> its page, and what it is called
        self.league_index, self.league_others = defaultdict(list), defaultdict(list)      # (name, country) -> leagues: by the title of the page, and by other names
        self.club_leagues = defaultdict(Counter)       # (club, year) -> how often each league is named for it
        self.leagues, self.other_leagues, self.systems = {}, set(), set()     # league page -> id; pages of women's, futsal and indoor leagues; pages about a whole league system
        self.ctx = Context(log)

    # ---------------------------------------------------------------- setup
    def open(self):
        self.wcon = db.read_only(self.a.wikidata)
        self.tm = db.read_only(self.a.transfermarkt)
        self.tm.row_factory = sqlite3.Row

    def prepare(self):
        a, ctx = self.a, self.ctx
        self.open()
        ctx.read(a.facts)
        self.updaters = updater_tables(ctx.facts["updater"])
        ctx.dump_date = a.dump_date                    # when our copy of Wikipedia was made
        other = {name[:1].upper() + name[1:] for r in ctx.facts["club"] if (name := updater_of(r)[0]) and fold(name) not in self.updaters}        # {{Vietnam football updater}} is {{Vietnamese football updater}}
        ctx.link(a.pages, [*TM_LEAGUES.values(), *(t for table in self.updaters.values() for t in table.values()), *("Template:" + x for x in other)])
        for x in other:
            real = ctx.titles.final("Template:" + x).split(":", 1)[1]
            if fold(real) in self.updaters:
                self.updaters[fold(x)] = self.updaters[fold(real)]
        wd = Wiki(self.wcon)
        wd.team_ids = [i for (i,) in self.wcon.execute("SELECT id FROM done WHERE kind = 'team'")]
        log(f"Wikidata: {len(wd.team_ids):,} teams loaded")
        ctx.player_spells = lambda: self.wcon.execute("""SELECT id, target, CAST(substr(start, 1, 4) AS INTEGER) FROM dated WHERE prop = 'P54' AND target IS NOT NULL AND rank <> 'deprecated'""")
        ctx.build_teams(wd)
        ctx.learn()
        ctx.collect_lists()
        reg_teams = {}
        with open(a.register_teams, encoding="utf8") as f:
            for r in csv.DictReader(f):
                if r["key_transfermarkt"].isdigit() and r["key_wikidata"][1:].isdigit():
                    reg_teams.setdefault(int(r["key_transfermarkt"]), int(r["key_wikidata"][1:]))
        tm_plain = db.read_only(a.transfermarkt)
        ctx.link_transfermarkt(tm_plain, reg_teams)
        self.reg = {}                                  # Transfermarkt number -> Wikidata number
        with open(a.register_people, encoding="utf8") as f:
            for r in csv.DictReader(f):
                if r["key_transfermarkt"].isdigit() and r["key_wikidata"][1:].isdigit():
                    self.reg.setdefault(int(r["key_transfermarkt"]), int(r["key_wikidata"][1:]))
        self.tm_players = {r["player_id"]: dict(r) for r in self.tm.execute("SELECT * FROM players")}
        self.link_tm_players()
        ctx.tm_split(tm_plain, self.tm_of)
        self.link_tm_managers()

    def link_tm_players(self):
        """Transfermarkt number -> our player id. Wikidata's own link comes first, then the register; the birth date (or at least the name) has to agree.
        A player nobody linked is recognised by his full name and exact birth date together."""
        ctx = self.ctx
        self.names, self.born_on, page = defaultdict(set), defaultdict(set), set()          # id -> spellings; birth day -> ids; people with a Wikipedia page
        for i, v in self.wcon.execute("SELECT f.id, f.value FROM facts f JOIN done d ON d.id = f.id AND d.kind = 'person' WHERE f.prop IN ('label', 'alias', 'label_mul')"):
            self.names[i].add(fold(v))
        for i, v in self.wcon.execute("SELECT id, value FROM facts WHERE prop = 'P569' AND value LIKE '%|11'"):
            self.born_on[v[:10]].add(i)
        links = {}
        for title, sen, *_ in ctx.people:
            i = ctx.titles.id_of(title)
            links[i] = sen
            page.add(i)
            self.names[i].add(fold(base_title(title)))
            if title in ctx.born:
                self.born_on[ctx.born[title]].add(i)

        @functools.cache
        def at(t):
            """The clubs of a Transfermarkt player."""
            return {ctx.tm_team.get(c) for (c,) in self.tm.execute("SELECT club_id FROM seasons WHERE player_id = ?1 UNION SELECT club_id FROM squads WHERE player_id = ?1 "
                                                                   "UNION SELECT to_club_id FROM transfers WHERE player_id = ?1 UNION SELECT from_club_id FROM transfers WHERE player_id = ?1", (t,))} - {None}

        @functools.cache
        def clubs(i):
            said = {ctx.same.get(t, t) for (t,) in self.wcon.execute("SELECT target FROM dated WHERE id = ? AND prop = 'P54'", (i,))}
            return ({ctx.link_id(t, n) for t, n in links.get(i, ())} | said | (at(self.tm_of[i]) if i in self.tm_of else set())) - {None}

        def him(names, theirs, i):
            """Born on the same day and at a club of his: is i the man called this, only spelt in another way?"""
            return bool(theirs & clubs(i)) and any(same_man(a, b) for a in names for b in self.names[i])

        claims = defaultdict(dict)
        for i, v in self.wcon.execute("SELECT id, value FROM facts WHERE prop = 'P2446'"):
            if v.isdigit():
                claims[int(v)][i] = "wikidata"
        for t, q in self.reg.items():
            claims[t].setdefault(q, "register")
        births = {}
        for i, v in self.wcon.execute("SELECT id, value FROM facts WHERE prop = 'P569'"):
            births.setdefault(i, set()).add(v[:10])
        self.tm_of, self.of_tm, refused = {}, {}, 0
        self.tm_more = defaultdict(list)               # person -> further Transfermarkt numbers that are also him
        for t, cand in claims.items():
            tp = self.tm_players.get(t)
            good = []
            for q in cand:
                b = births.get(q)
                same = bool(tp and tp["dob"] and b and any(x == tp["dob"] or x[:4] == tp["dob"][:4] for x in b))
                exact_day = bool(tp and tp["dob"] and b and tp["dob"] in b)
                unknown = not tp or not tp["dob"] or not b or fold(tp["name"]) in self.names.get(q, ())
                if same or unknown:
                    good.append((not exact_day, not same, cand[q] != "wikidata", q))
                else:
                    refused += 1
            if good:
                q = min(good)[3]
                if q not in self.tm_of or tp:
                    self.tm_of[q], self.of_tm[t] = t, q
        by_name = 0
        for t, q in self.of_tm.items():
            if t in self.tm_players and self.tm_players[t]["name"]:
                self.names[q].add(fold(self.tm_players[t]["name"]))
                if q not in page and self.tm_players[t]["dob"]:       # an entry without a birth date of its own: Transfermarkt's shows whose double it is
                    self.born_on[self.tm_players[t]["dob"]].add(q)
        self.double = {}                               # a second Wikidata entry for somebody who has a page -> the entry with the page
        for ids in self.born_on.values():
            mains = [i for i in ids if i in page]
            for i in ids:
                if i not in page:
                    same = [m for m in mains if self.names[i] & self.names[m]] or [m for m in mains if not (i in self.tm_of and m in self.tm_of) and him(self.names[i], clubs(i), m)]
                    if len(same) == 1:
                        self.double[i] = same[0]
            alone = sorted(i for i in ids if i not in page and i not in self.double)
            for n, i in enumerate(alone):              # two entries for a man without a page: the older one stays
                same = [m for m in alone[:n] if m not in self.double and not (i in self.tm_of and m in self.tm_of) and him(self.names[i], clubs(i), m)]
                if len(same) == 1:
                    self.double[i] = same[0]
        spelt, days = defaultdict(set), defaultdict(set)
        for i, names in self.names.items():
            for x in names:
                if " " in x:
                    spelt[x].add(i)
        for day, ids in self.born_on.items():
            for i in ids if re.fullmatch(r"\d{4}-\d\d-\d\d", day) else ():
                days[i].add(day)

        for i, v in self.wcon.execute("SELECT id, value FROM facts WHERE prop = 'P569' AND value LIKE '%|9'"):
            if i not in days:
                days[i].add(v[:4])                     # only the year
        for title, *_ in ctx.people:
            if (i := ctx.titles.id_of(title)) not in days and title in ctx.born:
                days[i].add(ctx.born[title][:4])

        def slip(names, theirs, born):
            """The men of exactly this name at a club of his, born a day, a month or a year earlier or later: one of the two dates is a slip."""
            return [i for i in set().union(*(spelt.get(x, ()) for x in names if " " in x)) if i not in self.double and (n := len(theirs & clubs(i))) and any(near_dates(a, b, n) for a in born or {""} for b in days.get(i) or {""})]

        for i in sorted(self.names.keys() - page - self.double.keys()):
            same = [m for m in slip(self.names[i], clubs(i), days.get(i)) if m != i and not (i in self.tm_of and m in self.tm_of)]
            if len(same) == 1 and (same[0] in page or same[0] < i):
                self.double[i] = same[0]
        self.twins = defaultdict(list)
        for i, main in self.double.items():
            self.twins[main].append(i)
        for t, tp in self.tm_players.items():
            q = self.of_tm.get(t)
            if q in self.double and self.double[q] not in self.tm_of:
                q2 = self.double[q]
            elif q is None and tp["dob"] and tp["name"]:
                me, pool = fold(tp["name"]), [i for i in self.born_on.get(tp["dob"], ()) if i not in self.tm_of and i not in self.double]
                same = [i for i in pool if me in self.names[i]]
                if not same and len(me.split()) >= 2:      # "Marcos Acuña" and "Marcos Javier Acuña"
                    same = [i for i in pool if any(len(x.split()) >= 2 and (set(x.split()) <= set(me.split()) or set(me.split()) <= set(x.split())) for x in self.names[i])]
                if not same:                           # "Timur Nikolaev" and "Timur Nikolayev" of Orenburg
                    same = [i for i in pool if him({me}, at(t), i)] or [i for i in slip({me}, at(t), {tp["dob"]}) if i not in self.tm_of]
                q2 = same[0] if len(same) == 1 else None
                if not same:                           # Transfermarkt itself lists some people twice: same full name, same birth date
                    twice = [i for i in self.born_on.get(tp["dob"], ()) if i in self.tm_of and i not in self.double and me in self.names[i]]
                    if len(twice) == 1:
                        self.of_tm[t] = twice[0]
                        self.tm_more[twice[0]].append(t)
            else:
                continue
            if q2:
                self.tm_of.pop(q, None)
                self.tm_of[q2], self.of_tm[t] = t, q2
                by_name += 1
        log(f"Transfermarkt players linked to a Wikidata number: {sum(1 for t in self.of_tm if t in self.tm_players):,} of {len(self.tm_players):,}, {by_name:,} of them by name and birth date; refused because the birth years differ: {refused:,}; second Wikidata entries for one person: {len(self.double):,}")
        caps = {}
        for t, tp in self.tm_players.items():
            q, team = self.of_tm.get(t), to_int(tp["current_national_team_id"])
            if q and team and to_int(tp["international_caps"]) is not None and team in self.ctx.tm_team:
                caps[q] = (self.ctx.tm_team[team], to_int(tp["international_caps"]), to_int(tp["international_goals"]))
        self.ctx.tm_caps = caps

    def link_tm_managers(self):
        """Match reports name the manager only in words: match the name among the people who managed that club, where it may be spelt a little differently (Yuriy, Yuri), then among all managers, and last
        among everybody whose playing days were over (Jérémy Taravel, for three months at Anderlecht)."""
        ctx = self.ctx
        who, at_club, names_of, everybody = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
        for (title, _, _, man, _), spans in zip(ctx.people, ctx.spans):
            nm, pid = fold(base_title(title)), ctx.titles.id_of(title)
            everybody[nm].add((pid, title, max((x % 10000 for x in spans), default=0)))
            ids = {ctx.link_id(t, n) for t, n in man} - {None}
            if ids:
                names_of[nm].add(pid)
            for t in ids | {t for t, _ in ctx.managed_lists.get(title, ())}:
                who[(t, nm)].add(pid)
                at_club[t].add((nm, pid))

        def find(nm, t, year):
            """(who can it be, may this name speak for a job we don't know of yet)"""
            line = ctx.line.get(t) or (t,)
            if ids := set().union(*(who.get((x, nm), ()) for x in line)):
                return ids, True
            if ids := {p for x in line for n, p in at_club.get(x, ()) if spelt_alike(nm, n)}:
                return ids, False                      # another spelling can only speak for a job we already know of
            if ids := names_of.get(nm):
                return ids, True
            if len(everybody.get(nm, ())) == 1 and " " in nm:
                (pid, title, last), = everybody[nm]
                if last <= year and 27 <= year - int(ctx.born.get(title, "0")[:4]) <= 80:
                    return {pid}, True
            return None, True

        rows = defaultdict(lambda: {"games": 0, "won": 0, "drawn": 0, "lost": 0, "first": "9999", "last": ""})
        spell_no = Counter()
        prev = {}
        for r in self.tm.execute("SELECT * FROM managers ORDER BY club_id, manager, first_date"):
            t = ctx.tm_club(int(r["club_id"]), int(r["season"]))
            if not t or not r["manager"]:
                continue
            nm = fold(r["manager"])
            ids, known = find(nm, t, int(r["first_date"][:4]))
            if not ids and (pid := self.nameless_manager(r["manager"], t, at_club)):
                ids = {pid}
            if not ids or len(ids) != 1:
                continue
            pid = next(iter(ids))
            k = (pid, t)
            if k in prev and int(r["season"]) - prev[k] > 1:
                spell_no[k] += 1                       # came back after more than a season away
            prev[k] = int(r["season"])
            s = rows[(pid, t, spell_no[k])]
            for f, g in (("games", "games"), ("won", "won"), ("drawn", "drawn"), ("lost", "lost")):
                s[f] += r[g]
            s["first"], s["last"] = min(s["first"], r["first_date"]), max(s["last"], r["last_date"])
            s["known"] = s.get("known", False) or known
            s.setdefault("seasons", []).append((r["first_date"], r["last_date"], r["games"]))
        for (pid, t, _), s in rows.items():
            ctx.tm_managers[pid].append((t, s))
        log(f"managers recognised in match reports: {len(ctx.tm_managers):,}")
        n, title_of, lands, asked = Counter(), {}, defaultdict(set), {fold(q["name"]) for _, q in ctx.unnamed}
        for title, sen, _, man, _ in ctx.people:
            if fold(base_title(title)) not in asked:
                continue
            pid = ctx.titles.id_of(title)
            title_of[pid] = title
            lands[pid] = {ctx.teams[x]["country"] for t, nm in sen + man if (x := ctx.link_id(t, nm)) in ctx.teams}
        for t, q in ctx.unnamed:                       # the names without a page in the clubs' lists of managers
            ids, known = find(fold(q["name"]), t, q["start"])
            if ids and (not known or any(who.get((x, fold(q["name"]))) for x in ctx.line.get(t) or (t,))):
                n["known there"] += 1
            elif ids and len(ids) == 1 and next(iter(ids)) in title_of and ctx.teams[t]["country"] in lands[next(iter(ids))]:
                ctx.managed_lists[title_of[next(iter(ids))]].append((t, q))
                n["somebody with a page"] += 1
            elif pid := self.nameless_manager(q["name"], t, at_club):
                ctx.managed_lists[pid].append((t, q))
                n["no page"] += 1
            else:
                n["nobody can tell who"] += 1
        log(f"managers named without a page: {len(self.nameless):,}; names in the clubs' lists: " + ", ".join(f"{v:,} {k}" for k, v in n.most_common()))

    def nameless_manager(self, name, t, at_club):
        """A number for a manager who has no page: one man for each full name and country. None when somebody with the same surname is known at the club: it may be him, spelt in another way."""
        ctx, name = self.ctx, person_name(name)
        words = fold(name or "").split()
        if not words or len(words) < 2 and ctx.countries.row.get(ctx.teams[t]["country"], {}).get("name") not in ("Brazil", "Portugal", "Indonesia") or any(len(words[-1]) > 2 and words[-1] in nm.split() for x in ctx.line.get(t) or (t,) for nm, _ in at_club.get(x, ())):
            return None
        pid = name_id(f"manager|{ctx.teams[t]['country']}|{' '.join(words)}")
        ctx.known_by.setdefault(pid, name)
        self.nameless[pid] = True
        return pid

    # ---------------------------------------------------------------- people
    def tm_rows(self, t, more=()):
        out = {"player": self.tm_players.get(t), "seasons": [], "squads": [], "moves": []}
        for x in (t, *more):
            for part, query in (("seasons", "SELECT * FROM seasons WHERE player_id = ?"), ("squads", "SELECT * FROM squads WHERE player_id = ?"),
                                ("moves", "SELECT date, from_club_id, to_club_id FROM transfers WHERE player_id = ? AND date IS NOT NULL ORDER BY date")):
                out[part] += [dict(r) for r in self.tm.execute(query, (x,))]
        return out

    def is_woman(self, p, wd):
        g = one(wd, "P21")
        cats = " | ".join(p["cats"]) if p else ""
        if _MAN_CAT.search(cats) and not _WOMAN_PLAYER.search(cats):       # "Italian men's footballers": Wikidata has a few men down as women
            return False
        if g in FEMALE:
            return True
        if g == "Q6581097" or _MAN_CAT.search(cats):
            return False
        if _WOMAN_CAT.search(cats):
            return True
        teams = [s["team"] for s in (p or {}).get("senior", []) + (p or {}).get("national", []) if s["team"]]
        return bool(teams) and sum(bool(WOMEN.search(t)) for t in teams) * 2 > len(teams)

    def people(self):
        """Everyone, shared out over a few processes: each takes a whole file of pages and sends its rows back."""
        global BUILDER
        ctx, n = self.ctx, Counter()
        have = {ctx.titles.id_of(t) for t, *_ in ctx.people}
        ctx.people = ctx.spans = ctx.born = None
        jobs = [("pages", path) for path in sorted(glob.glob(os.path.join(self.a.facts, "*.people.zst")))]
        rest = [t for t in self.tm_players if self.of_tm.get(t) not in have]           # players with no English Wikipedia page
        linked = {self.of_tm[t] for t in rest if t in self.of_tm}
        linked -= self.double.keys()
        others = [i for (i,) in self.wcon.execute("SELECT id FROM done WHERE kind = 'person'") if i not in have and i not in linked and i not in self.double]
        self.names = self.born_on = None
        jobs += [("wikidata", x) for x in chunks(sorted(linked) + sorted(others), 6000)]
        jobs += [("transfermarkt", x) for x in chunks(sorted(t for t in rest if t not in self.of_tm), 6000)]
        BUILDER = self
        gc.freeze()
        everything, problems = self.out, self.issues
        forks = self.a.jobs > 1 and "fork" in multiprocessing.get_all_start_methods()      # Windows can't copy a running program: it does the work in one go
        pool = multiprocessing.get_context("fork").Pool(self.a.jobs, initializer=_reopen) if forks else None
        for out, issues, teams, count in pool.imap(_share, jobs) if pool else map(_share, jobs):
            for k, rows in out.items():
                everything[k] += rows
            problems.rows += issues
            for t in teams:
                ctx.teams.setdefault(t["id"], t)
            n += count
        if pool:
            pool.close()
            pool.join()
        self.out, self.issues = everything, problems
        log("people: " + ", ".join(f"{v:,} {k}" for k, v in n.most_common()))

    def only_on_a_list(self):
        """Players whom a club's own list names with their matches, but who have no page: most of "List of Bury F.C. players (1–24 appearances)". Somebody of that name who was at the club in those years
        is the man himself: the list links to another Brian Wilson, or he came to us from Wikidata or the match records. Everybody else becomes a player with a name, a club and his figures there.
        Returns the ids of both, which now stand in the lists in place of a page."""
        ctx, n, line = self.ctx, Counter(), lambda t: self.ctx.lineage.get(t, t)
        wanted = {line(t) for _, t, _ in ctx.strangers}
        at, names, called, new, ids, fresh, born = defaultdict(list), defaultdict(set), defaultdict(set), defaultdict(list), set(), [], {}
        for r in self.out["player_teams"]:             # (club and its predecessors, player) -> his rows there
            if line(r["team_id"]) in wanted:
                at[line(r["team_id"]), r["player_id"]].append(r)
        here = {pid for _, pid in at}
        for r in self.out["players"]:
            if r["player_id"] in here:
                born[r["player_id"]] = int(r["date_of_birth"][:4]) if r.get("date_of_birth") else None
                names[r["player_id"]] |= {norm(x) for x in (r["known_as"], r["full_name"], f"{r['first_name'] or ''} {r['last_name'] or ''}") if x}
        for pid, name in self.out["player_names"]:
            if pid in here:
                names[pid].add(norm(name))
        begins = defaultdict(set)                      # (club, the first three letters of a word of the name) -> players
        for t, pid in at:
            for x in names[pid]:
                called[t, x].add(pid)
                for w in x.split():
                    begins[t, w[:3]].add(pid)
        for people, t, q in ctx.strangers:
            keys = {norm(x) for x in (q["name"], base_title(q["title"] or "")) if x} - {""}
            same = {pid: min(at[line(t), pid], key=lambda r: years_apart(r, q)) for k in keys for pid in called.get((line(t), k), ())}
            found = [pid for pid, r in same.items() if years_apart(r, q) <= 2]
            unsure = not keys or found or any(years_apart(r, q) <= 8 for r in same.values())        # two men of that name, or one of the two has his years wrong
            if not unsure:                             # "Dave Syrett" in the list and "David Syrett" on his page
                for pid in set().union(*(begins.get((line(t), w[:3]), ()) for k in keys for w in k.split())):
                    r = min(at[line(t), pid], key=lambda r: years_apart(r, q))
                    if one_stay(r, q, True, born.get(pid)) is not False and (pairs := [(a, b) for a in keys for b in names[pid] if same_man(a, b)]):
                        fits = one_stay(r, q, any(len(a.split()) > 1 < len(b.split()) and min(len(a.split()[0]), len(b.split()[0])) > 1 for a, b in pairs), born.get(pid))
                        if fits:
                            found.append(pid)
                            same[pid] = r
                        unsure |= fits is None
                if len(found) == 1:
                    self.out["player_names"].append((found[0], q["name"]))
                    n["of them spelt in another way"] += 1
            if len(found) == 1:
                r = same[found[0]]
                r["has_played"], r["confirmed"] = True, True
                totals.seen(r)
                people.append((found[0], q))
                ids.add(found[0])
                n["had already"] += 1
            elif unsure or found:
                n["nobody can tell who"] += 1
            elif " " not in q["name"] and ctx.countries.row.get(ctx.teams[t]["country"], {}).get("name") not in ONE_NAME:
                n["only a surname"] += 1
            else:
                fresh.append((people, t, q))
        stays, same_as = defaultdict(list), {}         # a man can stand in a list twice, once for each stay: same name, and the years touch
        root = lambda k: root(same_as[k]) if k in same_as else k
        for people, t, q in fresh:
            name, first, last = norm(q["name"]), q["start"] or 0, q["end"] or q["start"] or 9999
            key = root(fold(q["title"] or "") or (t, name, q["start"]))             # "Ivo De Jesus" and "Ivo de Jesus" are one link
            for a, b, other in stays[line(t), name] if len(name.split()[0]) > 1 else ():
                if a <= last + 1 and first <= b + 1 and root(other) != key:
                    same_as[key], key = root(other), root(other)
            stays[line(t), name].append((first, last, key))
            new[key].append((people, t, q))
        for key in [k for k in new if k in same_as]:
            new[root(key)] += new.pop(key)
        for key, rows in new.items():
            pid, q = name_id("player|" + "|".join(map(str, key if isinstance(key, tuple) else (key,)))), rows[0][2]
            ctx.known_by[pid], ctx.listed[pid] = q["name"], [(t, q) for _, t, q in rows]
            self.person(pid, None, None, n)
            if (full := base_title(q["title"] or "")) and norm(full) != norm(q["name"]):
                self.out["player_names"].append((pid, full))
            for people, _, q in rows:
                people.append((pid, q))
            ids.add(pid)
        log("players without a page in the clubs' own lists: " + ", ".join(f"{v:,} {k}" for k, v in n.most_common()))
        return ids

    def wikidata_of(self, ids):
        """What Wikidata says about these people, their second entries included."""
        twins = [i for i in ids if i in self.twins]
        wdp, more = load_wikidata_people(self.wcon, ids), load_wikidata_people(self.wcon, [x for i in twins for x in self.twins[i]]) if twins else {}
        for i in twins:
            for x in self.twins[i]:
                wdp[i] = both(wdp.get(i), more.get(x))
        return wdp

    def share(self, kind, job):
        """One process's part of the work."""
        ctx, n = self.ctx, Counter()
        self.out, self.issues, ctx.new_teams = defaultdict(list), Issues(), []
        if kind == "pages":
            for batch in chunks((p for p in read_file(job) if ctx.copy_in.get(p["title"], job) == job), 1500):
                ids = {p["title"]: ctx.titles.id_of(p["title"]) for p in batch}
                wdp = self.wikidata_of([i for i in ids.values() if i < NO_WIKIDATA])
                for p in batch:
                    self.person(ids[p["title"]], p, wdp.get(ids[p["title"]]), n)
        elif kind == "wikidata":
            for batch in chunks(job, 1500):
                wdp = self.wikidata_of(batch)
                for q in batch:
                    if q in wdp or q in self.tm_of:
                        self.person(q, None, wdp.get(q), n)
        else:
            for t in job:
                self.person(ONLY_TRANSFERMARKT + t, None, None, n, tm_id=t)
        return dict(self.out), self.issues.rows, ctx.new_teams, n

    def person(self, pid, p, wd, n, tm_id=None):
        ctx, issues, out = self.ctx, self.issues, self.out
        if self.is_woman(p, wd):
            return self.woman(pid, p, wd, n)
        number = tm_id or self.tm_of.get(pid)           # his number on Transfermarkt
        tm = self.tm_rows(number, self.tm_more.get(pid, ())) if number in self.tm_players else None
        tp = tm["player"] if tm else None
        nations = self.nation_from_cats(p["cats"]) if p else []
        nations += [c for c in (int(x[1:]) for x in (wd["f"].get("P27", []) if wd else []) if x[1:].isdigit()) if c in ctx.countries.row]
        around = ctx.surroundings(p, wd, tm, nations)
        years_seen = sorted([s["start"] for s in (p["senior"] + p["national"] if p else []) if s["start"]] + [r["start"] for r in (p.get("seasons", []) if p else []) if r["start"]]) \
            or sorted(int(r["season"]) for r in (tm["seasons"] if tm else [])) or sorted(y for x in (wd["P54"] if wd else []) if (y := as_year(x[1])))
        titled = re.search(r"\(.*\bborn (\d{4})\)", p["title"]) if p else None
        dob, prec = pick_dob(pid, {"W": (p["dob"], p["dob_precision"]) if p else (None, None), "D": wd_date(wd, "P569"), "T": (tp["dob"], "day") if tp and tp["dob"] else (None, None),
                                   "title": (f"{titled.group(1)}-01-01", "year") if titled else (None, None)}, issues, "players", years_seen[len(years_seen) // 2] if years_seen else None,
                             min((x["start"] for x in p["senior"] if x["start"]), default=None) if p else None, births_in(p["cats"]) if p else None)
        born = int(dob[:4]) if dob else None
        ev, order, youth = career(p, pid, wd, tm, ctx, issues, around, born, nations)
        cats = " | ".join(p["cats"]) if p else ""
        footballer = bool(tp or order or _FOOTBALLER.search(cats) or wd and (wd["f"].get("P413") or "Q937857" in wd["f"].get("P106", ())))
        if p and not footballer:                       # Robbie Williams for a Hollywood charity side, Michael Foot's honorary shirt at Plymouth
            for t, e in list(ev.items()):
                if e.src <= {"C", "D"}:
                    del ev[t]
                    issues.add("player_teams", pid, t, "played for", "left out", "listed", "not a footballer", "".join(sorted(e.src)), 1)
        heads, staff = managing(p, pid, p["title"] if p else None, wd, ctx, issues, around, nations)
        died = to_int(((p or {}).get("dod") or wd_date(wd, "P570")[0] or "")[:4])
        for s in namesakes_on_a_list(heads, born, died):
            heads.remove(s)
            issues.add("manager_spells", pid, s["team"], "managed", "left out", f"{s['start']}, born {born}", None, "L", 2)
        for t, e in list(ev.items()):                  # Wikidata's list of a man's teams sometimes holds the ones he only coached
            since = [s["start"] or 0 for s in heads + staff if s["team"] == t]
            if since and e.src == {"D"} and not any(w["apps"] for w in e.wd) and all(not w["start"] or w["start"] >= min(since) - 1 for w in e.wd):
                del ev[t]
                issues.add("player_teams", pid, t, "played for", "left out", "listed", "coached there", "D", 1)
        if p and p.get("no_box") and [b for b in p["box"] if not _NEUTRAL_BOX.search(b)]:
            for t, e in list(ev.items()):              # a cyclist, actor or minister: one bare mention of a club is a boyhood team or a joke more often than a career
                if len(e.src) < 2 and not e.lists and not any(w["start"] or w["apps"] for w in e.wd):
                    del ev[t]
                    issues.add("player_teams", pid, t, "played for", "left out", "listed", "not a footballer's page", "".join(e.src), 1)
        clean_goals(ev, self.position_of(p, wd, tp, dob, cats)[0], born, pid, issues)
        rows = judge(pid, p, ev, ctx, issues, tm, born, footballer, to_int(one(wd, "sitelinks")) or 0)
        split_states(rows, ev, order, ctx, pid, issues)
        is_player = bool(rows or order or tp) or bool(p and (youth and _FOOTBALLER.search(cats) or _FOOTBALLER.search(cats) and not heads))
        if p and p.get("no_box") and not rows and not order and not tp:      # a writer or a singer who once kept goal: no club is known
            is_player = False
        if not is_player and not heads:
            n["neither player nor manager"] += 1
            return
        # ------------ who he is
        shown = p["known_as"] if p else ((tp["name"] if tp else None) or one(wd, "label") or one(wd, "label_mul") or one(wd, "label_other") or ctx.known_by.get(pid))
        if not shown or re.fullmatch(r"Q\d+", shown):
            n["no name"] += 1
            return
        shown = shown if p else base_title(shown)      # Wikidata: "Juan Muñoz (footballer, born 1985)"
        first, last = (p["first"], p["last"]) if p else {884, 423} & set(nations) and korean_name(shown) or split_name(shown, "")
        if tp and tp["last_name"] and (not p or not p.get("sort")):
            f2, l2 = tp["first_name"] or "", tp["last_name"]
            if fold(f"{f2} {l2}") == fold(shown):
                first, last = f2, l2
        dod = (p.get("dod") if p else None) or wd_date(wd, "P570")[0]
        if dob and dod and dod < dob:
            dod = None
        last_seen = max([s["start"] for s in order if s["start"]] + [int(s["from"][:4]) for s in heads if s["from"]], default=0)
        if dod and last_seen > int(dod[:4]):           # dead before a spell began: Wikidata's date belongs to somebody else; a page's own date stays and is only reported
            own = p.get("dod") if p else None
            issues.add("players", pid, None, "date_of_death", own, f"spell from {last_seen}" if own else dod, "W" if own else None, "W" if own else "D", 2)
            dod = own
        if dob and not 1850 <= int(dob[:4]) <= NOW - 13:
            dob = prec = None
        birth_place = (p.get("birth_place") if p else None) or (re.sub(r"\s+", " ", tp["city_of_birth"]).strip() if tp and tp["city_of_birth"] else None) or birth_town(wd)
        places = [ctx.countries.find("United Arab Emirates" if birth_place == "Emirates" else birth_place), ctx.countries.find(tp["country_of_birth"]) if tp and tp["country_of_birth"] else None]
        birth_country = next((c for c in places if c and not ctx.countries.row[c]["is_former"]), None) or places[0] or places[1]       # today's country where one of the two names it
        if all(places) and places[0] != places[1] and not any(ctx.countries.row[c]["is_former"] for c in places):
            issues.add("players", pid, None, "birth_country", ctx.countries.row[places[0]]["name"], ctx.countries.row[places[1]]["name"], "W", "T", 1)
        for c in [int(x[1:]) for x in (wd["f"].get("birth_country", []) if wd else []) if x[1:].isdigit()]:
            if not birth_country or birth_country in ctx.countries.row and ctx.countries.row[birth_country]["is_former"]:
                birth_country = c if c in ctx.countries.row else uk_nation(birth_place, ctx.countries) if c == UK else birth_country
        # ------------ nationality
        nat_rows = [r for r in rows if ctx.teams[r["team_id"]]["kind"] == "national" and r["has_played"] is not False]
        main_nat = max(nat_rows, key=lambda r: (r["league_appearances"] or 0, r["last_year"] or 9999)) if nat_rows else None
        citizens = {}
        for c in [int(x[1:]) for x in (wd["f"].get("P1532", []) + wd["f"].get("P27", []) if wd else []) if x[1:].isdigit()]:
            if c in ctx.countries.row:
                citizens.setdefault(c, set()).add("D")
        if tp and (c := ctx.countries.find(tp["country_of_citizenship"])):
            citizens.setdefault(c, set()).add("T")
        for r in nat_rows:
            if ctx.countries.row[ctx.teams[r["team_id"]]["country"]]["name"] != "CIS":           # a team for one summer, nobody's country
                citizens.setdefault(ctx.teams[r["team_id"]]["country"], set()).update(r["sources"])
        youth_nat = [ctx.teams[r["team_id"]]["country"] for r in rows if ctx.teams[r["team_id"]]["kind"] == "national youth"]
        cat_nat = self.nation_from_cats(p["cats"]) if p else []
        for c in cat_nat:
            citizens.setdefault(c, set()).add("C")
        sport = [int(x[1:]) for x in (wd["f"].get("P1532", []) if wd else []) if x[1:].isdigit() and int(x[1:]) in ctx.countries.row]
        citizens.pop(None, None)
        is_uk = bool(wd) and f"Q{UK}" in wd["f"].get("P27", [])
        if is_uk and not citizens:                     # Wikidata knows only the United Kingdom; other categories say more ("English cricketers")
            said = Counter(ctx.countries.by_name.get({"English": "england", "Scottish": "scotland", "Welsh": "wales"}.get(m.group(1), "northern ireland")) for c in (p["cats"] if p else ()) if (m := _BRITISH.search(c)))
            home = said.most_common(1)[0][0] if said else birth_country if birth_country and ctx.countries.row[birth_country]["name"] in ("England", "Scotland", "Wales", "Northern Ireland") else None
            if home:
                citizens[home] = {"C"} if said else {"D"}
        tm_nat = ctx.countries.find(tp["country_of_citizenship"]) if tp else None
        named = sorted(cat_nat, key=lambda c: (c != tm_nat, c != birth_country)) if len(cat_nat) > 1 and not nat_rows else cat_nat
        ranked = [*(ctx.teams[r["team_id"]]["country"] for r in sorted(nat_rows, key=lambda r: (-(r["league_appearances"] or 0), -(r["last_year"] or 9999)))), *country_for_sport(sport, cat_nat), *reversed(youth_nat), *named, tm_nat, *citizens]
        # today's country where he has one: Oleg Blokhin played for the Soviet Union (that is national_team_id) and is Ukrainian
        nationality = next((c for c in ranked if c and not ctx.countries.row[c]["is_former"]), None) or next((c for c in ranked if c), None)
        langs = to_int(one(wd, "sitelinks")) or (1 if p else 0)
        src = ("W" if p else "") + ("D" if wd else "") + ("T" if tp else "") or "L"
        ids = {"wikidata_id": f"Q{pid}" if pid < NO_WIKIDATA else None, "wikipedia_title": p["title"] if p else None}
        base = {"first_name": first or None, "last_name": last, "known_as": shown, "full_name": (p.get("full_name") if p else None) or one(wd, "P1477"), "search_name": norm(shown), "date_of_birth": dob, "dob_precision": prec, "date_of_death": dod,
                "birth_place": birth_place[:120] if birth_place else None, "birth_country_id": birth_country, "nationality_id": nationality, "languages": langs, "sources": src, "n_sources": len(src), **ids}
        if is_player:
            self.player(pid, p, wd, tm, tp, number, base, rows, order, youth, ev, main_nat, citizens, cats)
            out["league_cats"] += [(pid, lg) for lg in {self.league_of_category(c) for c in (p["cats"] if p else ())} - {None}]
            n["players"] += 1
        if heads:
            self.manager(pid, wd, base, heads, staff, is_player)
            n["managers"] += 1

    def settle_births(self):
        """'Městec Králové, Czechoslovakia': today's country is the one that other people born in that town have. So is the one of "Doncaster" alone, or of "Split, Austria-Hungary"."""
        rows, ids, towns, regions, moved, found = self.ctx.countries.row, self.ctx.countries.by_name, defaultdict(Counter), defaultdict(Counter), 0, 0
        town = lambda r: fold(re.split(r"[,(]", r["birth_place"] or "")[0])
        parts = lambda r: [fold(x) for x in re.split(r"[,()/;]", r["birth_place"] or "")[1:] if fold(x)]
        people = {r.get("player_id") or r.get("manager_id"): r for r in self.out["managers"] + self.out["players"]}
        for r in people.values():
            if (c := r["birth_country_id"]) and not rows[c]["is_former"] and not OLD_STATE.search(r["birth_place"] or ""):
                towns[town(r)][c] += 1
                for x in parts(r):
                    regions[x][c] += 1
        sure = lambda votes: top[0][0] if votes and (top := votes.most_common(1))[0][1] >= 3 and top[0][1] >= 0.95 * sum(votes.values()) else None
        for r in self.out["players"] + self.out["managers"]:
            old, place = rows.get(r["birth_country_id"]), r["birth_place"]
            if place and town(r) and (not old or OLD_STATE.search(place) and fold(old["name"]) not in parts(r)):
                new = next((c for x in reversed(parts(r)) if x not in ids and (c := sure(regions.get(x)))), None) or sure(towns.get(town(r))) or (None if old else self.ctx.countries.loosely(place))
                if new and new != r["birth_country_id"]:
                    r["birth_country_id"], found = new, found + 1
                    continue
            if old and old["name"] == "Republic of Ireland" and re.search(r"(?<!Republic of )Ireland$", r["birth_place"] or ""):       # "Belfast, Ireland": before 1922 there was one Ireland
                heirs = [ids[n] for n in ("republic of ireland", "northern ireland") if n in ids]
            elif not old or not old["is_former"]:
                continue
            else:
                heirs = [ids[fold(n)] for n in PARTS.get(old["name"], ()) if fold(n) in ids]
            here = Counter({c: n for c, n in towns.get(town(r), {}).items() if c in heirs}).most_common(2)
            new = heirs[0] if len(heirs) == 1 else here[0][0] if here and here[0][1] >= 2 and (len(here) == 1 or here[0][1] >= 9 * here[1][1]) else None
            if new and new != r["birth_country_id"]:
                r["birth_country_id"], moved = new, moved + 1
        log(f"birth countries that no longer exist, replaced by today's: {moved:,}; found through the people of the same town or region: {found:,}")

    def settle_states(self):
        """A birth place in the United States gets its state: written in full ("NJ"), or the one (almost) everybody else from that town has ("Brooklyn")."""
        us, rows, votes, n = self.ctx.countries.find("United States"), self.out["players"] + self.out["managers"], defaultdict(Counter), 0
        rows = [r for r in rows if r["birth_place"] and r["birth_country_id"] == us]
        for r in {r.get("player_id") or r.get("manager_id"): r for r in rows}.values():
            _, town, state = with_state(r["birth_place"])
            if town and state:
                votes[town][state] += 1
        sure = {t: v.most_common(1)[0][0] for t, v in votes.items() if v.most_common(1)[0][1] >= max(3, 0.95 * sum(v.values()))}
        for r in rows:
            new = with_state(r["birth_place"], sure.get)[0]
            if new != r["birth_place"]:
                r["birth_place"], n = new[:120], n + 1
        log(f"birth places in the United States that got their state: {n:,}")

    def woman(self, pid, p, wd, n):
        """Women's football is not in this database, but a woman who was in charge of a men's team is (Corinne Diacre at Clermont). The club's own list of managers or a match report has to say so."""
        ctx = self.ctx
        heads = []
        if p and p.get("managed"):
            nations = self.nation_from_cats(p["cats"])
            heads, _ = managing(p, pid, p["title"], wd, ctx, self.issues, ctx.surroundings(p, wd, None, nations), nations)
            heads = [s for s in heads if s["src"] & {"L", "T"} and ctx.teams[s["team"]]["kind"] in ("club", "national")]
        if not heads:
            n["women, left out"] += 1
            return
        dob, prec = pick_dob(pid, {"W": (p["dob"], p["dob_precision"]), "D": wd_date(wd, "P569")}, self.issues, "managers", births=births_in(p["cats"]))
        nations = [c for c in (int(x[1:]) for x in (wd["f"].get("P27", []) if wd else []) if x[1:].isdigit()) if c in ctx.countries.row] + self.nation_from_cats(p["cats"])
        src = "W" + ("D" if wd else "")
        self.manager(pid, wd, {"first_name": p["first"] or None, "last_name": p["last"], "known_as": p["known_as"], "full_name": p.get("full_name"), "search_name": norm(p["known_as"]), "date_of_birth": dob, "dob_precision": prec,
                               "date_of_death": p.get("dod") or wd_date(wd, "P570")[0], "birth_place": (p.get("birth_place") or birth_town(wd) or "")[:120] or None, "birth_country_id": ctx.countries.find(p.get("birth_place") or birth_town(wd)), "nationality_id": nations[0] if nations else None,
                               "languages": to_int(one(wd, "sitelinks")) or 1, "sources": src, "n_sources": len(src), "wikidata_id": f"Q{pid}" if pid < NO_WIKIDATA else None, "wikipedia_title": p["title"]}, heads, [], False)
        n["managers"] += 1
        n["women who managed a men's team"] += 1

    def settle_managers(self):
        """One man in charge at a time. A "manager" only his own page mentions, at a club whose other records show somebody else in charge all that time, had another coaching job."""
        out, issues, day = self.out, self.issues, lambda y, md: f"{y}-{md}"
        num = lambda d: datetime.date.fromisoformat(d).toordinal()
        def span(r, sure):
            """First and last day; a bare year counts from summer to summer. None when a single year is all we know and we need to be sure."""
            a, ap, b, bp = r[3], r[4], r[5], r[6]
            b, bp = (self.ctx.today, "day") if r[7] or not b and r[8] != "caretaker" and a and int(a[:4]) >= NOW - 1 else (b, bp)
            if not a or not b:
                return None
            if "year" in (ap, bp) and a[:4] == b[:4]:
                return None if sure else (num(day(a[:4], "01-01")), num(day(b[:4], "12-31")))
            return num(day(a[:4], "07-01") if ap == "year" else a), num(day(b[:4], "06-30") if bp == "year" else b)
        sure, moved = defaultdict(list), defaultdict(set)
        for r in out["manager_spells"]:
            if r[15] and r[8] != "caretaker" and (x := span(r, True)):
                sure[r[2]].append((*x, r[0]))
        for r in out["manager_spells"]:
            if r[15] or r[8] == "caretaker" or r[9] is not None and "W" in r[13] or "L" in r[13] or not (x := span(r, False)):       # a match record counts when his box names the job too (Alen Stajcic's is for Sydney FC's women)
                continue
            a, b = x
            covered, upto = 0, a
            for s, e, who in sorted(sure.get(r[2], ())):
                if who != r[0] and e > upto and s < b:
                    covered += min(e, b) - max(s, upto)
                    upto = min(e, b)
            if b > a and covered >= (0.6 if covered > 400 else 0.9) * (b - a):       # within one year, "2004" may well be the months that nobody else covers
                moved[r[0]].add(r[1])
                issues.add("manager_spells", r[0], r[2], "role", "coach", r[8], "others were in charge", r[13], 2)
        if not moved:
            return
        keep, staff = defaultdict(list), defaultdict(list)
        for r in out["staff_spells"]:
            staff[r[0]].append(r)
        for r in out["manager_spells"]:
            if r[1] in moved.get(r[0], ()):
                staff[r[0]].append((r[0], 0, r[2], self.ctx.name_of(r[2]) or "?", "coach", int(r[3][:4]) if r[3] else None, int(r[5][:4]) if r[5] else None, r[7]))
            else:
                keep[r[0]].append(r)
        gone = {m for m in moved if not keep.get(m)}
        out["manager_spells"] = [(r[0], i, *r[2:]) for rows in keep.values() for i, r in enumerate(rows, 1)]
        out["staff_spells"] = [(r[0], i, *r[2:]) for m, rows in staff.items() if m not in gone for i, r in enumerate(sorted(rows, key=lambda r: (r[5] or 9999, r[6] or 9999)), 1)]
        out["managers"] = [m for m in out["managers"] if m["manager_id"] not in gone]
        for m in out["managers"]:
            if m["manager_id"] in moved:
                self.manager_career(m, keep[m["manager_id"]])
        log(f"managers: {sum(map(len, moved.values())):,} spells were other coaching jobs (somebody else was in charge); {len(gone):,} people never managed")

    def one_in_charge_now(self):
        """Managers whose own page still says "present" although the club has had another one since."""
        out, old = self.out, set()
        for r in no_longer_in_charge(out["manager_spells"]):
            old.add(r[:2])
            self.issues.add("manager_spells", r[0], r[2], "is_current", False, True, "a later manager", r[13], 1)
        out["manager_spells"] = [(*r[:7], 0, *r[8:]) if r[:2] in old else r for r in out["manager_spells"]]
        rows, whose = defaultdict(list), {m for m, _ in old}
        for r in out["manager_spells"]:
            if r[0] in whose:
                rows[r[0]].append(r)
        for m in out["managers"]:
            if m["manager_id"] in rows:
                self.manager_career(m, rows[m["manager_id"]])
        log(f"managers who had gone when a later one came: {len(old):,}")

    def manager_career(self, m, rows):
        """First and last year, and the club he manages now, from his rows in manager_spells."""
        years, ends, cur = [int(r[3][:4]) for r in rows if r[3]], [int(r[5][:4]) for r in rows if r[5]], [r for r in rows if r[7]]
        senior = [r for r in cur if self.ctx.teams[r[2]]["kind"] in ("club", "national")] or cur
        m.update(career_start=min(years, default=None), career_end=None if cur else max(ends, default=None), is_active=int(bool(cur)), current_team_id=senior[-1][2] if senior else None)

    def nation_from_cats(self, cats):
        """The countries his categories name, the surest kind of category first."""
        found = [self.demonyms.get(fold(m.group(1))) or self.ctx.countries.by_name.get(fold(m.group(1))) for rx in _NATION_CATS for c in cats if (m := rx.match(c))]
        return list(dict.fromkeys(x for x in found if x))

    def learn_demonyms(self):
        """'Argentine men's footballers' -> Argentina, learnt from the players who have been capped. A nationality has its expatriates; a college team ("UCLA Bruins men's soccer players") has none."""
        ctx, seen, abroad = self.ctx, defaultdict(Counter), set()
        for _, national, cats, _, _ in ctx.people:
            words = [(fold(m.group(1)), c) for c in cats if (m := _NATION_CATS[0].match(c))]
            if not words:
                continue
            nats = {ctx.teams[x]["country"] for x in (ctx.team_id(t) for t, _ in national) if x and ctx.teams[x]["kind"] == "national"}
            for w, c in words:
                seen[w].update(nats)
                if " expatriate men's " in c:
                    abroad.add(w)
        self.demonyms = {w: x for w, s in seen.items() if w in abroad and w not in ctx.countries.by_name and (x := commonest_nation(s, ctx.countries.row))}
        log(f"nationality words learnt: {len(self.demonyms):,}")

    # ---------------------------------------------------------------- where he played
    def position_of(self, p, wd, tp, dob, cats):
        """(main position, what the box, the categories, Wikidata and Transfermarkt say, whether he was a winger)"""
        words = (p.get("position_text") or "") if p else ""
        w_pos = positions(words) if words else p.get("positions", []) if p else []
        d_all = wd["f"].get("P413", []) if wd else []
        wing = WD_WING in d_all and (dob or "0") >= "1940"
        d_pos = list(dict.fromkeys(("Forward" if wing else None) if v == WD_WING else WD_POSITION.get(v) or self.wd_position.get(v) for v in d_all))
        d_pos = [x for x in d_pos if x]
        t_pos = TM_POSITION.get(tp["position"]) if tp else None
        c_pos = [name for name, rx in CAT_POSITION if re.search(rx, cats)] if p else []
        wide = bool(re.search(r"(?i)\bwinger", words) or tp and re.search(r"Winger", tp["sub_position"] or "") or wing)
        pos = w_pos[0] if w_pos else c_pos[0] if len(c_pos) == 1 else t_pos or (d_pos[0] if d_pos else c_pos[0] if c_pos else None)
        if w_pos and t_pos and t_pos != pos and (t_pos in d_pos or t_pos in w_pos) and pos not in d_pos:
            pos = t_pos
        if pos == "Goalkeeper" and p and t_pos != pos and d_pos and pos not in d_pos and scores_too_often(p):
            w_pos, c_pos = [x for x in w_pos if x != pos], [x for x in c_pos if x != pos]
            pos = (c_pos if len(c_pos) == 1 else w_pos or d_pos)[0]
        return pos, {"W": w_pos, "C": c_pos, "D": d_pos, "T": [t_pos] if t_pos else []}, wide

    def wd_roles(self, wd, dob):
        """Wikidata's exact positions as text: "centre-back, full-back"."""
        return ", ".join("winger" if v == WD_WING else self.role_names.get(v, "") for v in (wd["f"].get("P413", []) if wd else []) if v != WD_WING or (dob or "0") >= "1940")

    # ---------------------------------------------------------------- a player's rows
    def player(self, pid, p, wd, tm, tp, tm_id, base, rows, order, youth, ev, main_nat, citizens, cats):
        ctx, out, issues = self.ctx, self.out, self.issues
        # position
        pos, says, wide = self.position_of(p, wd, tp, base["date_of_birth"], cats)
        w_pos, c_pos, d_pos, t_pos = says["W"], says["C"], says["D"], (says["T"] or [None])[0]
        gk = [x == "Goalkeeper" for x in (w_pos[:1] or [None]) + ([t_pos] if t_pos else []) + d_pos[:1] if x]
        if len(set(gk)) > 1:
            issues.add("players", pid, None, "position", pos, "/".join(filter(None, [t_pos, *d_pos[:1]])), "W" if w_pos else "T", "TD", 2)
        height, _, _ = vote({"W": p.get("height") if p else None, "T": tp["height_cm"] if tp and tp["height_cm"] and 140 <= tp["height_cm"] <= 215 else None, "D": self.wd_height(wd)}, "WTD", 2)
        # shirt numbers
        nums = defaultdict(lambda: [set(), 0, 0])
        born = int(base["date_of_birth"][:4]) if base["date_of_birth"] else None
        his = lambda year: not born or not year or 13 <= year - born <= 60        # otherwise the squad list links to a namesake
        for team, season, year, no, s in ctx.numbers.get(p["title"], ()) if p else ():
            if his(year):
                nums[(team, season, no)][0].add(s)
                nums[(team, season, no)][2] = year
        for team, comp, year, no, club, caps in ctx.squads.get(p["title"], ()) if p else ():
            if no and his(year):
                nums[(team, comp, no)][0].add("L")
                nums[(team, comp, no)][2] = year
        for r in tm["squads"] if tm else ():
            team = ctx.tm_club(r["club_id"], int(r["season"]))
            if not team or not r["number"] or r["number"] > 999:
                continue
            if ctx.teams[team]["kind"] == "national":
                continue
            y = int(r["season"])
            k = (team, self.tm_label(team, y), r["number"])
            nums[k][0].add("T")
            nums[k][1] += r["games"]
            nums[k][2] = y
        for (team, season, no), (s, g, y) in list(nums.items()):
            if "O" in s:                               # he stands only among those who had left or were out on loan: his number counts when he did play that season
                e = ev.get(team)
                if len(s) > 1 or e and (any(r["start"] == y and (r["apps"] or r["league_apps"]) for r in e.seasons) or any(int(r["season"]) == y and r["apps"] for r in e.tm)):
                    s.discard("O")
                    s.add("L")
                else:
                    del nums[(team, season, no)]
        have = {r["team_id"] for r in rows}
        seasons_with = defaultdict(set)
        for (team, season, no), (s, g, y) in nums.items():
            seasons_with[(team, season)].add(no)
        for r in ev.values():                          # Wikidata sometimes gives one number for a whole spell
            for w in r.wd:
                if w["number"] and w["number"] < 100 and w["start"] and not any(k[0] == r.team for k in nums):
                    k = (r.team, f"{w['start']}–{w['end'] or ''}", w["number"])
                    nums[k][0].add("D")
                    nums[k][2] = w["start"]
        if p and p.get("number") and p.get("current"):
            team = ctx.team_id(p["current"][0])
            if team in have and p["number"] < 1000 and (when := number_from(next(r for r in rows if r["team_id"] == team), p, born)):
                season, y = ctx.season_label(team, when)
                nums[(team, season, p["number"])][0].add("W")
                nums[(team, season, p["number"])][2] = y
        by_team = defaultdict(Counter)
        for (team, season, no), (s, g, y) in nums.items():
            if ctx.teams[team]["kind"] is None:
                continue
            out["player_shirt_numbers"].append((pid, team, season, no, y, "".join(sorted(s))))
            by_team[team][no] += 1 + min(g, 30) / 1000 + y / 1e6
        for r in rows:
            c = by_team.get(r["team_id"])
            if c:
                r["main_number"] = c.most_common(1)[0][0]
        dead = int(base["date_of_death"][:4]) if base["date_of_death"] else 9999
        for r in rows:                                 # no career begins after a man's death: one of the two dates is wrong, and nobody can tell which
            if (r["first_year"] or 0) > dead:
                issues.add("player_teams", pid, r["team_id"], "first_year", None, f"{r['first_year']}, died {dead}", None, "W", 2)
                r["first_year"] = r["last_year"] = None
            elif (r["last_year"] or 0) > dead:
                r["last_year"] = dead if r["last_year"] == dead + 1 else None
        # spells
        k = 0
        seniors, college, elsewhere = [], [], []
        stands = {r["team_id"] for r in rows}
        for s in order:
            kind = ctx.teams[s["team"]]["kind"]
            if s["team"] not in stands and not s["note"]:       # judged to be a joke or a mistake (Nathan Taylor at Barcelona): no part of his career
                continue
            e = ev[s["team"]]
            near = [w for w in e.wd if s["start"] and w["start"] and abs(w["start"] - s["start"]) <= 1]
            w = min(near, key=lambda w: abs(w["start"] - s["start"])) if near else e.wd[0] if len(e.wd) == 1 and len([x for x in order if x["team"] == s["team"]]) == 1 else None
            sources = {"W"} | ({"D"} if w else set())
            start = s["start"] or (w and w["start"])
            end = s["end"] or (None if s["open"] else (w and w["end"]))
            if start and end and end < start:
                end = None
            start, end = (None, None) if (start or 0) > dead else (start, end if (end or 0) <= dead else dead if end == dead + 1 else None)
            if e.tm and start and any(start - 1 <= int(r["season"]) <= (end or NOW) for r in e.tm):
                sources.add("T")
            k += 1
            if any(start and abs(int(d[:4]) - start) <= 1 for d in e.ins) or any(end and abs(int(d[:4]) - end) <= 1 for d in e.outs):
                sources.add("T")
            sd = exact_day(start, min([d for d in e.ins if start and int(d[:4]) == start], default=None), w and w["start_date"])
            ed = exact_day(end, max([d for d in e.outs if end and int(d[:4]) == end], default=None), w and w["end_date"])
            out["player_spells"].append((pid, k, s["team"], start, end, sd, ed if not (sd and ed and ed < sd) else None, int(bool(s["open"])), int(s["loan"] or bool(w and w["loan"])), s["apps"], s["goals"], s["note"], "".join(x for x in "WDT" if x in sources)))
            if start:
                (elsewhere if s["note"] and SMALL_GAME.search(s["note"]) else seniors if kind in ("club", "reserve") else college if kind == "college" else elsewhere if kind == "other" else []).append((start, end, s["open"], s["team"], s["loan"]))
        in_order = {s["team"] for s in order}
        extra = [r for r in rows if r["team_id"] not in in_order]
        for r in sorted(extra, key=lambda r: (ctx.teams[r["team_id"]]["kind"] in ("national", "national youth"), r["first_year"] or 9999)):
            e = ev[r["team_id"]]                       # clubs the infobox doesn't list but the other sources prove
            stints = e.wd or [None]
            for w in stints:
                k += 1
                start, end = (w["start"], w["end"]) if w and w["start"] else (r["first_year"], r["last_year"])
                if start and end and end < start:
                    end = None
                start, end = (None, None) if (start or 0) > dead else (start, end if (end or 0) <= dead else dead if end == dead + 1 else None)
                out["player_spells"].append((pid, k, r["team_id"], start, end, w["start_date"] if w else None, w["end_date"] if w and not (w["start_date"] and w["end_date"] and w["end_date"] < w["start_date"]) else None, 0, int(bool(w and w["loan"])),
                                             (w["apps"] if w else None) if len(stints) > 1 else r["league_appearances"], (w["goals"] if w else None) if len(stints) > 1 else r["league_goals"], None, "".join(x for x in "SCLDT" if x in e.src) or "D"))
                if ctx.teams[r["team_id"]]["kind"] in ("club", "reserve") and start:
                    seniors.append((start, end, False, r["team_id"], bool(w and w["loan"])))
        seniors = career_spells(seniors, college, elsewhere)
        age_ok = not base["date_of_birth"] or int(base["date_of_birth"][:4]) >= NOW - 46
        open_ = [s for s in seniors if s[2]] if age_ok and not base["date_of_death"] else []
        current = open_[-1][3] if open_ else None
        active = bool(open_)
        if not order and tp and tp["last_season"] and int(tp["last_season"]) >= 2025 and to_int(tp["current_club_id"]) in ctx.tm_team:
            active, current = True, ctx.tm_club(to_int(tp["current_club_id"]), int(tp["last_season"]))
        c_start = min([s[0] for s in seniors] or [0]) or None
        c_end = None if active else max([s[1] or 0 for s in seniors] or [0]) or None
        for r in rows:
            r["is_current"] = int(bool(r["is_current"]) and (active or ctx.teams[r["team_id"]]["kind"] not in ("club", "reserve")) and not base["date_of_death"])
        number = None
        if current:
            cand = [(y, no) for (team, season, no), (s, g, y) in nums.items() if team == current and y >= NOW - 1]
            number = p["number"] if p and p.get("number") and p.get("current") and ctx.team_id(p["current"][0]) == current else max(cand)[1] if cand else None
        foot = tp["foot"] if tp and tp["foot"] in ("left", "right", "both") else None
        ranked = list(dict.fromkeys(x for x in [pos, *w_pos, t_pos, *c_pos, *d_pos, "Midfielder" if wide else None] if x))
        told = {x: "".join(s for s in "WCDT" if x in says[s]) or "W" for x in ranked}
        odd = doubtful_keeper(ranked, told)
        ranked = [x for x in ranked if x not in odd]
        detail = next((", ".join(r) for text in (p.get("position_text") if p else None, tp["sub_position"] if tp else None, self.wd_roles(wd, base["date_of_birth"])) if text and (r := roles(text, ranked))), None)
        line = {t for t, (a, b) in ctx.states.items() if ctx.countries.row[ctx.teams[t]["country"]]["name"] != "Montenegro"}
        whole = next((r["line_total"] for r in rows if r["team_id"] in line and r.get("line_total")), None)
        def side(t):                                   # the Soviet Union and Russia, East Germany and Germany, Yugoslavia and Serbia count as one team, as FIFA counts them
            c = ctx.teams[t]["country"]
            while ctx.countries.row.get(c, {}).get("successor_id"):
                c = ctx.countries.row[c]["successor_id"]
            return c
        same = [r for r in rows if ctx.teams[r["team_id"]]["kind"] == "national" and side(r["team_id"]) == side(main_nat["team_id"])] if main_nat else []
        def total(what):
            return add_up(r[what] for r in same) or (whole[what == "league_goals"] if whole and main_nat and main_nat["team_id"] in line else main_nat and main_nat[what])
        out["players"].append({"player_id": pid, **base, "position": pos, "position_detail": detail, "foot": foot, "height_cm": height, "career_start": c_start, "career_end": c_end if not c_start or not c_end or c_end >= c_start else None, "is_active": int(active),
                               "current_team_id": current, "current_number": number if number and number < 1000 else None, "national_team_id": main_nat["team_id"] if main_nat else None, "caps": total("league_appearances"),
                               "international_goals": total("league_goals"), "transfermarkt_id": tm_id, "page_checked": p["ts"][:10] if p else None})
        out["player_teams"] += rows
        for c, s in citizens.items():
            out["player_nationalities"].append((pid, c, "".join(sorted(s))))
        for x in odd:
            issues.add("players", pid, None, "position", pos, x, told[pos], told[x], 1)
        for i, x in enumerate(ranked, 1):
            out["player_positions"].append((pid, x, i, told[x]))
        for i, y in enumerate(youth, 1):
            out["player_youth_spells"].append((pid, i, y["team"], (y["name"] or "?")[:120], y["start"], y["end"] if not y["start"] or not y["end"] or y["end"] >= y["start"] else None, int(y["college"])))
        # other spellings: Wikipedia redirects and Wikidata's "also known as"
        names = {}
        me = norm(base["known_as"])
        pool = [base["full_name"], p.get("box_name") if p else None, one(wd, "label")] + (wd["f"].get("alias", []) if wd else []) + (ctx.titles.names.get(p["title"], []) if p else [])
        for nm in pool:
            nm = re.sub(r"\s*\([^()]*\)\s*$", "", nm or "").strip()
            key = norm(nm)
            if key and key != me and 2 < len(nm) <= 80 and not re.search(r"(?i)[:/|]|^list of|\bcareer\b|statistics|scandal|incident|controvers|transfer|goal\b|foundation|documentary|\bfamily\b|\bof\b.*\bin\b", nm):
                names.setdefault(key, nm)
        for nm in list(names.values())[:40]:
            out["player_names"].append((pid, nm))
        # seasons
        self.seasons(pid, ev, {r["team_id"] for r in rows})
        # tournaments
        best = {}
        for team, comp, year, no, club, caps in ctx.squads.get(p["title"], ()) if p else ():
            if not his(year):
                continue
            cur = best.get((team, comp))
            club = ctx.team_id(club) if club else None
            new = (year, no or (cur[1] if cur else None), club or (cur[2] if cur else None), caps if caps is not None else (cur[3] if cur else None))
            best[(team, comp)] = new
        for (team, comp), (year, no, club, caps) in best.items():
            out["tournament_squads"].append((pid, team, comp, year, no if no and no < 1000 else None, club, caps if caps is not None and caps < 400 else None))

    def wd_height(self, wd):
        try:
            h = float(one(wd, "P2048"))
        except (TypeError, ValueError):
            return None
        h = h * 100 if h < 3 else h
        return round(h) if 140 <= h <= 215 else None

    def tm_label(self, team, y):
        """A season of the match records as it is written: "2025–26", or "2025" for a club whose league runs from January to December."""
        ctx = self.ctx
        cal = ctx.calendar.get(ctx.teams[team]["country"]) and ctx.tm_league.get(team) in (*CALENDAR, None)
        return str(y) if cal else f"{y}–{(y + 1) % 100:02d}" if (y + 1) % 100 else f"{y}–{y + 1}"

    def seasons(self, pid, ev, teams):
        ctx = self.ctx
        for t in teams:
            e = ev.get(t)
            if not e:
                continue
            got = {}
            for r in e.seasons:
                k = r["start"], r["season"]
                g = got.setdefault(k, {"league": None, "la": None, "lg": None, "a": None, "g": None, "as": None, "min": None, "src": {"S"}})
                for f, v in (("la", r["league_apps"]), ("lg", r["league_goals"]), ("a", r["apps"]), ("g", r["goals"]), ("as", r["assists"])):
                    g[f] = add_up([g[f], v])
                side, lg = self.placed(t, r["division_page"], r["division"], r["start"])
                g["league"] = g["league"] or (lg if side == t else self.club_league(t, r["start"]))       # not t: he was on loan there, so it is the first team's league
            for r in e.caps:
                got[(r["year"], str(r["year"]))] = {"league": None, "la": r["apps"], "lg": r["goals"], "a": r["apps"], "g": r["goals"], "as": None, "min": None, "src": {"S"}}
            if ctx.teams[t]["kind"] not in ("national", "national youth"):
                tmy = defaultdict(lambda: [0, 0, 0, 0, 0, 0, None])
                for r in e.tm:
                    x = tmy[int(r["season"])]
                    x[0] += r["apps"]; x[1] += r["goals"] or 0; x[2] += r["assists"] or 0; x[3] += r["minutes"] or 0
                    if r["competition_id"] == ctx.tm_league.get(t):
                        x[4] += r["apps"]; x[5] += r["goals"] or 0; x[6] = r["competition_id"]
                for y, x in tmy.items():
                    k = next((k for k in got if k[0] == y), (y, self.tm_label(t, y)))
                    g = got.setdefault(k, {"league": None, "la": None, "lg": None, "a": None, "g": None, "as": None, "min": None, "src": set()})
                    g["src"].add("T")
                    g["as"] = x[2] if g["as"] is None else g["as"]
                    g["min"] = x[3]
                    if g["a"] is None or x[0] > g["a"] and x[4] > (g["la"] or 0):        # a table that nobody brought up to date: "0 matches" for Fábio Cardoso at Sevilla
                        g["a"], g["g"] = x[0], x[1]
                    if x[6] and x[4] > (g["la"] or 0) or g["la"] is None and x[6]:
                        g["la"], g["lg"] = x[4], x[5]
                    if x[6] and (x[4] or g["league"] is None):                          # Amiens stands under "Ligue 2" for all of Chadrac Akolo's seasons; the first one was in Ligue 1
                        g["league"] = self.tm_division(x[6], y) or g["league"]
            for (y, label), g in got.items():
                for part, every in (("la", ("a", "g")), ("lg", ("g",))):                    # a total below the league figure can't be true
                    if g[part] is not None and g[every[0]] is not None and g[every[0]] < g[part]:
                        g.update(dict.fromkeys(every))
                self.out["player_seasons"].append((pid, t, label, y, g["league"], g["la"], g["lg"], g["a"], g["g"], g["as"], g["min"], "".join(s for s in "ST" if s in g["src"])))

    def league_page(self, page, year=None):
        """The league a link means: its own page, the page of one of its seasons, or the league that had this name in that year. 0: women's, futsal and indoor leagues."""
        for t in (page, leagues.season_name(page)):
            t = leagues.meant(t, year, self.ctx.titles.final) if t else None
            if t and (t in self.leagues or t in self.other_leagues):
                return self.leagues.get(t, 0)

    def tm_division(self, code, year):
        """The league that a code of the match records stands for in that year: "SC1" was the Scottish Premier League in 2012–13 and is the Scottish Premiership since then."""
        lg = self.tm_comp.get(code)
        return lg and self.leagues.get(leagues.meant(self.title_of(lg), year, self.ctx.titles.final)) or lg

    def league_id(self, page, text, team, year=None):
        """The division of one season row. Later rows usually leave out the link, so what the words mean in that country was learnt beforehand.
        "First Division" may link to the page of the whole Football League: then the words say more than the link."""
        cid = self.league_page(page, year) if page else None
        if cid == 0:
            return None
        country = self.ctx.teams[team]["country"]
        if country in self.unnamed and (own := leagues.division(self.unnamed[country], leagues.meant(page, year, self.ctx.titles.final) if page else None, text, year)):
            own = self.leagues.get(own) or self.leagues.get(self.ctx.titles.final(own))
            if own and self.existed(own, year):
                return own
        if cid and not self.existed(cid, year):
            cid = None
        key = fold(text or ""), country
        votes = [(lg, years, weight) for words, weight in ((self.division_words, 1), (self.system_words, 0.5)) for lg, years in words.get(key, {}).items() if self.existed(lg, year)] if key[0] else []
        count = lambda v: sum(v[1].values())
        home = [v for v in votes if self.league_home.get(v[0]) == country]
        if cid and cid not in self.systems:
            if country and self.league_home.get(cid) not in (country, None):      # "Ligue 1" on an Algerian club's row, linked to France's league
                n = sum(map(count, votes))
                if sum(map(count, home)) >= max(4, 0.8 * n):
                    return leagues.nearest(home, year)
                if n < 4 and len(own := self.named_at_home(key[0], country, year)) == 1:
                    return own.pop()                   # "Süper Lig" on a page from Northern Cyprus: no other page of that country says what it means there
            return cid
        if n := sum(map(count, home)):                     # one link to the Dutch "Eerste Klasse" on a Belgian club's row says nothing about the next row; Yugoslavia's league was home to Vardar
            gone = lambda v: (self.ctx.countries.row.get(self.league_home.get(v[0])) or {}).get("is_former")
            votes = [v for v in votes if v in home or count(v) > n or gone(v)]
        found = leagues.nearest(votes, year) or cid
        if not found and not page and key[0] and (lg := self.league_page(text.strip(), year)) and self.league_home.get(lg) == country and self.existed(lg, year):
            return lg                                  # the name of the league, without a link
        return found

    def named_at_home(self, words, country, year):
        """The leagues of a country whose name ends in these words: "KTFF Süper Lig"."""
        if self.home_names is None:
            self.home_names = defaultdict(set)
            for t, lg in self.leagues.items():
                if self.league_kind[lg] == "league":
                    self.home_names[self.league_home.get(lg)].add((" " + fold(base_title(t)), lg))
        return {lg for name, lg in self.home_names[country] if words and name.endswith(" " + words) and self.existed(lg, year)}

    def check_lives(self):
        """A league's last year that can't be right: before its first one, or many seasons came after it (Estonia's Meistriliiga "folded" in 1944 and was founded again)."""
        after, total = Counter(), Counter()
        for (page, _, _, year), n in self.ctx.divisions.items():
            lg = self.league_page(page, year) if page and year else None
            if lg:
                z = self.league_life.get(lg, (None, None))[1]
                total[lg] += n
                after[lg] += n if z and year > z else 0
        for lg, (a, z) in self.league_life.items():
            if z and (a and z < a or after[lg] * 2 > total[lg] or after[lg] >= 10 and after[lg] * 10 >= total[lg]):
                self.league_life[lg] = a, None

    def existed(self, league, year):
        a, z = self.league_life.get(league, (None, None))
        return not year or (not a or year >= a) and (not z or year <= z)

    def league_land(self, page, year, team):
        """The country of the league that a row links to. None when the club has played in the leagues of that country too, like FC Andorra in Spain."""
        land = self.league_home.get(self.league_page(page, year)) if page else None
        if team not in self.guests:
            self.guests[team] = {self.league_home.get(lg) for y in range(1888, NOW + 1) for lg in [self.club_league(team, y)] if lg}
        return None if land in self.guests[team] else land

    def learn_divisions(self):
        """'Second Division' on an English club's row -> the page that such rows link to, year by year ("NASL" was one league until 1984 and another one from 2011)."""
        self.division_words, self.system_words = {}, {}
        for (page, words, club, year), n in self.ctx.divisions.items():
            cid, team = self.league_page(page, year) if page else None, self.ctx.team_id(club)
            if cid and team and fold(words) and self.existed(cid, year):
                to = self.system_words if cid in self.systems else self.division_words
                to.setdefault((fold(words), self.ctx.teams[team]["country"]), defaultdict(Counter))[cid][year] += n

    def tables_of(self, r):
        """(start year, season, [(league, table)]) of one page such as "1965–66 La Liga"."""
        ctx, out = self.ctx, []
        year, label = season_of_page(r["title"], (r["fields"].get("prevseason") or [""])[0]) if r.get("standings") else (None, None)
        name = leagues.season_name(r["title"]) or ""
        whole = self.league_page(r["title"], year) if year else 0
        if not year or whole == 0 or leagues.another_sport(r["title"], r.get("cats") or ()):        # women's, futsal and indoor leagues
            return year, label, out
        link_of = {fold(c[1]): c[0] for t in r["standings"] for c in t["clubs"] if c[0]}
        heads, called = {fold(h) for t in r["standings"] for h in t["at"]}, {fold(name): whole}             # called: what the page calls its leagues
        for t in r["standings"]:
            link, says = t["box"] or (None, None)
            if not link and says and fold(says) not in heads and len({_rank(says), _rank(name)} - {None}) == 2:
                t["box"] = None                        # the page of the Lebanese Third Division, with a box copied from the Premier League
            elif t["box"] and (lg := self.boxed(t["box"], year)):
                called.setdefault(fold(says or ""), lg)
        astray = [t for t in r["standings"] if t["box"] and stray_box(t, r["standings"])] if whole and whole not in self.systems else []
        for t in astray:
            t["box"] = None
        for t in r["standings"]:
            for c in t["clubs"]:
                c[0] = c[0] or link_of.get(fold(c[1]))
            linked = [ctx.in_time(i, year) for c in t["clubs"] if c[0] and (i := ctx.team_id(c[0]))]
            lg, by = self.table_league(t, whole, called, year)
            if t["doubt"] > 1 or lg == 0 or not linked:
                continue
            link, says = t["box"] or (None, None)
            if lg and by == "box" and not link and not self.plays_there(linked, lg):       # "Ligue 1", without a link, in the Congo
                lg = None
            if lg is None:                             # "National League" leads to no league's page, but the players' tables say what it is
                same = set(fold(f"{says or ''} {name}").split())
                for words in (*(h for h in reversed(t["at"]) if fold(h).split()[:1] and fold(h).split()[0] in same), says, name):
                    lg = lg or words and not _PLAIN.match(words) and self.league_id(None, words, linked[0], year) or None
            elif lg in self.systems or not self.existed(lg, year):
                lv = min(self.league_levels.get(lg) or [(0, None, None)], key=lambda z: max((z[1] or 0) - year, year - (z[2] or 9999), 0))[0]
                own = [] if link or lg not in self.systems else [says]                # "Irish League Premier Division" says more than "Premier Division", which is the Republic's
                for h in (*own, *reversed(t["at"]), name):        # "1950–51 Football League" has a table for each division
                    words = _TABLE_WORDS.sub("", h or "").strip(" –-:")
                    x = self.league_id(None, words, linked[0], year) if words and (lg in self.systems or not _PLAIN.match(words)) else None
                    if x and lg in self.systems and (x in self.systems and h is says or self.league_home.get(x) != self.league_home.get(lg)):
                        continue
                    if x and (lg in self.systems or not link or not lv or abs((self.level_in(x, year) or lv) - lv) < 2):       # Italy's Prima Divisione of 1933 was the third level, not the Serie A before the Serie A
                        lg = x
                        break
            if lg in self.systems:                     # the Football Conference before it was split in 2004
                one, when = leagues.ONE_DIVISION.get(self.title_of(lg), (None, ()))
                lg = any(a <= year <= z for a, z in when) and self.leagues.get(one) or lg
            if lg and self.existed(lg, year):
                out.append((lg, by, t))
        named = {lg for lg, by, _ in out if by == "heading"}
        return year, label, [(lg, t) for lg, by, t in out if by == "heading" or lg not in named or not _LEAGUE_WORD.search(_TABLE_WORDS.sub("", (t["at"] or [""])[0]))]       # "First League" below "Bundesliga" is another one

    def plays_there(self, clubs, league):
        """Are these clubs, or some of them, from the country of the league?"""
        home = self.league_home.get(league)
        near = {home} | (BRITISH if home in BRITISH else set())
        return not home or sum(self.ctx.teams[t]["country"] in near for t in clubs) * 5 >= len(clubs)

    def read_tables(self):
        """Who stood in the table of each season of a league: (team, year) -> {league: (season, place)}."""
        ctx, tables, pages, n = self.ctx, self.league_tables, 0, Counter()
        for r in ctx.facts["competition"]:
            year, label, found = self.tables_of(r)
            by = defaultdict(lambda: defaultdict(list))
            for lg, t in found:
                by[lg][t["doubt"], ("table", "list", "grid").index(t["kind"])].append(t)
            for lg, kinds in by.items():
                most = max(sum(len(t["clubs"]) for t in ts) for ts in kinds.values())
                size = lambda ts: sum(len(t["clubs"]) for t in ts)
                first = min(k for k, ts in kinds.items() if size(ts) * 2 >= most)
                best = kinds[first] + (kinds[0, 1] if first == (0, 0) and size(kinds.get((0, 1), ())) > size(kinds[first]) else [])      # only the six best are in a table, but all twelve teams are listed
                near = {self.league_home.get(lg)} - {None}
                near |= BRITISH if near & BRITISH else set()
                who = {}                               # by link and name: "Southampton II" of the second division links to the same page as Southampton of the first
                for title, name, _, _ in (c for t in best for c in t["clubs"]):
                    if team := self.club_in_table(title, name, near, year, n):
                        who[title, fold(name)] = team
                        n["clubs"] += 1
                club = lambda c: who.get((c[0], fold(c[1]))) or self.club_in_table(c[0], c[1], near, year, Counter())
                named = lambda ts: [{**t, "clubs": [[club(c), c[2]] for c in t["clubs"]]} for t in sorted(ts, key=lambda t: t.get("pos", 0)) if t["kind"] == "table"]
                place = standings.final_places(named(t for ts in kinds.values() for t in ts), named(r["standings"]), {*who.values()}, year >= SEASON_NOW)
                for team in {*who.values()}:
                    old = tables[(team, year)].get(lg)
                    if not old or old[0] == label and not old[1]:
                        tables[(team, year)][lg] = label, place.get(team)
                    elif old[0] != label:
                        self.same_year[(team, year)].append((lg, label, place.get(team)))
                n["places"] += len(place)
                there = {*who.values()}
                for title, name, _, ground in (c for ts in kinds.values() for t in ts for c in t["clubs"]):        # the list of the teams and where they play
                    if ground and (team := who.get((title, fold(name))) or title and self.club_in_table(title, name, near, year, Counter())) in there:
                        here = self.league_grounds[(team, year)].setdefault(lg, [])
                        here += [ground] if ground not in here else []
                pages += 1
        for (team, year), found in list(tables.items()):        # "Strasbourg" in the fifth level while Strasbourg play in the first: their second team
            level = {lg: self.level_in(lg, year) for lg in found if self.league_kind[lg] == "league" and lg not in self.systems}
            for lg in second_teams(level, found)[0]:
                row = found.pop(lg)
                n["second teams"] += 1
                grounds = self.league_grounds.get((team, year), {}).pop(lg, [])
                if sides := [s for s in ctx.sides.get(team, ()) if ctx.teams[s]["kind"] == "reserve" and self.founded(s) <= year + 1]:
                    tables[(sides[0], year)].setdefault(lg, row)
                    self.league_grounds[(sides[0], year)].setdefault(lg, grounds)
        log(f"league tables read: {pages:,} with {n['clubs']:,} clubs and {n['places']:,} final places, {n['by name']:,} of them by name only, {n['second teams']:,} of a second team under the first one's name; clubs nobody knows: {n['unknown']:,}")

    def founded(self, team):
        """The year in which a team began, as far as its page or Wikidata says; 0 when they don't."""
        p = self.ctx.teams[team].get("page") or {}
        return int((p.get("founded") or iso_date(self.ctx.wd.one(team, "P571"))[0] or "0")[:4])

    def boxed(self, box, year):
        """The league that the box of a season names; without a link its full name has to be the title of a league's page."""
        link, label = box
        if label in leagues.DIVISIONS:
            return self.leagues.get(label)
        return self.league_page(link or label, year) if link or label else None

    def table_league(self, t, page, called, year):
        """The league of one table. A heading that is the name of the page's league, of one on its boxes or of a part of these ("Nord" under
        "Regionalliga") goes first, then comes the box above the table, then the page. Returns it with what named it. called: what the page calls its leagues."""
        for h in reversed(t["at"]):
            words = fold(_TABLE_WORDS.sub("", _COMPASS.sub("", h or "")))
            if called.get(words):
                return called[words], "heading"
            for lg in {lg for lg in called.values() if lg} if words else ():
                if len(words) < 40 and (own := leagues.division(self.unnamed.get(self.league_home.get(lg)), self.title_of(lg), h, year)):
                    return self.leagues.get(own) or self.leagues.get(self.ctx.titles.final(own)), "heading"
                if words in self.names_of(lg):
                    return lg, "heading"
                if part := self.part_of(lg, words, year):
                    return part, "heading"
        lg = self.boxed(t["box"], year) if t["box"] else None
        return (page, "page") if lg is None else (lg, "box")

    def title_of(self, league):
        if not self.league_titles:
            self.league_titles = {lg: t for t, lg in self.leagues.items()}
        return self.league_titles.get(league)

    def names_of(self, league):
        """What a league is called, folded: the title of its page and those that lead to it."""
        if league not in self.league_names:
            if not self.league_index:
                for t, lg in self.leagues.items():
                    if self.league_kind[lg] == "league":
                        self.league_index[fold(base_title(t)), self.league_home.get(lg)].append(lg)
            t, home = self.title_of(league), self.league_home.get(league)
            own = {fold(base_title(x)) for x in [t, *self.ctx.titles.names.get(t, ())] if x} - {""}
            self.league_names[league] = {x for x in own if self.league_index.get((x, home), [league]).count(league)}       # "Regionalliga Nord" has a page of its own
        return self.league_names[league]

    def part_of(self, league, words, year):
        """"Nord" on a page about the Regionalliga, "Third Division North" on one about the Football League: the league that has a page of its own."""
        home, level, names = self.league_home.get(league), self.level_in(league, year), self.names_of(league)
        if not self.league_others:
            for t, lg in self.leagues.items():
                for name in self.names_of(lg) if self.league_kind[lg] == "league" else ():
                    self.league_others[name, self.league_home.get(lg)].append(lg)
        for name, words in [(name, w) for w in dict.fromkeys((words, _SIDES.get(words, words))) for name in ("", *sorted(names, key=len))]:
            k = f"{name} {words}".strip(), home
            for lg in (*self.league_index.get(k, ()), *self.league_others.get(k, ())):        # the titles of the pages first, then the names that lead there
                if lg != league and lg not in self.systems and self.existed(lg, year) and (league in self.systems or name or words.startswith(tuple(names)) or level and self.level_in(lg, year) == level):
                    return lg

    def club_in_table(self, title, name, near, year, n):
        ctx = self.ctx
        team = ctx.team_id(title) if title else None
        if not team and near:
            team = not title and ctx.usual(fold(name), near, set(), year=year) or None
            if not team or not ctx.alike(name, team):  # "Hampton" in the Midland League isn't Hampton & Richmond Borough, whatever most pages mean by it
                team = ctx.at_home(name, near, year)
            n["by name" if team else "unknown"] += 1
        if not team:
            return None
        team = ctx.in_time(team, year)
        if ctx.teams[team]["kind"] == "club" and ctx.is_side(name, team):
            team = ctx.side_of(team, name)             # [[FC Bayern Munich|Bayern Munich II]]
        return team if ctx.teams[team]["kind"] in ("club", "reserve", "youth", "college", "other") else None

    def league_of_category(self, cat):
        """"La Liga players" -> La Liga. None for a club's players, and for a whole system of leagues ("English Football League players")."""
        if cat not in self.cat_leagues:
            m = re.fullmatch(r"(.+) players", cat)
            lg = self.leagues.get(leagues.meant(m[1], None, self.ctx.titles.final)) if m else None
            self.cat_leagues[cat] = lg if lg and self.league_kind[lg] == "league" and lg not in self.systems else None
        return self.cat_leagues[cat]

    def learn_club_leagues(self):
        """(club, year) -> how often each league is named for it: in its players' tables, on its season page, in the league's table and in the match records."""
        votes, cache = self.club_leagues, {}
        for (team, year), found in self.league_tables.items():
            for lg in found:
                if self.league_kind[lg] == "league" and lg not in self.systems:
                    votes[(team, year)][lg] += 12
        for (page, words, club, year), n in self.ctx.divisions.items():
            team = self.ctx.team_id(club)
            if team and year:
                k = page, words, self.ctx.teams[team]["country"], year
                lg = cache[k] if k in cache else cache.setdefault(k, self.league_id(page, words, team, year))
                if lg and self.league_kind[lg] == "league" and lg not in self.systems:
                    votes[(team, year)][lg] += n
        for (team, year), (label, r) in self.ctx.team_seasons.items():
            lg = self.league_id(*r["league"], team, year)
            if lg and self.league_kind[lg] == "league" and lg not in self.systems:
                votes[(team, year)][lg] += 5
        for c, y, code in self.tm.execute("SELECT club_id, season, league_id FROM club_seasons WHERE league_id IS NOT NULL AND league_games >= 10"):
            team, lg = self.ctx.tm_club(int(c), int(y)), self.tm_division(code, int(y))
            if team and lg:
                votes[(team, int(y))][lg] += 9

    def club_league(self, team, year):
        """The league a club played in, when at least four records name one and most of them agree."""
        v = self.club_leagues.get((team, year))
        lg, n = v.most_common(1)[0] if v else (None, 0)
        return lg if n >= 4 and n >= 0.6 * sum(v.values()) else None

    def placed(self, team, page, words, year):
        """(team, league) of one season row. When the league isn't the one that his club was in, the row is about its second team ("Club Brugge" in
        the second division, where Club NXT played), or one of the two is a slip."""
        lg, own, kind = self.league_id(page, words, team, year), self.club_league(team, year), self.ctx.teams[team]["kind"]
        if not own or lg == own or lg and (self.league_kind[lg] != "league" or self.group_of(lg, own, year)) or kind not in ("club", "reserve"):
            return team, lg
        low, high, there = self.level_in(lg, year), self.level_in(own, year), self.league_tables.get((team, year), {})
        told = own in there and lg not in there and not (low and high and low - high > 1)       # the league's own list of that season knows
        if kind == "reserve":
            return team, own if lg and told else lg
        if not lg:
            return team, own if self.may_mean(page, words, own, year) else None
        sides = [t for t in self.ctx.sides.get(team, ()) if self.ctx.teams[t]["kind"] == "reserve"] if not low or not high or low >= high else []      # never above the first team
        for side in sides:
            if self.club_leagues.get((side, year), {}).get(lg):
                return side, lg
        if lg in there:                                # India's qualifiers of autumn 2021 and its league of 2021-22 both had Rajasthan United
            return team, lg
        if lg in (self.club_league(team, year - 1), self.club_league(team, year + 1)):       # they went up or down that year
            return team, own if told else lg           # Arne Friedrich's page has Arminia Bielefeld in the Bundesliga in 2000–01, when they were 13th of the second one
        for side in sides:                             # nobody says where the second team was that year, but it was in this league just before or after
            if not self.club_leagues.get((side, year)) and any(self.club_leagues.get((side, year + d), {}).get(lg) for d in (-1, 1, -2, 2)):
                return side, lg
        land = self.ctx.countries.row.get(self.ctx.teams[team]["country"]) or {}
        deep, until = leagues.FIRST_TEAMS_ONLY.get(land.get("name"), (0, 0))
        if low and high and low - high >= 2 and not (low <= deep and year <= until):
            return self.ctx.side_of(team, "B"), lg     # no club falls two levels for one season
        return team, own

    def group_of(self, lg, whole, year):
        """The Regionalliga Süd is one of the groups of the Regionalliga. The Segunda División B isn't a part of the Segunda División: it was a level lower."""
        low, high = self.level_in(lg, year), self.level_in(whole, year)
        return (self.title_of(lg) or "").startswith(f"{self.title_of(whole)} ") and (not low or not high or low == high)

    def fits(self, team, page, words, year):
        """Was this club in the league of a season row that year? 2: the league's own list has it, 1: the players' pages say so, 0: it was in another one, None: nobody knows."""
        lg, own = self.league_id(page, words, team, year), self.club_league(team, year)
        if not lg or self.league_kind[lg] != "league":
            return None
        if lg in self.league_tables.get((team, year), ()):
            return 2
        return int(lg == own or self.group_of(lg, own, year) or self.group_of(own, lg, year)) if own else None

    def homonym(self, team, name, page, words, year):
        """The one other club of this name in the table of the league that a season row gives, when the club it links to isn't there."""
        lg = self.league_id(page, words, team, year)
        if not self.in_league:
            for (t, y), found in self.league_tables.items():
                for x in found:
                    self.in_league[x, y].add(t)
        there = self.in_league.get((lg, year), ())
        if len(there) < 6 or self.league_kind[lg] != "league" or self.club_league(team, year) == lg or there & {team, *self.ctx.sides.get(team, ())}:
            return None
        found = [t for t in there if self.ctx.teams[t]["kind"] == "club" and fold(name) in self.ctx.teams[t]["match_names"]]
        return found[0] if len(found) == 1 else None

    def may_mean(self, page, words, own, year):
        """Can a row without a league mean the one that his club was in? Its link leads to a league of another time, or it only says "1"."""
        level, old = self.level_in(own, year), self.league_page(page, year) if page else None
        if old:
            its = {r[0] for r in self.league_levels.get(old) or ()}
            return self.league_kind[old] == "league" and (not its or not level or min(abs(level - x) for x in its) <= 1)
        return old is None and bool(level) and (words or "").strip(" .").upper() in (str(level), "I" * level if level < 4 else "IV")

    def level_in(self, league, year):
        """The level of a league in the season that began in this year: England's First Division was the first until 1991-92 and the second after that."""
        off = lambda r: max((r[1] or 0) - year, year - (r[2] or 9999), 0)
        best = min(self.league_levels.get(league) or (), key=off, default=None)
        return best[0] if best and off(best) <= (0 if league in self.systems else 1) else None      # one year beside the known time is allowed

    # ---------------------------------------------------------------- a manager's rows
    def manager(self, pid, wd, base, heads, staff, is_player):
        out, ctx = self.out, self.ctx
        tmid = one(wd, "P2447")
        rows = [(pid, i, s["team"], s["from"], s["from_p"] if s["from"] else None, s["to"], s["to_p"] if s["to"] else None, int(s["current"] and not base["date_of_death"]), s["role"], *(s["wdl"] or (None,) * 4), "".join(x for x in "WSLDT" if x in s["src"]), len(s["src"]), int(s["confirmed"])) for i, s in enumerate(heads, 1)]
        out["manager_spells"] += rows
        out["managers"].append({"manager_id": pid, "player_id": pid if is_player else None, **base, "transfermarkt_id": int(tmid) if tmid and tmid.isdigit() else None})
        self.manager_career(out["managers"][-1], rows)
        for i, s in enumerate(staff, 1):
            out["staff_spells"].append((pid, i, s["team"], (s["name"] or "?")[:120], s["role"][:60], s["start"], s["end"] if not s["start"] or not s["end"] or s["end"] >= s["start"] else None, int(bool(s["open"]))))


_TABLE_WORDS = re.compile(r"(?i)\b(?:(?:final|league|full|overall) )*(?:tables?|standings?|classification|rankings?|season)\b")
_COMPASS = re.compile(r"(?i)\s*\((?:north|south|east|west|cent)[\w /-]*\)\s*$")          # "Regionalliga Süd (South)"
_LEAGUE_WORD = re.compile(r"(?i)league|lig[ae]|ligue|divisi|serie|deild|klasse|class\b|premiership")
_SIDES = {"south": "sud", "north": "nord", "southwest": "sudwest", "south west": "sudwest", "northeast": "nordost", "north east": "nordost"}       # in German
_RANKS = [re.compile(rf"(?i)\b(?:{w})\b") for w in ("premier|first|top|1st|1", "second|2nd|2", "third|3rd|3", "fourth|4th|4")]


def _rank(name):
    """The place among the divisions that a name tells: "Lebanese Third Division" -> 2 (counted from 0)."""
    return next((i for i, rx in enumerate(_RANKS) if rx.search(name or "")), None)


_PLAIN = re.compile(r"(?i)^(?:(?:first|second|third|fourth|premier|top|senior|one|two|three|four|[1-9a-d]|division|league|group|section|class|serie|series|liga)\b\W*)+$")        # says nothing without its country
_HALF = re.compile(r"(?i)\b(?:clausura|verano|finalización|segundo torneo|closing)\b")


def season_of_page(title, before=""):
    """(year, season) of a page like "1965–66 La Liga" or "Primera División – Clausura 2000". A Clausura that follows last year's Apertura belongs to the season that began then."""
    spans = [season_of(m.group()) for m in SEASON.finditer(title)]
    year, label = next((x for x in spans if x[0]), (None, None))
    if year and len(label) == 4 and _HALF.search(title) and (prior := season_of(before)[0]) == year - 1:
        return prior, f"{prior}–{year % 100:02d}"
    return year, label


# ==================================================================== teams, grounds, competitions
def pulled_down(r):
    """Closed or demolished, and not built anew since: Estadio Palogrande was pulled down in 1993 and opened in 1994."""
    return any(d and not (r["opened"] and d < r["opened"]) for d in (r["closed"], r["demolished"]))


_TOWN_KIND = re.compile(r"(?i)\b(?:city|town|municipality|municipalit[àé]|village|commune|comune|settlement|metropolis|capital|megacity|seat|locality|burgh|borough|urban|rural community|community of cyprus|populated place|chōchō)\b")
_REGION_KIND = re.compile(r"(?i)\b(?:state|province|county|region|governorate|prefecture|council area|country|autonomous|oblast|krai|department|voivodeship|territory|division|constituent)\b")
_PART_KIND = re.compile(r"(?i)\b(?:district|borough|area|part|quarter|suburb|neighbou?rhood|ward|demarcation|arrondissement|barrio|locality|sector)s? (?:of|in) (?:the )?([^|]+?)(?: \||$)")
_REGION = re.compile(r"(?i)\((?:[\w.]+ )*(?:state|province|region|department|county|governorate|prefecture)\)$|\b(?:province|county|region|department|governorate|prefecture|oblast|krai|voivodeship|state)$")
_PART = re.compile(r"(?i)\((?:area|suburb|district|neighbou?rhood|quarter|borough|ward)\)$|\bdistrict$")
_NO_TOWN = re.compile(r"(?i)\b(?:road|street|avenue|boulevard|blvd|highway|motorway|lane|drive|way|route|weg|allee|ulitsa|ulica|prospekt|rue|via|viale|piazza|piazzale|corso|calle|avenida|av|rua|carretera|calzada|jalan|marg|interstate|university|college|campus|stadium|park|square|plaza|complex|postcodes?|postal)\b|\bst(?:$|\.?\s*&)|stra(?:ß|ss)e\b|\d|^.$")


# where a club's page says it is at home: "Football clubs in London", "Sport in Grimsby", "is a football club based in Horwich, Greater Manchester"
_CLUBS_IN = re.compile(r"(?i)^(?:(?:defunct|former|professional|amateur|men's|association|military|jewish) )*(?:football|soccer|association football) (?:clubs?|teams?)(?: (?:based|established))? in (?:the )?(?:city of )?(.+)$")
_GROUNDS_IN = re.compile(r"(?i)^(?:(?:defunct|former|demolished|association|football|soccer|sports?|multi-purpose) )*(?:venues|stadiums|grounds|arenas) in (?:the )?(?:city of )?(.+)$")       # not "Rugby union stadiums in London", which Watford's ground was
_STATES = {"australia": {"victoria", "new south wales", "queensland", "south australia", "western australia", "tasmania", "northern territory", "australian capital territory"},       # states that share their name with towns elsewhere
           "united states": set("alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi "
                                "missouri montana nebraska nevada ohio oklahoma oregon pennsylvania tennessee texas utah vermont virginia wisconsin wyoming".split()) | {"new hampshire", "new jersey", "new mexico", "north carolina", "north dakota", "rhode island", "south carolina", "south dakota", "west virginia"}}
_SPORT_IN = re.compile(r"(?i)^(?:(?:defunct|multi-sport) )*sports?(?: clubs| teams)?(?: and teams| clubs)? in (?:the )?(?:city of )?(.+)$")
_CAPITAL = r"[A-ZÀ-ÞĀ-ŽȘȚ‘’'ʻ0-9][\w’'‘ʻ`.\-–/]*"
_BASED_IN = re.compile(r"\b(?:based|located|situated|headquartered|hailing|playing|plays|club|team|side|representing) (?:in|from|at|out of) (?:the )?((?:[a-z]+ ){0,5}?" + _CAPITAL + r"[^;(\n]{0,90})")
_THEN = re.compile(r"(?<!\bSt)(?<!\bSta)(?<!\bSte)\. |\.$|\b(?:which|that|who|and|currently|founded|playing|competing|where|with|whose|competes?|plays?|established|formed|moving|being|on the|based)\b")
_WITHIN = re.compile(r",? (?:a |an |the )?(?:[a-z-]+ )?(?i:neighbou?rhoods?|districts?|areas?|regions?|suburbs?|suburban town|parts?|quarters?|sections?|boroughs?|settlement|town|village|municipality|city|wards?) (?:of|in|outside|near) (?:the )?(?:city of |capital )?| in (?:the )?(?:city of |capital )?")
_AROUND = re.compile(r"(?i)[ -](?:metropolitan area|metroplex|metro area|agglomeration|urban area|conurbation|capital[- ]region|area(?! (?:of|in)\b))\b.*$")
_QUARTER = re.compile(r"^(?:(?:North|South|East|West|Central|Greater|Inner|Outer|Northern|Southern|Eastern|Western|Downtown)[- ]?(?:East|West|Eastern|Western|Central)? ?)+(?=[A-ZÀ-Þ])")
_A_NAME = re.compile(r"(?:[A-ZÀ-ÞĀ-ŽȘȚ‘’'ʻ][\w’'‘ʻ`.\-–]+|de|del|la|las|los|el|al|da|do|dos|di|du|des|le|les|sur|sous|am|an|der|im|bei|ob|unter|upon|on|the|y|e|i|ved|på)(?: |$)")
_LEAGUE = re.compile(r"(?i)\b(?:liga|league|division|divisi[oó]n|divis[ãa]o|serie|championship|deild|stadium|stadion|arena|cup|premier|first|second|third|tier|ligue|bundesliga|superliga|eredivisie|veikkausliiga|allsvenskan|eliteserien|campionato|campeonato)\b")
_NOT_A_CITY = {fold(x) for x in "Bedfordshire Berkshire Buckinghamshire Cambridgeshire Cheshire Cornwall Cumbria Derbyshire Devon Dorset Essex Gloucestershire Hampshire Herefordshire Hertfordshire Kent Lancashire Leicestershire Lincolnshire Merseyside Norfolk "
               "Northamptonshire Northumberland Nottinghamshire Oxfordshire Rutland Shropshire Somerset Staffordshire Suffolk Surrey Sussex Warwickshire Wiltshire Worcestershire Yorkshire Trafford Tameside Wirral Sefton Kirklees Calderdale Knowsley Mayenne Vienne Creuse Meuse".split()}
_TOWN_OF = {"Orlando Pirates F.C.": "Johannesburg"}                 # from the township of Orlando in Soweto, not from Florida
_CITY_STATES = {"singapore", "san marino", "gibraltar", "monaco", "macau", "hong kong"}


class Towns:
    """Tells the town in "Highbury, London, England", "RN6, Bamako, Mali" and "Mackay, Queensland, Australia"."""

    def __init__(self, countries, places=(), venues=()):
        """countries: their names; places: (name, what Wikidata calls it, how many clubs and grounds are there) of the towns and regions that clubs and grounds name;
        venues: the location links of every ground, to learn which names are regions and which cities have districts."""
        self.countries, towns, regions, parts = {fold(c) for c in countries}, Counter(), Counter(), {}
        for name, kind, n in places:
            if _TOWN_KIND.search(kind):
                towns[self.plain(name)] += n
            elif _REGION_KIND.search(kind):
                regions[fold(name)] += n
            for m in _PART_KIND.finditer(kind):        # Fulham is an "area of London", Khamovniki a "district of Moscow"
                parts.setdefault(self.plain(name), m[1].strip())
        self.seats = {x for x, n in towns.items() if n > 2 * regions[x]}          # "Victoria" is a town in one country and a state in another
        self.known, self.towns = regions, towns
        self.own_title = {fold(base_title(t)) for links in venues for t in links if re.search(r"\(.*\)$", t) and _REGION.search(t)}       # there is a "São Paulo (state)", so a link to "São Paulo" means the city
        self.loose = {fold(name) for name, kind, _ in places if re.search(r"(?i)\bdistrict of|\bquarter\b|\binner city\b", kind)}
        self.city = {x: c for x, c in parts.items() if self.plain(c) in self.seats and self.plain(c) != x and fold(c) not in self.countries and regions[fold(c)] * 2 < towns[self.plain(c)]}
        self.before = defaultdict(set)
        for links in venues:
            names = [fold(x) for x in self.names(links)]
            for a, b in zip(names, names[1:]):
                self.before[b].add(a)
        self.regions = ({x for x, prior in self.before.items() if len(prior) >= 4} | set(regions)) - self.seats

    @staticmethod
    def plain(name):
        return fold(re.sub(r"(?i)^(?:city|municipality) of | municipality$", "", name))

    def names(self, links):
        return [x for t in links if not _REGION.search(t) and not _PART.search(t) for x in dict.fromkeys(p.strip() for p in base_title(t).split(",")) if x and fold(x) not in self.countries]

    def best(self, linked, written=()):
        """Of the towns in one line: the first, or a later one that is known for its districts."""
        for x in linked:
            if fold(x) in self.city:
                return self.city[fold(x)]
        seats = [x for x in linked if fold(x) in self.seats or fold(x) in self.own_title and self.towns[fold(x)]]
        great = lambda x: len(self.before[fold(x)]) >= 3 and self.towns[fold(x)] >= 5 and not self.known[fold(x)]
        if len(seats) == 1 and fold(seats[0]) in self.loose:         # only [[Başakşehir]] is a link in "Başakşehir, Istanbul"
            seats += [x for x in written if fold(x) in self.seats and x != seats[0]]
        return next((x for x in seats[:0:-1] if great(x)), None) or (seats[0] if seats else None)

    def pick(self, text, links, areas):
        """links: the page titles in the location; areas: the places that Wikidata names."""
        near = []
        for a in areas:
            a = re.sub(r"(?i)^.*\barrondissement (?:of|de) |^(?:city|municipality|town) of | municipality$", "", re.sub(r"^London Borough of .+|^City of Westminster$", "London", a or ""))
            near += [x for x in (re.sub(r"(?i) (?:city|town)$", "", a), a) if x and fold(x) not in self.countries | self.regions and not _REGION.search(x)]      # "Glasgow City" is Glasgow; Salt Lake City keeps its name
        same = {fold(x) for x in near}
        linked, written = self.names(links), self.names([x for x in re.split(r"[,\n]", text) if x.strip()])
        if "Cape Verde" in text or "Cape Verde" in links:                 # Santiago is an island there
            linked, written = ([x for x in xs if fold(x) != "santiago"] for xs in (linked, written))
        town = lambda x: fold(x) not in self.regions and (not _NO_TOWN.search(x) or fold(x) in same)
        return self.best(linked, written) or self.best(written) or self.best(near) or next((x for x in linked if fold(x) in same), None) or next(filter(town, linked + written), None) \
            or (near[-1] if near else None) or next((x for x in linked + written if self.towns[fold(x)]), None) or next((base_title(x).split(",")[0] for x in links if _PART.search(x) or fold(base_title(x)) in self.countries and self.towns[fold(base_title(x))]), None)


    def tidy(self, x):
        """"La Plata Partido" is La Plata, "Westfield Falkirk Scotland" is Falkirk, and "Arthur & Mary Sts" is no town."""
        if not x:
            return None
        y = re.sub(r"^London Borough of .+", "London", x)
        y = re.sub(r"(?i)^(?:canton|commune|municipality|city|(?:(?:county|metropolitan|royal) )?borough) of (?:the )?| (?:partido|canton|municipality|city municipality)$", "", y)
        if y != x and (self.is_town(y) or x.endswith("Partido")):
            return y
        if self.is_town(x):
            return x
        if x.startswith("Canton of ") or re.search(r"(?i)&|\bcnr\b|\bcorner\b|\b(?:sts?|ave?|rd)\.?$", x):
            return None
        words = re.sub(r"(?i) district$", "", x).split()
        if x.endswith("istrict") and self.is_town(" ".join(words)):
            return " ".join(words)
        if len(words) > 2 and fold(words[-1]) in self.countries:
            return next((w for a in range(len(words) - 1) if self.towns[fold(w := " ".join(words[a:-1]))]), x)
        return x

    def abroad(self, areas, own=()):
        """Armenia in Colombia and Trinidad in Bolivia bear the names of countries. own: the names of the country the club is in."""
        return next((a for a in areas if a and fold(a) in self.countries and fold(a) not in own and self.towns[fold(a)]), None)

    def in_category(self, cats, rx):
        """The best known town of those that the categories name."""
        got = {}
        for c in cats:
            if (m := rx.match(c)) and not _REGION.search(m[1]) and not re.search(r"(?i)\((?:county|state|province|region|island|autonomous community|department|canton|district|prefecture|governorate|voivodeship|oblast|republic|country)\)|\bcounty\b|\bprovince\b|\bmetropolitan|\bstate\b", m[1]):
                x = base_title(m[1]).split(",")[0].strip()                     # "Birmingham, West Midlands", "Rio de Janeiro (city)"
                if fold(x) not in self.countries | _NOT_A_CITY and (self.is_town(x) or re.search(r"\((?:city|town|municipality|commune)\)$", m[1])):
                    got[x] = self.towns[fold(x)]
        return max(got, key=got.get) if got else None

    def around(self, cats, city):
        """The big city that the categories of a ground name when its own town is another one: Welling in London."""
        big = self.in_category(["Sports venues in London" if "London Borough of" in c else c for c in cats if "Cape Verde" not in c], _GROUNDS_IN)
        return big if big and fold(big) != fold(city or "") and self.towns[fold(big)] > self.towns[fold(city or "")] else None

    @staticmethod
    def whole(city, big, own):
        """(town, big city around it): the big city takes the place of a town that isn't known or is a state ("Victoria" in Australia). own: the names of the country."""
        if not city or any(fold(city) in _STATES.get(n, ()) for n in own):
            return big, None
        return city, big

    def is_town(self, x):
        return fold(x) in _CITY_STATES or fold(x) in self.seats or fold(x) in self.own_title and self.towns[fold(x)] > 0

    def told(self, text):
        """(the first town we know in "Stratford, East London, England", "the Boavista neighborhood of Porto" or "the Philadelphia metropolitan area", the first name of any kind);
        a part of a city counts as the city."""
        written = spare = None
        parts = _WITHIN.sub(", ", " " + _AROUND.sub("", re.sub(r"^[^,]*\bcapital(?: city)? (?=[A-ZÀ-Þ])", "", text))).split(",")
        for n, part in enumerate(parts):
            x = re.sub(r"^(?:[a-zà-ÿ'’\-]+ )+|^(?:City|Town|Municipality|Commune) of | (?:City )?Municipality$|\s*\.$", "", part.strip(" .\"“”"))
            for x in dict.fromkeys((x, _QUARTER.sub("", x))):
                if fold(x) in self.countries and fold(" ".join(parts[n + 1:n + 2])) in self.countries - {fold(x)}:
                    return x, None                                  # "Armenia, Colombia"
                if not x or not x[0].isupper() or fold(x) in self.countries - _CITY_STATES or _REGION.search(x) or fold(x) in _NOT_A_CITY:
                    continue
                if fold(x) in self.city or self.is_town(x):
                    return self.city.get(fold(x), x), written
                if fold(x) in self.regions:
                    spare = spare or x
                elif not written and not _LEAGUE.search(x) and not _NO_TOWN.search(x) and re.fullmatch(f"(?:{_A_NAME.pattern}){{1,5}}", x):
                    written = x
        return None, written or spare                              # Falkirk is a town and a council area

    def of_club(self, names, cats, lead, areas, ground=None, own=()):
        """(the town a club is known by, the big city around it if that is another one): Getafe is in Getafe, Aston Villa in Birmingham, Anderlecht in Anderlecht and Brussels.
        names: all its names; areas: the places Wikidata has; ground: the town of its stadium; own: the names of its country. The category "Football clubs in London" counts for more than an office in Formello,
        and of two towns the one in the club's own name wins."""
        big, small, near, written = self.in_category(cats, _CLUBS_IN), self.in_category(cats, _SPORT_IN), None, None
        if names[0] in _TOWN_OF:
            return _TOWN_OF[names[0]], None
        first, namesake = (lead or "")[:700], self.abroad(areas, own)
        for m in _BASED_IN.finditer(first):
            near, other = self.told(_THEN.split(m[1])[0])
            written = written or other
            if near:
                break
        areas = [re.sub(r"^London Borough of .+|(?i:^(?:canton|municipality|commune|city) of | (?:city )?municipality$| district$|-(?:shi|ku)$)", lambda m: "London" if m[0].startswith("London B") else "", a) for a in areas
                 if not _NO_TOWN.search(a) and not re.search(r"(?i)\b(?:cent(?:re|er)|palace|domaine|rating|barrio|headquarters)\b", a)]
        seat, ground = self.pick("", [], areas) if areas else None, self.city.get(fold(ground or ""), ground)
        called = " " + " ".join(fold(x) for x in names if x) + " "
        inside = lambda x: x and f" {fold(x)} " in called
        if big and near and fold(big) == fold(near):
            town = big
        else:
            town = next(filter(inside, (big, near, small)), None) or (None if near else next(filter(inside, (seat, ground)), None)) \
                or (written if inside(written) and self.towns[fold(near or "")] < 15 else None)                 # "Macedo de Cavaleiros, Bragança", but Istanbul for "Karagümrük, Istanbul"
        if not town and big and (f" {fold(big)}" in " " + fold(first) or fold(big) in {fold(x or "") for x in (seat, ground, *areas)} or not (near or seat)):
            town = big
        town = town or near or small or seat or big or (ground if ground and self.is_town(ground) else None)
        if not town or not self.is_town(town):                     # nothing we know: a town in its name ("Gold Coast United"), or what its page says
            words = re.findall(r"[\w'’.\-]+", base_title(names[0] or ""))
            runs = [" ".join(words[a:b]) for n in range(len(words), 0, -1) for a in range(len(words) - n + 1) for b in [a + n]]
            town = next((x for x in runs if fold(x) in self.seats and self.towns[fold(x)] >= 2 and len(x) > 3 and x[0].isupper() and not x.isupper()), None) or town or written or ground or next((a for a in areas if fold(a) not in self.countries - _CITY_STATES), None)
        if not town:
            return namesake, None
        town = self.tidy(town) or town
        town = next((a for a in areas if a != town and base_title(a).split(",")[0] == town), town)          # "Frankfurt (Oder)", "Washington, D.C."
        own = fold(base_title(town).split(",")[0])
        around = next((x for x in (big, small, near if town != big else None) if x and fold(x) != own and self.towns[fold(x)] > self.towns[own] and (f" {fold(x)}" in " " + fold(first) or fold(x) in map(fold, areas))), None)
        return town, around


def display_name(ctx, t):
    """The everyday name; a second or youth team never bears the bare name of its club."""
    name = everyday_name(ctx, t)
    if t["kind"] in ("reserve", "youth"):
        up = ctx.teams.get(t.get("parent"))
        own = base_title(t["title"]) if t["title"] else t.get("label") or ""
        above = everyday_name(ctx, up) if up else None
        if re.search(r"(?i)\((?:[^()]* )?youth(?: academy| team)?\)$", t["title"] or ""):
            return f"{above or everyday_name(ctx, {**t, 'kind': 'club'})} youth"       # "Real Madrid CF (youth)"
        if above and fold(name) == fold(above):
            return own if fold(own) not in {fold(above), fold(base_title(up["title"] or ""))} else f"{above} {'B' if t['kind'] == 'reserve' else 'youth'}"
    return name


def everyday_name(ctx, t):
    """What most players' pages call it."""
    c = ctx.shown.get(t["id"])
    page = t["page"]
    if t["title"] in ONCE_A_CLUB:
        return ONCE_A_CLUB[t["title"]]
    own = base_title(t["title"]) if t["title"] else t.get("label")
    if t.get("on_page_of"):
        return page["name"]
    if t["kind"] in ("national", "national youth", "representative") and (page or t["kind"] == "national youth" and re.search(r"(?i)\bnational\b.*\bteam\b", own or "")):
        words = t["title"] or own
        base = re.split(r"(?i)\s+(?:(?:men's|olympic|youth|amateur|under-\d\d|b)\s+)*(?:national\b|(?:association\s+)?(?:football|soccer)\s+team\b)", base_title(words))[0]
        # what sets it apart from the senior side stays in the name: "England C", "Spain amateur", "Italy U21 B", "Curaçao (1921–1958)"
        apart = [x for x in base_title(words)[len(base):].split() if not re.fullmatch(r"(?i)men's|national|association|football|soccer|team|selection", x)]
        apart = " ".join("U" + m[1] if (m := re.fullmatch(r"(?i)under-?(\d\d)s?", x)) else "semi-pro" if x.lower() == "semi-professional" else x for x in apart)
        note = re.search(r"\([^()]*\)$", words) if t["kind"] != "national" and not apart else None
        return f"{base} {apart}".strip() + (f" {note[0]}" if note else "")
    if t["kind"] == "other":
        if m := re.match(r"(?i)(.+?) (?:men's )?national (?:men's )?(.+?) team$", t["title"] or t.get("label") or ""):
            return f"{m[1]} {m[2]}"                  # "Brazil futsal", so that nobody takes it for Brazil
        return t["title"] or own                     # and "S.L. Benfica (futsal)"
    plain_own = re.sub(r"^(?:A\.?F\.?C\.?|F\.?C\.?|FC)\s+|\s+(?:A\.?F\.?C\.?|F\.?C\.?|S\.?C\.?|C\.?F\.?|S\.?K\.?|B\.?K\.?|I\.?F\.?|F\.?K\.?|C\.?D\.?)$", "", own or "").strip()
    if c:
        total = sum(c.values())
        best, n = c.most_common(1)[0]
        if plain_own in c and c[plain_own] >= 0.25 * n:
            best = plain_own
        if n >= 3 or total >= 3 or best == plain_own:
            return re.sub(r"\s*\((?:[^()]*)\)$", "", best).strip() or own
    return plain_own or own


def moved(homes, ground):
    """(year a club came to a ground, year it left), as far as its seasons tell. A move shows in two seasons next to each other; the first season we happen to know says nothing. homes: [(year, ground)], in order."""
    here = [i for i, (_, g) in enumerate(homes) if g == ground]
    came = homes[here[0]][0] if here and here[0] and homes[here[0]][0] - homes[here[0] - 1][0] <= 2 else None
    left = homes[here[-1] + 1][0] if here and here[-1] + 1 < len(homes) and homes[here[-1] + 1][0] - homes[here[-1]][0] <= 2 else None
    return came, left


class Places:
    """Mixin-free helper that turns the non-people facts into rows."""

    def __init__(self, b):
        self.b, self.ctx, self.out = b, b.ctx, b.out
        self.more_seasons = []                         # rows for team_seasons: the second season that began in one year
        self.by_hand = {}                              # (club, season) -> its league, from corrections.csv

    def competitions(self):
        """Leagues and cups named in season tables, club pages and tournament pages."""
        ctx, b = self.ctx, self.b
        used, homes = Counter(), defaultdict(Counter)  # homes: league page -> the countries of its clubs

        def seen(link, weight, club=None, share=1):
            for t in {t for x in (link, leagues.season_name(link)) if x for t in leagues.meanings(x, ctx.titles.final)}:
                used[t] += weight
                if club and club["country"]:
                    homes[t][club["country"]] += share
        for r in ctx.facts["club"]:
            if r["league"][0]:
                seen(r["league"][0], 3, ctx.teams.get(ctx.titles.id_of(r["title"])))
        for r in ctx.facts["season"]:
            if r["league"][0]:
                seen(r["league"][0], 1)
        for (t, *_), n in ctx.divisions.items():
            if t:
                seen(t, n)
        for t, club in {(t, club) for t, _, club, _ in ctx.divisions if t and club}:
            seen(t, 0, ctx.teams.get(ctx.team_id(club)), 0.1)
        for r in ctx.facts["competition"]:             # its seasons have pages with the clubs that took part
            first = next((t for t in r.get("standings") or () if not t["doubt"]), None)
            if first:
                link = (first["box"] or [None])[0] or leagues.season_name(r["title"])
                seen(link, 1)
                for c in first["clubs"]:
                    seen(link, 0, ctx.teams.get(ctx.team_id(c[0])) if c[0] else None, 0.05)
        for table in b.updaters.values():
            for t in table.values():
                seen(t, 1)
        rows, page, wd = {}, {r["title"]: r for r in ctx.facts["competition"]}, ctx.wd
        seasons = defaultdict(set)                     # league page -> the start years of its season pages
        for t in page:
            if (name := leagues.season_name(t)) and (y := re.search(r"\b(1[89]\d\d|20\d\d)\b", t)):
                seasons[ctx.titles.final(name)].add(int(y.group(1)))
        for t, n in used.items():
            f = page.get(t)
            if t in leagues.NO_BOX:
                cid, home, levels = leagues.NO_BOX[t]
                kind, country = "league", ctx.countries.find(home)
                life = (levels[0][1], levels[-1][2]) if levels else (None, None)
            elif not f or n < 3 or not leagues.is_league_page(t):
                continue
            else:
                cid = ctx.titles.id_of(t)
                box = next((v for k in ("levels", "level") if (v := (f["fields"].get(k) or [""])[0])), "")
                country = ctx.countries.find(leagues.COUNTRY.get(t)) or self.league_country(f, homes.get(t, Counter())) or next((c for c in wd.items(cid, "P17") if c in ctx.countries.row), None)
                if country is None and UK in wd.items(cid, "P17"):
                    country = uk_nation(t + " " + (wd.one(cid, "description") or ""), ctx.countries)
                levels = leagues.SYSTEMS[t] if t in leagues.SYSTEMS else leagues.levels_of(t, country and ctx.countries.row[country]["name"], box, f["cats"], to_int(wd.one(cid, "P3983")))
                kind = leagues.kind_of(t, f["cats"], leagues.now(levels))
                life = leagues.LIFE.get(t) or leagues.life(f["fields"], f["cats"], seasons.get(t, ()))
            if kind in leagues.NOT_OURS:
                b.other_leagues.add(t)
                continue
            rows[cid] = {"competition_id": cid, "name": base_title(t), "kind": kind, "country_id": country, "tier": leagues.now(levels) if kind != "cup" and t not in leagues.SYSTEMS else None, "wikipedia_title": t, "transfermarkt_id": None}
            b.leagues[t], b.league_life[cid], b.league_kind[cid], b.league_home[cid] = cid, life, kind, country
            if t in leagues.SYSTEMS:
                b.systems.add(cid)
            if kind != "cup":
                b.league_levels[cid] = levels
                self.out["competition_levels"] += [(cid, i, *r) for i, r in enumerate(levels, 1)]
        for name, (home, levels, _) in leagues.DIVISIONS.items():
            cid, country = name_id("league " + name), ctx.countries.find(home)
            rows[cid] = {"competition_id": cid, "name": name, "kind": "league", "country_id": country, "tier": leagues.now(levels), "wikipedia_title": None, "transfermarkt_id": None}
            b.leagues[name], b.league_life[cid], b.league_kind[cid], b.league_levels[cid], b.league_home[cid], b.unnamed[country] = cid, (levels[0][1], levels[-1][2]), "league", levels, country, home
            self.out["competition_levels"] += [(cid, i, *r) for i, r in enumerate(levels, 1)]
        b.unnamed.update({ctx.countries.find(home): home for home in leagues.WENT_DOWN})
        for k, t in TM_LEAGUES.items():
            f = ctx.titles.final(t)
            if f in b.leagues:
                rows[b.leagues[f]]["transfermarkt_id"] = k
                b.tm_comp[k] = b.leagues[f]
            else:
                log(f"  league page not found for {k}: {t}")
        self.out["competitions"] = list(rows.values())

    def league_country(self, f, homes=Counter()):
        """The country most of its clubs come from (Major League Soccer has three in Canada, the Premier League had two from Wales), else the one most of its categories name, else the first one in its box."""
        told = self.ctx.countries.find((f["fields"].get("country") or [""])[0])
        if told and self.ctx.countries.row[told]["is_former"]:
            return told                                # the league of East Germany, not of Germany
        best = homes.most_common(2)
        if best and sum(homes.values()) >= 5 and best[0][1] >= 0.6 * sum(homes.values()):
            return best[0][0]
        named = leagues.country_named(f["cats"], self.ctx.countries)
        if named:
            return max(named, key=lambda c: (named[c], homes.get(c, 0)))
        for k in ("country", "countries"):
            text = (f["fields"].get(k) or [""])[0]
            if c := self.ctx.countries.find(text):
                return c
            first = [n for n in self.ctx.countries.by_name if n and fold(text).startswith(n + " ")]
            if first:                                  # "England Wales"
                return self.ctx.countries.by_name[max(first, key=len)]
        return best[0][0] if best and best[0][1] >= 1 and (len(best) == 1 or best[0][1] >= 3 * best[1][1]) else None

    def stadiums(self):
        """Grounds that a football team uses or used, and who used them when."""
        ctx, wd = self.ctx, self.ctx.wd
        ti = ctx.titles
        venues = {}
        for r in ctx.facts["venue"]:
            if not re.search(r"(?i)\battendance records\b|\b(?:former|early) grounds\b", r["title"]):       # pages about several grounds
                venues.setdefault(ti.id_of(r["title"]), r)
        training = {sid for sid, r in venues.items() if any(re.search(r"(?i)training (?:grounds|facilities|centres|centers)|football academies", c) for c in r["cats"])}
        link = defaultdict(lambda: {"src": set(), "from": None, "to": None, "now": False, "open": None, "years": set()})
        ground = lambda title: (g if (g := ti.id_of(title)) in venues else None) if title else None
        ok_team = lambda t: t in ctx.teams and ctx.teams[t]["kind"] in ("club", "national", "reserve", "representative")
        for tid, t in ctx.teams.items():
            if not t["page"] or not ok_team(tid):
                continue
            for i, (g, _) in enumerate(t["page"]["grounds"]):
                sid = ground(g)
                if sid:
                    k = link[(tid, sid)]
                    k["src"].add("W")
                    if not self.life[tid][3] and (i == 0 or not any(ground(x) for x, _ in t["page"]["grounds"][:i])):
                        k["now"] = True
        for sid, r in venues.items():
            for x in r["tenants"]:
                tid = ctx.team_id(x["team"])
                if tid and ok_team(tid):
                    k = link[(tid, sid)]
                    k["src"].add("V")
                    if x["start"] and (k["from"] is None or x["start"] < k["from"]):
                        k["from"] = x["start"]
                    if x["end"] and not x["open"]:
                        k["to"] = max(k["to"] or 0, x["end"])
                    if x["open"]:
                        k["open"] = x["start"] or 0
        seen = defaultdict(Counter)                    # (team, year) -> grounds named for that season

        def played(tid, sid, year, src, weight):
            link[(tid, sid)]["src"].add(src)
            link[(tid, sid)]["years"].add(year)
            seen[(tid, year)][sid] += weight

        for (tid, y), (season, r) in ctx.team_seasons.items():
            if ok_team(tid) and r["stadiums"] and (sid := ground(r["stadiums"][0][0])):
                played(tid, sid, y, "L", 2)
        for (tid, y), found in self.b.league_grounds.items():
            for titles in found.values() if ok_team(tid) else ():
                for i, sid in enumerate(dict.fromkeys(ground(g) for g in titles)):
                    if sid:
                        played(tid, sid, y, "L", 1 if i else 2)
        for tid, d in wd.d.items():
            tid = ctx.same.get(tid, tid)
            if ok_team(tid):
                for g, s, e, _, _ in d.get("P115", []):
                    if g in venues:
                        k = link[(tid, g)]
                        k["src"].add("D")
                        if as_year(s) and k["from"] is None:
                            k["from"] = as_year(s)
                        if as_year(e) and k["to"] is None and not k["now"]:
                            k["to"] = as_year(e)
        name_of = {}
        here = Counter(c for i in (*ctx.teams, *venues) for prop in ("P159", "P131") for c in wd.items(i, prop))
        towns = self.towns = Towns(ctx.countries.by_name, [(wd.label(c) or "", " | ".join(wd.label(k) or "" for k in wd.items(c, "P31")), n) for c, n in here.items()], [r["location_links"] or [] for r in venues.values()])
        names_of = self.names_of = defaultdict(set)
        for nm, c in ctx.countries.by_name.items():
            names_of[c].add(fold(nm))
        for sid, r in venues.items():
            for nm in [base_title(r["title"]), r["name"], *[f[0] for f in r["former"]], *r["nicknames"], *ti.names.get(r["title"], [])]:
                name_of.setdefault(fold(re.sub(r"\s*\(.*?\)\s*$", "", nm)), set()).add(sid)
        for c, s, nm, g in self.b.tm.execute("SELECT club_id, season, stadium, games FROM grounds WHERE games >= 8"):
            tid = ctx.tm_club(int(c), int(s))
            if tid:
                cand = name_of.get(fold(nm), set())
                known = [x for x in cand if (tid, x) in link]
                sid = known[0] if known else next(iter(cand)) if len(cand) == 1 else None
                if sid:
                    played(tid, sid, int(s), "T", 5)   # counted in the match records
        self.season_ground = {k: c.most_common(1)[0][0] for k, c in seen.items()}
        settled, tenancies = {tid for (tid, _), k in link.items() if k["now"]}, defaultdict(list)
        for (tid, sid), k in link.items():             # the club's page names no ground we know: the ground that says "since 2023" is the one
            if tid not in settled and k["open"] is not None and sid not in training and not self.life[tid][3]:
                tenancies[tid].append((k["open"], sid))
        for tid, found in tenancies.items():
            link[(tid, max(found)[1])]["now"] = True
        self.only_ground(link, venues, training, name_of, settled | tenancies.keys())
        unlinked = self.written_grounds(link)
        in_use = {sid for (_, sid), k in link.items() if k["now"] or k["open"] is not None}
        used = {sid for _, sid in link}
        football = re.compile(r"(?i)(?<!american )(?<!college )football (?:venues|stadiums|grounds)|soccer venues|FIFA World Cup|UEFA Euro|Premier League|La Liga|Serie A venues|Bundesliga|Ligue 1|olympic football venues|association football")
        hosts = defaultdict(Counter)
        for tid, sid in link:
            if ctx.teams[tid]["country"]:
                hosts[sid][ctx.teams[tid]["country"]] += 1
        for sid, r in venues.items():
            if sid not in used and not any(football.search(c) for c in r["cats"]):
                continue
            lead = r["lead"]
            cid = country_from_cats(r["cats"], ctx.countries) or ctx.countries.find(r["location"])
            if cid is None:
                for c in wd.items(sid, "P17"):
                    cid = c if c in ctx.countries.row else uk_nation((r["location"] or "") + " " + lead, ctx.countries) if c == UK else None
                    if cid:
                        break
            cid = cid or hosts[sid].most_common(1)[0][0] if cid or hosts[sid] else None      # The Den is "in South Bermondsey": Millwall are from England
            cap_d = wd.num(sid, "P1083")
            cap = r["capacity"] or cap_d
            if r["capacity"] and cap_d and abs(r["capacity"] - cap_d) > max(1500, 0.12 * r["capacity"]):
                self.b.issues.add("stadiums", sid, None, "capacity", r["capacity"], cap_d, "W", "D", 1)
            coord = r["coords"]
            if not coord and (m := re.match(r"Point\((-?[\d.]+) (-?[\d.]+)\)", wd.one(sid, "P625") or "")):
                coord = (round(float(m.group(2)), 5), round(float(m.group(1)), 5))
            op, opp = (r["opened"], r["opened_precision"]) if r["opened"] else iso_date(wd.one(sid, "P1619") or wd.one(sid, "P571"))
            cl, clp = (r["closed"], r["closed_precision"]) if r["closed"] else iso_date(wd.one(sid, "P3999") or wd.one(sid, "P576"))
            if cl and (op and cl < op or sid in in_use or cl > (self.b.a.dump_date or "9999")):       # closed for a rebuild years ago, or a closure still to come
                cl = clp = None
            shut = bool(cl) or sid not in in_use and (pulled_down(r) or any(re.search(r"(?i)^(?:defunct|demolished|former) (?:association )?(?:football|soccer|sports) (?:venues|stadiums|grounds)", c) for c in r["cats"]))
            near, own = [wd.label(c) for prop in ("P131", "P276") for c in wd.items(sid, prop)], names_of[cid]
            city = towns.tidy(towns.pick(r["location"] or "", r["location_links"] or [], near)) or towns.abroad([*near, *(base_title(x).split(",")[0] for x in r["location_links"] or [])], own) \
                or towns.tidy(towns.pick("", [], [wd.label(c) for x in r["tenants"] for t in [ctx.team_id(x["team"])] if t for c in wd.items(t, "P159")]))       # only a street is given: the town of the club that plays there
            city, big = towns.whole(city, towns.around(r["cats"], city), own)
            self.out["stadiums"].append({"stadium_id": sid, "name": base_title(r["title"]), "full_name": r["full_name"] if r["full_name"] and fold(r["full_name"]) != fold(base_title(r["title"])) else None, "search_name": norm(base_title(r["title"])), "city": city[:80] if city else None, "metro_city": big, "country_id": cid,
                                         "latitude": coord[0] if coord else None, "longitude": coord[1] if coord else None, "capacity": cap if cap is None or cap <= 300000 else None, "capacity_most": max([x for x in (cap, r.get("capacity_most")) if x and x <= 300000], default=None), "opened": op, "opened_precision": opp if op else None, "closed": cl, "closed_precision": clp if cl else None,
                                         "is_open": int(not shut), "is_training_ground": int(sid in training), "surface": r["surface"], "owner": r["owner"], "architect": r["architect"], "record_attendance": r["record_attendance"] if r["record_attendance"] and r["record_attendance"] > 500 else None, "record_details": r["record_attendance_text"],
                                         "wikidata_id": f"Q{sid}" if sid < NO_WIKIDATA else None, "wikipedia_title": r["title"], "languages": to_int(wd.one(sid, "sitelinks")) or 1, "sources": "W" + ("D" if sid in wd.f else "")})
            names = {}
            for nm, a, z in r["former"]:
                names.setdefault((nm, "former"), (a, z))
            for nm in r["nicknames"]:
                names.setdefault((nm, "nickname"), (None, None))
            seen = {fold(k[0]) for k in names} | {fold(base_title(r["title"]))}
            for nm in ti.names.get(r["title"], []) + ([r["name"]] if r["name"] else []):
                nm = re.sub(r"\s*\([^()]*\)\s*$", "", nm).strip()
                if fold(nm) not in seen and 2 < len(nm) <= 80:
                    seen.add(fold(nm))
                    names.setdefault((nm, "other"), (None, None))
            for (nm, kind), (a, z) in names.items():
                self.out["stadium_names"].append((sid, nm, kind, a, z))
        blank = dict.fromkeys(self.out["stadiums"][0]) if self.out["stadiums"] else {}
        self.out["stadiums"] += [{**blank, **r} for r in unlinked]
        kept = {s["stadium_id"] for s in self.out["stadiums"]}
        ends = {s["stadium_id"]: s for s in self.out["stadiums"]}
        self.main_ground, homes = {}, defaultdict(list)
        for (tid, y), sid in sorted(self.season_ground.items()):
            homes[tid].append((y, sid))
        for (tid, sid), k in link.items():
            if sid not in kept:
                continue
            came, left = moved(homes[tid], sid)
            a, z = k["from"] or came, k["to"] or (None if k["now"] else left)
            now = k["now"] and ends[sid]["is_open"]
            if now:
                z = None
                self.main_ground.setdefault(tid, sid)
            if a and z and z < a:
                z = None
            src = "".join(x for x in "WVLDT" if x in k["src"])
            self.out["team_stadiums"].append((tid, sid, a, z, int(now), src.replace("V", "W") if "W" not in src else src.replace("V", ""), len(k["src"])))

    def written_grounds(self, link):
        """Rows for grounds without a page of their own, known from the club that plays there: name, town, country and the capacity the club gives."""
        ctx, rows = self.ctx, {}
        countries = set(ctx.countries.by_name)
        # what stands after the ground in any club's line is a town, a district or a country
        places = countries | {fold(x) for t in ctx.teams.values() if t["page"] for a, b in t["page"]["grounds"][1:] for x in (base_title(a).split(",")[0], b or "")} | {fold(s["city"]) for s in self.out["stadiums"] if s["city"]}
        now, ever = {tid for (tid, _), k in link.items() if k["now"]}, {tid for tid, _ in link}
        for tid, t in ctx.teams.items():
            p = t["page"]
            over = self.life[tid][3]
            if t["kind"] != "club" or not p or tid in now or over and tid in ever:
                continue
            name, town = written_ground(p.get("ground_text"), p["grounds"], countries, places, bool(p.get("capacity"))) or (None, None)
            if not name:
                continue
            sid = name_id(f"stadium {name} {t['country']} {town or tid}")
            r = rows.setdefault(sid, {"stadium_id": sid, "name": name, "search_name": norm(name), "city": town, "country_id": t["country"], "capacity": None, "is_open": 0, "is_training_ground": 0, "languages": 0, "sources": "W"})
            if (cap := p.get("capacity")) and 0 < cap <= 150000:
                r["capacity"] = r["capacity_most"] = max(cap, r["capacity"] or 0)
            r["is_open"] |= int(not over)
            link[(tid, sid)]["src"].add("W")
            link[(tid, sid)]["now"] = not over
        log(f"grounds that only a club's page names: {len(rows):,}")
        return list(rows.values())

    def only_ground(self, link, venues, training, name_of, settled):
        """The ground of an open club whose page names none that we know: the one written there without a link, else the only one still open among those the other sources give, else the one it used last."""
        ctx, place, of = self.ctx, {}, defaultdict(list)
        is_open = lambda sid: not pulled_down(venues[sid])

        def land(sid):
            if sid not in place:
                place[sid] = country_from_cats(venues[sid]["cats"], ctx.countries) or ctx.countries.find(venues[sid]["location"])
            return place[sid]
        for (tid, sid), k in link.items():
            if sid not in training and is_open(sid) and (k["to"] is None or k["to"] >= NOW - 1):
                of[tid].append(sid)
        for tid, t in ctx.teams.items():
            if tid in settled or t["kind"] != "club" or not t["page"] or self.life[tid][3]:
                continue
            text = re.split(r"[,(;\n]|\s[-–]\s", t["page"].get("ground_text") or "")[0]
            named = [s for s in name_of.get(fold(text), ()) if s not in training and is_open(s) and land(s) == t["country"]] if fold(text) else []
            pick = named[0] if len(named) == 1 else None
            if pick:
                link[(tid, pick)]["src"].add("W")
            elif len(of[tid]) == 1:
                pick = of[tid][0]
            elif of[tid]:
                year, last = max((max(link[(tid, s)]["years"], default=0), s) for s in of[tid])
                pick = last if year >= NOW - 3 else None
            if pick:
                link[(tid, pick)]["now"] = True

    def lives(self):
        """self.life: team id -> (founded, precision, dissolved, whether it is gone)."""
        ctx, wd = self.ctx, self.ctx.wd
        self.life, began = {}, defaultdict(list)
        for r in self.out["player_spells"]:
            if r[3]:
                began[r[2]].append(r[3])
        for tid, t in ctx.teams.items():
            p = t["page"] or {}
            f, fp = (p.get("founded"), p.get("founded_precision")) if p.get("founded") else iso_date(wd.one(tid, "P571"))
            g = p.get("dissolved") or iso_date(wd.one(tid, "P576"))[0]
            if f and g and g < f:
                g = None
            # players tell when a date belongs to one of a club's lives only: Red Bull Bragantino "founded in 2020", Port Vale "closed in 1907"
            # (a few players are no proof: their pages link to the club that came before or after)
            years = sorted(began[tid])
            if t["kind"] in ("club", "reserve") and len(years) >= 3:
                enough, early = max(3, 0.1 * len(years)), years[2]
                if f and sum(y < int(f[:4]) - 1 for y in years) >= enough:
                    older = max([d for d in (*p.get("founded_all", ()), iso_date(wd.one(tid, "P571"))[0]) if d and int(d[:4]) <= early + 1], default=None)
                    self.b.issues.add("teams", tid, None, "founded", older or f, f if older else f"players from {years[0]} on", "D" if older else "W", "W", 1)
                    f, fp = (older, "year" if older.endswith("-01-01") else "day") if older else (f, fp)
                if g and sum(y > int(g[:4]) + 1 for y in years) >= enough:
                    self.b.issues.add("teams", tid, None, "dissolved", None, g, "W", "W" if p.get("dissolved") else "D", 1)
                    g = None
            gone = bool(g) or bool(p.get("defunct")) and (not years or years[-1] < NOW - 2)
            self.life[tid] = f, fp, g, gone

    def teams(self, needed):
        """Rows for every team that has a page, plus every small team somebody played for."""
        ctx, wd = self.ctx, self.ctx.wd
        tm_of = {}
        for c, t in ctx.tm_team.items():
            tm_of.setdefault(t, c)
        rows, ground_in = {}, {s["stadium_id"]: s["city"] for s in self.out["stadiums"]}
        for tid, t in ctx.teams.items():
            if t["kind"] is None or t["kind"] == "other" and tid not in needed or (not t["page"] and tid not in needed):
                continue
            p = t["page"] or {}
            f, fp, g, gone = self.life[tid]
            league = self.b.league_page(p["league"][0], int(g[:4]) if g else NOW) if p.get("league") and p["league"][0] else None
            if league is None:
                league = self.updater_league(p, tid)
            if not league and not gone and t["kind"] == "club":       # its page doesn't say: where its players are now, or were last season
                league = self.b.club_league(tid, NOW) or not self.b.club_leagues.get((tid, NOW)) and self.b.club_league(tid, NOW - 1) or None
            name = display_name(ctx, t) or t["title"] or str(tid)
            areas = [wd.label(c) for prop in ("P159", "P131") for c in wd.items(tid, prop) if wd.label(c)]
            city, metro = self.towns.of_club([t["title"], p.get("name"), p.get("full_name"), t.get("label"), name], p.get("cats") or (), p.get("lead"), areas, ground_in.get(self.main_ground.get(tid)), self.names_of[t["country"]]) if t["kind"] in ("club", "reserve", "youth", "college") else (None, None)
            city, metro = self.towns.whole(city, metro, self.names_of[t["country"]])
            rows[tid] = {"team_id": tid, "name": name[:120], "full_name": p.get("full_name"), "short_name": p.get("short_name"), "search_name": norm(name), "team_type": t["kind"], "parent_team_id": None, "country_id": t["country"], "city": city, "metro_city": metro,
                         "founded": f, "founded_precision": fp if f else None, "dissolved": g, "is_active": int(not gone), "league_id": league or None, "stadium_id": self.main_ground.get(tid), "shirt_colour": p.get("home_shirt"), "shorts_colour": p.get("home_shorts"), "socks_colour": p.get("home_socks"),
                         "owner": p.get("owner"), "chairman": p.get("chairman"), "website": p.get("website"), "wikidata_id": f"Q{tid}" if tid < NO_WIKIDATA and not t.get("on_page_of") else None, "wikipedia_title": t["title"], "transfermarkt_id": tm_of.get(tid),
                         "languages": to_int(wd.one(tid, "sitelinks")) or (1 if p else 0) if not t.get("on_page_of") else 1,
                         "sources": ("W" if p else "") + ("D" if tid in wd.f else "") + ("T" if tid in tm_of else "") or "W"}
        for tid, r in rows.items():
            parent = ctx.teams[tid].get("parent") or (ctx.country_team.get(r["country_id"]) if r["team_type"] == "national youth" else None)
            if parent and parent != tid and parent in rows:
                r["parent_team_id"] = parent
        for tid, r in rows.items():
            line = ctx.lineage.get(tid, tid)
            r["lineage_id"] = line if line in rows else tid
        self.out["teams"] = list(rows.values())
        around = defaultdict(Counter)                                  # Dagenham is in London for two of its three clubs: so are its grounds
        for r in rows.values():
            if r["city"]:
                around[r["country_id"], fold(r["city"])][r["metro_city"]] += 1
        for g in self.out["stadiums"]:
            big, n = next(iter(around[g["country_id"], fold(g["city"] or "")].most_common(1)), (None, 0))
            if big and not g["metro_city"] and n > 1 and n >= 0.6 * sum(around[g["country_id"], fold(g["city"])].values()):
                g["metro_city"] = big
        for tid in rows:
            t = ctx.teams[tid]
            seen = {fold(rows[tid]["name"])}
            for nm in (t["page"] or {}).get("nicknames", []):
                if fold(nm) and fold(nm) not in seen:
                    seen.add(fold(nm))
                    self.out["team_names"].append((tid, nm, "nickname"))
            for nm in (ctx.titles.names.get(t["title"], []) if t["title"] else []) + (wd.f[tid].get("alias", []) if tid in wd.f else []):
                nm = re.sub(r"\s*\([^()]*\)\s*$", "", nm).strip()
                if fold(nm) and fold(nm) not in seen and 1 < len(nm) <= 80 and not re.search(r"(?i)history|squad|season|season|record|^list|\bkit|crest|manager|anthem", nm):
                    seen.add(fold(nm))
                    self.out["team_names"].append((tid, nm, "other"))

    def team_seasons(self):
        """The league of every team in every season, from season pages, the league templates, match records and the players' own tables."""
        ctx, b = self.ctx, self.b
        votes = defaultdict(lambda: {"label": Counter(), "league": Counter(), "place": None, "places": {}, "src": set()})
        for (tid, y), (label, r) in ctx.team_seasons.items():
            lg = b.league_id(*r["league"], tid, y)
            v = votes[(tid, y)]
            v["label"][label] += 9
            v["src"].add("L")
            if lg:
                v["league"][lg] += 9 if r["league"][0] and lg not in b.systems else 3
            m = re.match(r"\s*(\d{1,2})\s*(?:st|nd|rd|th)\b", r.get("league_result") or "")
            v["place"] = int(m.group(1)) if m else None
        for tid, t in ctx.teams.items():
            for back, title in enumerate(self.updater_pages(t["page"])) if t["page"] else ():
                m = re.search(r"\b(20\d\d)(?:[–-](\d\d))?\b", title or "")
                lg = b.league_page(title, int(m.group(1))) if m else None
                if lg and int(m.group(1)) >= NOW - 2:
                    v = votes[(tid, int(m.group(1)))]
                    v["label"][f"{m.group(1)}–{m.group(2)}" if m.group(2) else m.group(1)] += 5
                    v["league"][lg] += 5
                    v["src"].add("W")
        for (tid, y), found in b.league_tables.items():
            v = votes[(tid, y)]
            for lg, (label, place) in found.items():
                v["label"][label] += 9
                v["league"][lg] += 1 if b.league_kind[lg] != "league" else 4 if lg in b.systems else 12       # a Brazilian club also plays in its state's championship
                v["places"][lg] = {label: place}
            v["src"].add("L")
        for c, y, code in b.tm.execute("SELECT club_id, season, league_id FROM club_seasons WHERE league_id IS NOT NULL AND league_games >= 10"):
            tid, lg = ctx.tm_club(int(c), int(y)), b.tm_division(code, int(y))
            if tid and lg:
                v = votes[(tid, int(y))]
                v["label"][str(y) if code in CALENDAR else f"{y}–{(int(y) + 1) % 100:02d}"] += 4
                v["league"][lg] += 6
                v["src"].add("T")
        crowd = defaultdict(lambda: (Counter(), Counter()))
        for r in b.out["player_seasons"]:
            if r[4] and r[5] != 0:
                crowd[(r[1], r[3])][0][r[4]] += 1
                crowd[(r[1], r[3])][1][r[2]] += 1
        for (tid, y), (lgs, labels) in crowd.items():
            lg, n = lgs.most_common(1)[0]
            if n >= 2 and n >= 0.6 * sum(lgs.values()):
                v = votes[(tid, y)]
                v["label"][labels.most_common(1)[0][0]] += min(n, 6)
                v["league"][lg] += min(n, 8)
                v["src"].add("S")
        for (tid, y), v in votes.items():
            if ctx.teams[tid]["kind"] in ("club", "reserve"):
                lg = v["league"].most_common(1)[0][0] if v["league"] else None
                home = ctx.teams[tid]["country"]
                if lg and home and b.league_home.get(lg) not in {*one_market(home), None} and not (ctx.countries.row.get(b.league_home[lg]) or {}).get("is_former"):
                    lg = next((x for x, k in v["league"].most_common() if k >= v["league"][lg] and b.league_home.get(x) == home), lg)       # a Mexican league's list links "Salamanca" to the Spanish club, which stands in Spain's too
                found = b.league_tables.get((tid, y), {})
                if lg in found and not found[lg][1] and (theirs := above_the_list(lg, y, crowd.get((tid, y), (Counter(),))[0], b)):
                    lg = theirs
                level = {x: b.level_in(x, y) for x in found if b.league_kind[x] == "league" and x not in b.systems}
                if lg in second_teams(level, found)[1]:
                    lg = min(filter(level.get, level), key=level.get)
                if v["src"] == {"S"} and any(lg in b.league_tables.get((x, y), ()) for x in ctx.line.get(tid, ()) if x != tid):
                    continue                           # a player's page that links the club of today; the one that folded stands in the table of that year
                editions = {**v["places"].get(lg, {}), **{label: place for x, label, place in b.same_year.get((tid, y), ()) if x == lg}}
                label = v["label"].most_common(1)[0][0]
                label = label if not editions or label in editions else next(iter(editions))
                place = editions.get(label) or (v["place"] if y < SEASON_NOW and not editions else None)
                if (tid, label) in self.by_hand:        # corrections.csv: here already, because the leagues of its players come from it
                    lg, place = self.by_hand[tid, label], None
                self.out["team_seasons"].append((tid, label, y, lg, place, self.season_ground.get((tid, y)), "".join(x for x in "WSLT" if x in v["src"])))
                for x, there in [(lg, editions), *((x, e) for x, e in v["places"].items() if x != lg and b.league_kind[x] == "league" and x not in b.systems)]:
                    self.more_seasons += [(tid, other, y, x, n, None, "L") for other, n in there.items() if other != label]       # 1992 and 1992–93 began in one year

    def both_seasons(self):
        """The second of two seasons that began in one year: Tavriya Simferopol were champions of 1992 and tenth in 1992–93."""
        have = {(r[0], r[1]) for r in self.out["team_seasons"]}
        known, labels, at = {team for team, _ in have}, defaultdict(Counter), {}
        for team, label, y, lg, *_ in self.out["team_seasons"]:
            if lg:
                labels[lg, y][label] += 1
                at[team, y] = lg, self.b.level_in(lg, y) or 99
        for r in sorted(self.more_seasons, key=lambda r: r[4] is None):
            if r[0] in known and (r[0], r[1]) not in have and not of_the_second_team(r, at, labels, self.b.level_in(r[3], r[2])):
                have.add((r[0], r[1]))
                self.out["team_seasons"].append((*r[:3], self.by_hand[r[:2]], None, *r[5:]) if r[:2] in self.by_hand else r)

    def player_leagues(self):
        """Which leagues each player played in. A season table settles it; without one, his years at the club are laid over the club's leagues,
        and Wikipedia's lists ("La Liga players") say whether he did play there.

        A spell given as 2003–2005 surely covers the seasons 2003–04 and 2004–05. He may also have joined in January 2003 or left in autumn 2005,
        unless an exact date rules that out. He surely played in a league when he has more matches than the club's other seasons could hold."""
        full, half = 46, 25                            # the most league matches in a season, and in half of one
        league, labels, ever, b = {}, defaultdict(dict), defaultdict(set), self.b
        for tid, label, y, lg, *_ in self.out["team_seasons"]:
            if lg:
                league[(tid, y)] = lg
                ever[tid].add(lg)
            labels[tid][y] = label
        one_year = calendar_seasons(labels)
        named = defaultdict(set)                       # player -> the leagues that Wikipedia lists him under
        for pid, lg in self.out.pop("league_cats", ()):
            named[pid].add(lg)
        rows, maybe, blank = {}, defaultdict(set), defaultdict(set)     # maybe: (player, league) -> years of half a season there; blank: player -> (club, year) without a known league
        ours = {r["competition_id"] for r in self.out["competitions"] if r["kind"] in ("league", "state league", "cup")}

        def add(pid, lg, y, apps, sure, src):
            r = rows.setdefault((pid, lg, b.level_in(lg, y)), [y, y, None, False, set()])
            r[0], r[1], r[2], r[3] = min(r[0], y), max(r[1], y), add_up([r[2], apps]), r[3] or sure
            r[4].update(src)
        told, boxed = Counter(), Counter()             # (player, club) -> his league matches there, in his season table and in his career box
        for pid, t, _, _, _, la, *_ in self.out["player_seasons"]:
            told[pid, t] += la or 0
        for pid, _, t, *_, apps, _, _, _ in self.out["player_spells"]:
            boxed[pid, t] += apps or 0
        table, his = defaultdict(set), {}              # the seasons whose league matches are known; (player, club, year) -> the league that his table names for another season
        for pid, t, label, y, lg, la, _, a, *_, src in self.out["player_seasons"]:
            if la or la == 0 and (told[pid, t] or not boxed[pid, t]) or la is None and a == 0:
                table[(pid, t)].add(y)                 # not a table without league figures (Héctor Chumpitaz), nor one that says 0 since his first day there
            elif lg:
                his[pid, t, y] = lg
            lg = lg or league.get((t, y))
            if lg in ours and la:
                add(pid, lg, y, la, True, src)
            elif la and not lg and self.ctx.teams[t]["kind"] in ("club", "reserve"):
                blank[pid].add((t, y))
        played = {(r["player_id"], r["team_id"]) for r in self.out["player_teams"] if r["has_played"] is not False}       # not guests, and not a big club's futsal team
        for pid, _, t, start, end, sd, ed, now, loan, apps, goals, note, _ in self.out["player_spells"]:
            guest = (pid, t) not in played
            if not start or apps == 0 or guest and not (NOT_REAL.search(note or "") and not INDOOR.search(note)) or self.ctx.teams[t]["kind"] not in ("club", "reserve"):
                continue
            end = end or (NOW if now else start)
            seen = table.get((pid, t), ())
            could = {y: full for y in range(start, max(end, start + 1))}
            if not one_year(t, start - 1) and not (sd and sd[5:7] >= "06"):
                could.setdefault(start - 1, half)
            if one_year(t, end):
                could[end] = full
            elif end > start and not (ed and ed[5:7] <= "07"):
                could.setdefault(end, half)
            if guest:                                  # Paddy Mulligan with the Boston Beacons in 1968: only Wikipedia's list of the league's players can make it count
                for y in could:
                    if lg := league.get((t, y)):
                        maybe[(pid, lg)].add(y)
                    else:
                        blank[pid].add((t, y))
                continue
            rest = {y: n for y, n in could.items() if y not in seen}
            if not rest or len(seen) and len(rest) < len(could) and all(n == half for n in rest.values()):
                continue                               # the season table already tells the whole story
            by = defaultdict(int)
            where = {y: (lg := league.get((t, y)) or his.get((pid, t, y)), b.level_in(lg, y)) for y in rest}
            for y, n in rest.items():
                by[where[y]] += n
                if not where[y][0]:
                    blank[pid].add((t, y))
            for lg, level in by:
                if lg in ours:
                    ys = [y for y in rest if where[y] == (lg, level)]
                    sure = apps is not None and not seen and apps > sum(n for other, n in by.items() if other != (lg, level))
                    if sure or any(rest[y] == full for y in ys):
                        add(pid, lg, min(ys), None, sure, "W")
                        add(pid, lg, max(ys), None, sure, "W")
                    else:
                        maybe[(pid, lg)].update(ys)
        there, count = defaultdict(list), Counter()
        for k in rows:
            there[k[:2]].append(k)
        title = {lg: b.title_of(lg) or "?" for lg in ours}
        groups = {lg: [x for x in ours if title[x].startswith(f"{title[lg]} ")] for lg in set().union(*named.values(), ()) & ours}
        for pid, lgs in named.items():
            for lg in lgs & ours:
                if (pid, lg) not in there and (pid, lg) not in maybe:      # "Regionalliga players", and his club was in the Regionalliga Süd
                    his_group = [x for x in groups[lg] if (pid, x) in there and b.group_of(x, lg, rows[there[pid, x][0]][0]) or (ys := maybe.get((pid, x))) and b.group_of(x, lg, min(ys))]
                    lg = his_group[0] if len(his_group) == 1 else lg
                if (pid, lg) in there:
                    for k in there[(pid, lg)]:
                        rows[k][3] = True
                        rows[k][4].add("C")
                    count["already there"] += 1
                elif ys := maybe.get((pid, lg)):       # Emanuel Villa came to Derby in January 2008, and his box only says "2008–2009"
                    for y in ys:
                        add(pid, lg, y, None, True, "WC")
                    count["half a season"] += 1
                else:                                  # the league of his club isn't known for those years
                    at = [(t, y) for t, y in blank[pid] if b.existed(lg, y) and self.ctx.teams[t]["country"] in {*one_market(b.league_home.get(lg)), None}]
                    sure = [(t, y) for t, y in at if lg in ever[t]]
                    for t, y in sure or at:
                        add(pid, lg, y, None, True, "C")
                    count["year of the league unknown" if sure else "league of the club unknown" if at else "no club fits"] += 1
        log("leagues of players, from Wikipedia's lists: " + ", ".join(f"{k} {v:,}" for k, v in count.most_common()))
        self.out["player_leagues"] = [(pid, lg, a, z, level, n, int(sure), "".join(x for x in "WSCT" if x in src)) for (pid, lg, level), (a, z, n, sure, src) in rows.items()]

    def updater_pages(self, p):
        """The season pages behind {{English football updater|Arsenal2}}: last season's league."""
        name, key = updater_of(p)
        table = self.b.updaters.get(fold(name)) if name else None
        return [table.get(fold(key) + "2") or table.get(re.sub("1$", "2", fold(key)))] if table else []

    def updater_league(self, p, tid):
        """{{English football updater|Arsenal}}: the template holds each club's league in one place."""
        name, key = updater_of(p)
        if not name:
            return next((c for c, *_ in self.ctx.wd.d.get(tid, {}).get("P118", [])[::-1] if c in {r["competition_id"] for r in self.out["competitions"]}), None) if tid in self.ctx.wd.d else None
        table = self.b.updaters.get(fold(name))
        t = table.get(fold(key)) or table.get(re.sub("1$", "", fold(key))) if table else None       # Maccabi Haifa's page asks for "MHaifa1"
        return self.b.league_page(t, NOW) or None if t else None


# ==================================================================== writing
def switch_cases(text):
    """{{#switch: x | Arsenal = [[Premier League]] | Leeds | LeedsU = … }} -> {"Arsenal": "[[Premier League]]", "Leeds": …}. Bars inside links and templates don't count.
    A template can hold one switch after the other (Thailand has one for each league)."""
    body = re.sub(r"<!--.*?-->|<noinclude>.*?</noinclude>", "", text, flags=re.S)
    starts = [m.end() for m in re.finditer(r"\{\{\s*#switch:", body)] or [0]
    out = {}
    for start in starts:
        for k, v in _cases(body[start:]).items():
            out.setdefault(k, v)
    return out


def _cases(body):
    parts, depth, start, i = [], 0, 0, 0
    while i < len(body):
        two = body[i:i + 2]
        if two in ("{{", "[["):
            depth += 1
            i += 2
        elif two in ("}}", "]]"):
            if depth == 0:
                break
            depth -= 1
            i += 2
        else:
            if body[i] == "|" and depth == 0:
                parts.append(body[start:i])
                start = i + 1
            i += 1
    parts.append(body[start:i])
    out, waiting = {}, []
    for x in parts[1:]:
        k, eq, v = x.partition("=")
        waiting.append(k.strip())
        if eq:
            for k in waiting:
                out.setdefault(k, v.strip())
            waiting = []
    return out


def updater_of(p):
    """("English football updater", "Arsenal") when that is how a club's page names its league."""
    m = re.search(r"\{\{\s*([^|{}]*?updater[^|{}]*?)\s*\|\s*([^|{}]+?)\s*(?:\||\}\})", p.get("league_raw") or "", re.I)
    return (re.sub(r"\s+", " ", m.group(1).replace("_", " ")).strip(), m.group(2).strip()) if m else (None, None)


def updater_tables(facts):
    """{updater name: {club key: league page}}, read from the '… football updater' templates and the league codes they use ({{ENGLs|PL}})."""
    texts = {r["title"].split(":", 1)[1]: r["text"] for r in facts if not re.search(r"(?i)/doc|/sandbox|/testcases", r["title"])}
    cases = {name: switch_cases(text) for name, text in texts.items()}

    def page(v):
        v = re.sub(r"(?i)^\s*\{\{\s*(?:nowrap|nobr|no wrap|small|nobold)\s*\|", "", v)
        m = re.match(r"\s*(?:'')?\[\[([^\]|#]+)", v)
        if m:
            return m.group(1).strip()
        m = re.match(r"\s*\{\{\s*([^|{}]+?)\s*\|\s*([^|{}]+?)\s*(?:\|[^{}]*)?\}\}", v)
        if m and m.group(1) in cases and not m.group(1).lower().endswith("updater"):
            return page(cases[m.group(1)].get(m.group(2), ""))
        return None
    out = {}
    for name, c in cases.items():
        table = {fold(k): t for k, v in c.items() if (t := page(v))}
        if table:
            out[fold(name)] = table
    return out


def insert(con, table, cols, rows, short):
    if not rows:
        return
    if isinstance(rows[0], dict):
        rows = [tuple(r.get(c) for c in cols) for r in rows]
    links = [i for i, c in enumerate(cols) if c.endswith("_id") and c not in ("wikidata_id", "transfermarkt_id", "issue_id", "correction_id")]
    if links:
        rows = [tuple(short(v) if i in links else v for i, v in enumerate(r)) if any(r[i] is not None and r[i] >= NO_WIKIDATA for i in links) else r for r in rows]
    kinds, people = db.types()[table], table in ("players", "managers", "player_names")
    texts = {i: people and "name" in c for i, c in enumerate(cols) if kinds[c] == "TEXT" and c not in ("sources", "season", "search_name", "wikipedia_title", "website")} if table not in ("player_seasons", "data_issues") else {}
    if texts:
        rows = [tuple(neat(v, texts[i]) if i in texts and v else v for i, v in enumerate(r)) for r in rows]
        if table in ("player_names", "team_names"):    # a nickname of symbols only
            rows = [r for r in rows if r[cols.index("name")]]
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) ON CONFLICT DO NOTHING"          # a repeat is skipped, a row that breaks another rule is not passed over in silence
    con.execute("SAVEPOINT rows")
    try:
        con.executemany(sql, rows)
    except sqlite3.IntegrityError:
        con.execute("ROLLBACK TO rows")
        for r in rows:
            try:
                con.execute(sql, r)
            except sqlite3.IntegrityError as e:
                log(f"  refused: {e}: {r[:6]}")
    con.execute("RELEASE rows")


def years_apart(r, q):
    """How many years lie between a player's time at a club and the years a list gives. 0 when they touch, or when one of the two says nothing."""
    if not r["first_year"] or not q["start"]:
        return 0
    return max(0, r["first_year"] - (q["end"] or q["start"]), q["start"] - (r["last_year"] or (NOW if r["is_current"] else r["first_year"])))


def one_stay(r, q, full, born):
    """Is a row of the club's list about this player's time there? True, False when the years or figures speak against it, None when nobody can tell.
    full: both names have a first name and a surname."""
    first, last = q["start"], q["end"] or q["start"]
    came, left = r["first_year"] or r["last_year"], r["last_year"] or (NOW if r["is_current"] else r["first_year"])
    figures = [x for x in (r["league_appearances"], r["all_appearances"]) if x is not None] if q["apps"] else []
    near = any(abs(q["apps"] - x) <= max(3, q["apps"] // 10) for x in figures)
    if figures and not near and all(max(x, q["apps"]) > 1.5 * min(x, q["apps"]) + 5 for x in figures) or first and born and first - born < 14:
        return False
    if first and came:
        if abs(first - came) > 3 and abs(last - left) > 3:
            return False
        ends = (abs(first - came) <= 1) + (abs(last - left) <= 1)
        return True if ends == 2 or near or ends and full else None
    return True if near or full else None


def unique(rows, key):
    """Blank a value that must be unique when a second row claims it (two pages, one Transfermarkt number)."""
    seen, lost = set(), 0
    for r in rows:
        if r[key] is not None:
            if r[key] in seen:
                r[key] = None
                lost += 1
            seen.add(r[key])
    return lost


def mixed_up(out):
    """Wikidata writes a club of one man into the entry of another man of that name (Masato Nakayama, born in 2001, at Nara Club from the very year in which the one born in 1992 came), or it has two entries
    for one man, with different birth dates. A row that rests on Wikidata alone goes when somebody of that name has a row for the same club and the same years from a better source, and its figures are the same
    or missing. Who has no other club is that man himself, and his second entry goes altogether."""
    words = {r["player_id"]: set(fold(r["known_as"]).split()) for r in out["players"]}
    at, of, pairs = defaultdict(list), defaultdict(dict), defaultdict(set)
    for r in out["player_teams"]:
        of[r["player_id"]][r["team_id"]] = r
        if r["first_year"]:
            at[r["team_id"], r["first_year"], r["last_year"]].append(r)
    for same in at.values():
        for r in (x for x in same if x["sources"] == "D"):
            for o in (x for x in same if x["sources"] != "D"):
                a, b = words.get(r["player_id"]), words.get(o["player_id"])
                equal = (r["league_appearances"], r["league_goals"]) == (o["league_appearances"], o["league_goals"])
                if a and b and (a <= b or b <= a) and (equal if r["league_appearances"] else len(a & b) > 1):     # "Danilo" and "Danilo Sacramento" without figures may be two men
                    pairs[r["player_id"], o["player_id"]].add(r["team_id"])
    gone = {(i, t) for (i, j), teams in pairs.items() for t in (teams if len(teams) == 1 else (t for t, r in of[i].items() if r["sources"] == "D" and t in of[j]))}
    nobody = {i for i, _ in gone if all((i, t) in gone for t in of[i])} - {r["player_id"] for r in out["managers"]}
    out["player_teams"] = [r for r in out["player_teams"] if (r["player_id"], r["team_id"]) not in gone]
    for table, i in {"player_spells": 2, "player_seasons": 1, "player_shirt_numbers": 1}.items():
        out[table] = [r for r in out[table] if (r[0], r[i]) not in gone]
    out["players"] = [r for r in out["players"] if r["player_id"] not in nobody]
    for table in ("player_names", "player_nationalities", "player_positions", "player_youth_spells"):
        out[table] = [r for r in out[table] if r[0] not in nobody]
    return len(gone), len(nobody)


def keep_known_teams(out):
    """Rows that point to a team left out of the database (women's sides, other sports) can't stay; optional pointers are blanked."""
    known, lost = {r["team_id"] for r in out["teams"]}, Counter()
    where = {"player_spells": 2, "player_seasons": 1, "player_shirt_numbers": 1, "tournament_squads": 1, "manager_spells": 2, "team_seasons": 0, "team_stadiums": 0}
    for table, i in where.items():
        n = len(out[table])
        out[table] = [r for r in out[table] if r[i] in known]
        lost[table] = n - len(out[table])
    n = len(out["player_teams"])
    out["player_teams"] = [r for r in out["player_teams"] if r["team_id"] in known]
    lost["player_teams"] = n - len(out["player_teams"])
    for table, i in {"tournament_squads": 5, "staff_spells": 2, "player_youth_spells": 2}.items():
        out[table] = [r if r[i] is None or r[i] in known else (*r[:i], None, *r[i + 1:]) for r in out[table]]
    for r in out["players"] + out["managers"]:
        if r["current_team_id"] not in known:
            r["current_team_id"] = None
    if +lost:
        log("  rows for teams left out: " + ", ".join(f"{k} {v:,}" for k, v in lost.items() if v))


def main():
    ap = argparse.ArgumentParser()
    for name in ("facts", "pages", "wikidata", "transfermarkt", "register-people", "register-teams", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--corrections", help="corrections.csv: facts put right by hand")
    ap.add_argument("--previous", help="the database of an earlier build, so that nobody's number changes")
    ap.add_argument("--dump-date", default="")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    b = Builder(a)
    b.leagues, b.tm_comp, b.wd_position, b.role_names = {}, {}, {}, {}
    b.prepare()
    b.learn_demonyms()
    wd = b.ctx.wd
    for (v,) in b.wcon.execute("SELECT DISTINCT value FROM facts WHERE prop = 'P413'"):
        label = wd.label(int(v[1:])) if v[1:].isdigit() else None
        if label and (x := positions(label)):
            b.wd_position[v], b.role_names[v] = x[0], label
    places = Places(b)
    places.by_hand = adjust.season_leagues(a.corrections)
    places.competitions()
    b.check_lives()
    b.learn_divisions()
    b.read_tables()
    b.learn_club_leagues()
    log(f"competitions: {len(b.out['competitions']):,}")
    b.ctx.placed, b.ctx.fits, b.ctx.league_land, b.ctx.homonym = b.placed, b.fits, b.league_land, b.homonym
    b.people()
    nameless = b.only_on_a_list()
    n = Counter()
    for pid in b.nameless:                             # managers whom only a club's list or a match report names
        b.person(pid, None, None, n)
    log("managers without a page: " + ", ".join(f"{v:,} {k}" for k, v in n.most_common()))
    log("rows that Wikidata has in a namesake's entry: {:,}; second entries for one man: {:,}".format(*mixed_up(b.out)))
    known = b.out["player_teams"], {**{r["wikipedia_title"]: r["player_id"] for r in b.out["players"] if r["wikipedia_title"]}, **{i: i for i in nameless}}, {r["player_id"] for r in b.out["players"] if r["position"] == "Goalkeeper"}, b.issues
    for what, done in (("the clubs' own lists", totals.from_lists(b.ctx.club_lists, *known)), ("the clubs' pages of records", totals.from_records(b.ctx.club_tables, *known)), ("the leagues' all-time scorers", totals.from_scorers(b.ctx.scorer_lists, *known))):
        log(f"figures from {what}: " + ", ".join(f"{k} {v:,}" for k, v in done.most_common()))
    log(f"caps raised to the figure in the list of men with 100 caps: {totals.from_caps(b.ctx.caps_list, b.out['players'], b.out['player_teams'], b.issues):,}")
    log(f"totals below the league figure left out: {totals.below_the_league(b.out['player_teams'], b.issues):,}")
    log(f"universities joined to their team by name: {join_colleges(b.ctx.teams, b.ctx.name_of, b.out['player_youth_spells'], {r['player_id']: r['nationality_id'] for r in b.out['players']}):,}")
    b.settle_births()
    b.settle_states()
    b.settle_managers()
    b.one_in_charge_now()
    places.lives()
    places.stadiums()
    places.team_seasons()
    needed = {r["team_id"] for r in b.out["player_teams"]} | {r[2] for r in b.out["player_spells"]} | {r[2] for r in b.out["manager_spells"]} | {r[2] for r in b.out["staff_spells"]} | {r[2] for r in b.out["player_youth_spells"]} | {r[1] for r in b.out["player_shirt_numbers"]} | {r[1] for r in b.out["tournament_squads"]} | {r[5] for r in b.out["tournament_squads"]}
    needed |= {r["current_team_id"] for r in b.out["players"] + b.out["managers"]} | {r[1] for r in b.out["player_seasons"]} | {r[0] for r in b.out["team_seasons"]} | {r[0] for r in b.out["team_stadiums"]}
    needed |= {b.ctx.teams[t].get("parent") for t in needed if t in b.ctx.teams}
    places.teams(needed)
    keep_known_teams(b.out)
    log(f"leagues of today put right: {leagues_now(b.out['teams'], b.out['team_seasons'], {r['competition_id']: r['tier'] for r in b.out['competitions'] if r['kind'] == 'league'}):,}")
    places.player_leagues()
    places.both_seasons()
    for t, k in (("players", "transfermarkt_id"), ("managers", "transfermarkt_id"), ("teams", "transfermarkt_id"), ("teams", "wikipedia_title"), ("players", "wikipedia_title")):
        n = unique(b.out[t], k)
        if n:
            log(f"  {t}.{k}: {n} doubled values blanked")
    ctx = b.ctx
    b.out["countries"] = list(ctx.countries.row.values())
    today = datetime.date.today().isoformat()
    b.out["sources"] = [
        ("W", "Wikipedia article (infobox)", "https://en.wikipedia.org", "CC BY-SA 4.0", "careers, league appearances and goals, caps, birth, height, clubs, stadiums, managers", a.dump_date or today),
        ("S", "Wikipedia statistics tables", "https://en.wikipedia.org", "CC BY-SA 4.0", "season by season figures, caps by year, managers' win records", a.dump_date or today),
        ("C", "Wikipedia categories", "https://en.wikipedia.org", "CC BY-SA 4.0", "a second record of who played for or managed whom", a.dump_date or today),
        ("L", "Wikipedia lists and squads", "https://en.wikipedia.org", "CC BY-SA 4.0", "club player and manager lists, season and tournament squads, shirt numbers", a.dump_date or today),
        ("D", "Wikidata", "https://www.wikidata.org", "CC0", "ids, dates, and a second record of every spell", today),
        ("T", "transfermarkt-datasets", "https://github.com/dcaribou/transfermarkt-datasets", "CC0", "assists, minutes, all-competition matches and shirt numbers from 2012-13 to July 2026", today)]
    b.out["data_issues"] = [(i, *r) for i, r in enumerate(b.issues.rows, 1)]
    b.out["build_info"] = [("built", datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")), ("wikipedia_version", a.dump_date or today)]
    con = db.create(a.out)
    short = ShortIds(r["team_id"] for r in b.out["teams"])
    for t, cols in db.tables():
        insert(con, t, cols, b.out.get(t, []), short)
    con.commit()
    for t, key in (("players", "player_id"), ("managers", "manager_id")):
        for i, v in Counter(r[key] for r in b.out[t]).most_common(20):
            if v > 1:
                log(f"  {v} times in {t}: {short(i)} " + ", ".join(str(r["known_as"]) for r in b.out[t] if r[key] == i))
    loaded = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t, _ in db.tables()}
    if a.previous:
        log("numbers kept from the previous build: " + ", ".join(f"{k} {v:,}" for k, v in adjust.keep_ids(con, a.previous).items()))
    refused = adjust.corrections(con, a.corrections)
    log(f"corrections made by hand: {con.execute('SELECT count(*) FROM corrections').fetchone()[0]}, refused: {len(refused)}")
    for x in refused:
        log("   " + x)
    bad = db.finish(con)
    log(f"broken links between tables: {len(bad)}")
    for x in Counter((r[0], r[2]) for r in bad).most_common(10):
        log(f"   {x}")
    for t, _ in db.tables():
        n, given = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0], len(b.out.get(t, []))
        log(f"{t:22} {n:>10,}" + (f"   ({given - loaded[t]:,} repeats skipped)" if given > loaded[t] else ""))
    con.close()
    log(f"size {os.path.getsize(a.out) / 1e6:.0f} MB")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
