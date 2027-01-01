"""Everything the merging rules need to look up, built once from the facts: teams, countries, what a category or a bare name means,
who appears on which list, which shirt numbers were worn, and how Transfermarkt's club numbers translate."""
import datetime
import difflib
import re
import sys
from collections import Counter, defaultdict

from leagues import season_name
from names import fold, person_name
from pages import base_title
from teams import (BRITISH, ONCE_A_CLUB, OWN_CLUB, SECOND_TEAM, A_TEAM, FOOTBALL_KIN, OTHER_CODE, PARTS, STATES, UK, WOMEN, build_countries, country_of, iso_date, team_kind)
from titles import NOW, SEASON_NOW, Majority, Titles, fact_files, name_id, read_facts, read_file, sports_words
from totals import CAPS_ONLY

LINKS = {"Mohun Bagan AC": "Mohun Bagan Super Giant", "Hong Kong Football Club": "HKFC (football club)"}     # pages that were missing on the day of the copy, though hundreds of players link to them
SEASONS_OF = {"SK Rapid": "SK Rapid Wien"}                # "2025–26 SK Rapid season": the page of that name is about a club in Norway
JOIN = {"Club Aviación Nacional": "Atlético Madrid", "UMF Selfoss": "Selfoss (men's football)", "AC Boulogne-Billancourt": "AC Boulogne-Billancourt (football)", "USM Malakoff": "USM Malakoff (football)",
        "Olympiacos CFP": "Olympiacos F.C.", "SD Crvena zvezda": "Red Star Belgrade", "Dynamo Moscow": "FC Dynamo Moscow", "Djurgårdens IF": "Djurgårdens IF Fotboll", "Breiðablik (sports club)": "Breiðablik (men's football)",
        "Panionios G.S.S.": "Panionios F.C.", "G.S. Iraklis Thessaloniki": "Iraklis F.C. (Thessaloniki)", "Athletic Union of Larissa": "Athlitiki Enosi Larissa F.C.", "Resovia (sports club)": "Resovia (football)",
        "Byåsen IL": "Byåsen Toppfotball", "Kramfors-Alliansen": "Kramfors-Alliansen Fotboll", "Falu BS": "Falu BS Fotboll", "Club athlétique bizertin": "CA Bizertin", "Létavértes SC '97": "Létavértes SC",
        "Association amicale de la jeunesse blésoise": "Blois Football 41"}      # one club with two pages
# second teams whose name and first lines don't lead to their club
PARENT = {"FC Kazanka Moscow": "FC Lokomotiv Moscow", "FC Montreal": "CF Montréal", "North Texas SC": "FC Dallas", "Real Monarchs": "Real Salt Lake", "Pumas Tabasco": "Pumas UNAM", "Club Universidad Nacional Premier": "Pumas UNAM", "Mineros de Zacatecas Premier": "Mineros de Zacatecas",
          "Sociedade Esportiva Palmeiras B": "SE Palmeiras", "PFC Litex Lovech II": "PFC Litex Lovech", "Whitecaps FC 2": "Vancouver Whitecaps FC", "Whitecaps FC Prospects": "Vancouver Whitecaps FC", "Toronto FC II": "Toronto FC",
          "Johor Darul Ta'zim II F.C.": "Johor Darul Ta'zim F.C.", "FC Illichivets-2 Mariupol": "FC Mariupol", "FC Dnipro-3 Dnipropetrovsk": "FC Dnipro", "FC Terek-2 Grozny": "FC Akhmat Grozny", "FC Astra II": "FC Astra Giurgiu"}
HOME = {"Basque Country national football team": "Spain"}            # in France according to Wikidata
ROBOT_PAGES = {"Coritiba Foot Ball Club", "FC Kuban Krasnodar"}      # in over a hundred Wikipedias, but hardly because so many people know them
LINES = {"Royal Excelsior Mouscron": "Royal Excel Mouscron"}          # the older club and the one that took its place, where neither page nor name shows it
_SQUAD_SKIP = re.compile(r"(?i)\b(?:reserves?|academy|youth|under|u-?\d\d|women|ladies|former|notable|retired|legends?|staff|b team|futsal|juniors?|development|girls|hall of fame|all-time|captains|records?|internationals?|draft|preliminary|standby|withdrew|provisional)\b")
_AWAY = re.compile(r"\bout\b|\boutgoing|\bdepart(?!ments?)|\bloan|\bleft\b|\bleav|\bsold\b|\breleas")


def away(headings):
    """Does a list on a season's page hold players who had gone before the season, or were on loan elsewhere? "Out on loan", "Transfers out", "Departures", but not "Loans in" or "Left club during season"."""
    for h in reversed([h.lower() for h in headings]):
        if re.search(r"\bduring\b|\bmid-?season|before (?:the )?end", h) or re.search(r"\bin\b|\bfrom\b", h) and not re.search(r"\bout\b", h):
            return False
        if _AWAY.search(h):
            return True
    return False


# these look like second teams or academies, but each one was the club itself before it took another name
ITSELF = ("FC Lokomotiv-2 Moscow", "RC Celta de Vigo C", "Qingdao Youth Island F.C.", "Queensland Academy of Sport Football (Soccer) Program", "Viktor Ponedelnik Academy Rostov-on-Don", "Viktor Ponedelnik Academy", "FC Viktor Ponedelnik Academy",
          "Saint Vincent Motor Systems 3", "Los Angeles Salsa U-23", "JK Narva Trans II", "SV Amateure", "Wiener Amateure", "Wiener Amateur-SV", "FC Rotor-2 Mikhaylovka", "Esporte Clube Dom Pedro II", "BVB International Academy Waterloo",
          "North Carolina Fusion U23", "OKC Energy U23", "Seattle Sounders U23", "Seattle Sounders U-23", "Seattle Sounders FC U23", "California United FC II", "CF Peralada-Girona B", "Wythenshawe Amateurs F.C.", "Drumchapel Amateurs F.C.", "Edusport Academy",
          "BTB Academy", "Ubuntu Football Academy", "JCT Football Academy", "Thermal Teolo Academy", "Newington Youth Club F.C.", "Azkals Development Academy", "Rush Canada Academy", "Brunei Youth Team")
# "Metz B", "Bayern Munich II", "Lille reserves": a link that leads to the club's own page but means its second team or its academy
SIDE = re.compile(r"(?:[\s-](?:B|C|II|III|2|3)|\s\((?:A|B|C|R|res\.?|II)\))$|-[23]\b|\breserves?\b|\bU-?\s?(?:1\d|2[0-3])s?\b|\bunder-?\s?\d\d|\bacademy\b|\byouth\b|\bamateur(?:s|e)\b|\bprimavera\b|\bB[- ]team\b|^jong\b|\bsecond team\b|\bcastilla\b|\bjuvenil\b|\bnext gen\b|\bfuturo\b|^SL ?16\b", re.I)
_THIRD = re.compile(r"(?:[\s-](?:C|III|3)|\(C\))$|-3\b", re.I)
_A_CLUB = re.compile(r"(?i)club|team|franchise|squad|sports organi[sz]ation|\bside\b")
_NOT_PLAYED = re.compile(r"(?i)\bguest$|\bbandy$|\btrialists?$")         # "Celtic F.C. wartime guest players"
_BRITAIN = {"England", "Scotland", "Wales", "Northern Ireland"}
_YOUNG = re.compile(r"\bU-?\s?1\d|\bunder-?\s?1\d|\byouth\b|\bacademy\b|\bprimavera\b|\bjuvenil\b", re.I)
_ABOUT_TEAMS = re.compile(r"^\w+ reserve (?:football|soccer) teams$|league record by opponent$|^Football club \(East Germany\)$| proposal$|^(?:Histor(?:y|ies) of|[Ll]ists? of|(?:Football|Soccer) in|Oldest|World Team of|Foreign footballers in) | at the (?:FIFA|UEFA|AFC|CAF|\d{4}|Summer|Olympic|Africa|Copa) ?| in (?:European|African|Asian|South American|international|continental) football$|\b(?:clubs|teams) in | (?:derby|rivalry|bid|Bid|season|Stadium|Recreation Ground|representative matches)(?: \([^()]*\))?$| Derby \(| Player of the Year$|^[A-Z]\w+ football clubs$| F\.C\. in Asia$| in the (?:First|Second|Premier) League$")
_ABOUT_ONE = re.compile(r"^(?:History|List) of |(?: players| records and statistics)$| \(\d{4}[–-](?:\d{4}|present)\)$|^\d{4}(?:[–-]\d\d)? | season$")
_NO_CLUB_CATS = re.compile(r"(?i)^\d{3,4} (?:births|deaths)$|^fictional |(?:television series|radio comedy programmes|comedy programmes)$")
_A_CLUB_OF = re.compile(r"\b(?:is|was|are|were) (?:an?|the|one of the) (?:[a-z][\w-]* ){0,3}?((?:[A-Z][\w'’.-]+ ){0,2}?[A-Z][\w'’.-]+) (?:[a-z][\w-]* ){0,4}?(?:football|soccer|sports|club|team|multi)")        # "is an Indian professional football club"
_CLUB_FROM = re.compile(r"^(?:[a-z]+ ){0,2}((?:[A-Z][\w'’.-]+ ){1,2})(?:[a-z][\w-]* ){0,3}(?:football|soccer|sports?|club|team)")                                                                                # "Belizean football club"
_NOT_A_TEAM = re.compile(r"(?i)^(?:unknown\b.*|no (?:club|team|league)\b.*|(?:did|does) ?n[o'’]t play.*|retired|banned|suspended|injured|inactive|free agents?|unattached|(?:.*\s)?totals?:?|D4|without (?:a )?(?:club|team)|released|world war.*|n/?a|none|"
                         r"various(?: clubs| teams)?|played in .*|(?:sub|under|u)[\s-]?\d\d|\(\d+\).*|(?:notes?|last updated?|correct as of)\b.*|\d{4}\s?[–-]\s?(?:\d{2,4}|present)\b.*|\d{4} in .*|\d{4} .*\b(?:universiade|olympics|cup|championships?|games|league|season|soccer team|football team)|.{71,}|\W*|\d+)$")
# only for names without a link: "Persian Gulf Cup" and "Chelsea U19 Head Coach" are no clubs either
_NO_NAME = re.compile(r"(?i)\b(?:league|championships?|cup|division|universiade)$|\bcoach(?:ing)?\b(?! works)|\bassistan(?:t|ce)\b|\bmanager\b|\bdirector\b|\binstructor\b")
_NO_CLUB = re.compile(r"\btrials?\b|\s(?:v|vs|versus)\.?\s|\bunofficial\b|\brepresentative|\bselect(?:ion|ed)?\b|\ball-?\s?stars?\b|\bXI\b|\bpro-?\s?40\b|\bproject-?\s?40\b", re.I)
_SCHOOL = re.compile(r"(?i)\bschools?$|\bh\.?s\.?$|\bschool of\b|\bgymnasium$|\blyc[ée]e\b|\bcolegio\b|\bliceo\b")
_UNIVERSITY = re.compile(r"(?i)\buniversity\b(?! inter)|\bdaigaku\b|\bcolleges?$|\binstitute of\b")
# "Ukraine-21", "England U18", "Brazil Olympic", "Italy B": a country's younger or second team
_NATION_SIDE = re.compile(r"(?i)[\s-]*(?:\((?P<c>[^()]*)\)|(?:national\s+)?(?:u|under)?[\s-]?(?P<age>1[4-9]|2[0-3])s?|(?P<w>olympics?|youth|amateurs?|b|a'|schoolboys?|students?|universit(?:y|ies)|military|juniors?))(?:\s+(?:national\s+)?(?:football\s+)?team)?$")
_COMP_WORDS = re.compile(r"(?i)(FIFA World Cup|UEFA Euro(?:pean)?(?: Championship| Nations' Cup)?|European Nations' Cup|Copa Am[eé]rica|South American Championship|Africa(?:n)? Cup of Nations|AFC Asian Cup|CONCACAF (?:Gold Cup|Championship|Nations Cup)|FIFA Confederations Cup|King Fahd Cup|OFC Nations Cup|Summer Olympics|UEFA Nations League Finals|CONCACAF Nations League Finals|Asian Games|FIFA Arab Cup|Arabian Gulf Cup)")


def tidy(name):
    """What is left of a club's name without the slips of the pen: '[[Al-Salt SC|Al-Salt (loan)]]', 'rowspan="6" Doncaster Rovers', 'Wivenhoe Town - loan', 'fr:FC Blida', 'FC Gagra[ru]'."""
    n = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]|]*)(?:\]+|$)", r"\1", name or "")
    n = re.sub(r"(?i)^\W*(?:row|col)span\s*=\s*\"?\d+\"?\W*", "", n)
    n = re.sub(r"(?i)\s*\((?:loan|guest|indoor|trial)\)\s*$|[\s–(\[-]+(?:on )?loan[)\]. ]*$", "", n)
    n = re.sub(r"^[a-z]{2}:(?=\S)|\s*\[[a-z]{2,3}\]$", "", n)
    return re.sub(r"\s+", " ", re.sub(r"[\[\]{}|<>]+", " ", n)).strip(" ?!*•·,;:")


class Context:
    def __init__(self, log):
        self.log = log
        self.fold = fold
        self.titles = Titles()
        self.teams, self.new_teams = {}, []            # new_teams: clubs without a page, met while reading careers
        self.labels = Majority()
        self.cat_team, self.cat_managed = {}, {}
        self.listed, self.managed_lists = defaultdict(list), defaultdict(list)
        self.scorer_lists = []                         # [(page, person title, [(team id, goals, matches)])] from the all-time scorers of the leagues
        self.caps_list = {}                            # person title -> caps, from "List of men's footballers with 100 or more international caps"
        self.club_tables = []                          # the same for the tables on "List of FC Porto records and statistics": [(page, year, team id, [[(person title, row)]])]
        self.club_lists = []                           # [(page, year of its last edit, team id, [(person title, row)])]
        self.unnamed = []                              # [(team id, row)] of the managers in lists who have no page, or no link to it
        self.unlinked = defaultdict(set)               # team -> surnames that stand in its list without a link to a page, and the whole names of those with one
        self.no_page = defaultdict(list)               # team -> [(name, first year)] of the players in its list without a link to a page
        self.strangers, self.known_by = [], {}           # [(that list of people, team id, row)] for the players in those lists who have no page; id -> what such a man is called
        self.numbers = defaultdict(list)               # person title -> [(team id, season, start year, number, source)]
        self.squads = defaultdict(list)                # person title -> [(team id, tournament, year, number, club title, caps)]
        self.tm_team, self.tm_league, self.tm_caps, self.tm_managers = {}, {}, {}, defaultdict(list)
        self.tm_year = {}                              # Transfermarkt number -> {season: team id}, for the few numbers that stand for two clubs, one after the other
        self.line, self.lineage = {}, {}               # clubs of one name, one after the other
        self.all_listed = set()
        self.tm_season, self.on_tm = {}, set()         # (team, season) -> "all" when every match has a record of who played; teams with a Transfermarkt number
        self.today = datetime.date.today().isoformat()
        self.current_manager, self.head_coach_of = {}, defaultdict(list)
        self.manager_cover = {}                        # team id -> everyone on the club's own list of managers, and the years it covers
        self.same = {}                                 # a second Wikidata entry -> the team it repeats
        self.by_title = {}                             # pages that aren't a football club's own (a whole sports club, a town) -> the team players' pages mean by them
        self.apart = {}                                # see split_up()
        self._cache, self._life = {}, {}
        self.own, self.heirs = {}, {}                  # see eras()
        self.contests = set()                          # the titles of all pages about leagues and cups
        self.called = None                             # {words of a club's name without "FC" and the like: {(team, all words of that name)}}, made when first needed
        self.placed = None                             # the Builder's rule for the second team's rows in a season table
        self.fits = None                               # and its answer to: was this club in the league of this row?
        self.league_land = None                        # (page of a league, year) -> the country of that league
        self.homonym = None                            # the Builder's answer to: which other club of this name was in that league?
        self.abroad = []                               # spells that a link had put at a club of the same name in another country

    # ---------------------------------------------------------------- reading
    def read(self, facts_dir):
        self.facts = defaultdict(list)
        t = self.titles
        for r in read_facts(facts_dir, ".facts.zst"):
            self.facts[r["k"]].append(r)
            if r["k"] in ("club", "national", "venue", "season", "competition"):
                if r["title"] not in t.page or r["k"] in ("club", "national"):
                    t.add(r["title"], r["page_id"], r["k"])
        self.people = []                               # compact view of every person, for the votes below
        self.first_years = []                          # when each of those spells began, in the same order
        self.spans = []                                # first and last year of the club spells, as one number
        self.born = {}                                 # exact birth dates given on the pages
        self.divisions = Counter()                     # (league page or None, the words used for it, club page, year) in the season tables
        it = sys.intern
        read = {}                                      # title -> (revision, file); a page fetched a second time stands in two files
        self.copy_in = {}                              # title -> the file with its newest copy, for those pages
        for path, p in ((path, p) for path in fact_files(facts_dir, ".people.zst") for p in read_file(path)):
            if p["title"] in read:
                read[p["title"]] = max(read[p["title"]], (p.get("rev") or 0, path), key=lambda x: x[0])
                self.copy_in[p["title"]] = read[p["title"]][1]
                continue
            read[p["title"]] = (p.get("rev") or 0, path)
            t.add(p["title"], p["page_id"], "person")
            for r in p.get("seasons", ()):
                if r["division_page"] or r["division"]:
                    self.divisions[(it(r["division_page"]) if r["division_page"] else None, it(r["division"] or ""), it(r["team"] or ""), r["start"])] += 1
            self.people.append((p["title"], [(it(s["team"]) if s["team"] else None, it(s["name"])) for s in p["senior"] + p["national"]], [it(c) for c in p["cats"] if c.endswith(("players", "footballers", "managers", "coaches"))],
                                [(it(s["team"]) if s["team"] else None, it(s["name"])) for s in p["managed"] if s["role"] in ("manager", "caretaker", "player-manager")], [(it(s["team"]) if s["team"] else None) for s in p["youth"] + p["college"]]))
            if p.get("dob") and p.get("dob_precision") == "day":
                self.born[p["title"]] = p["dob"]
            self.first_years.append([(s["start"], s["apps"]) for s in p["senior"] + p["national"]])
            self.spans.append(tuple((s["start"] or 0) * 10000 + (9999 if s["open"] else s["end"] or s["start"] or 0) for s in p["senior"]))
        self.log(f"read {len(self.people):,} people and " + ", ".join(f"{len(v):,} {k}" for k, v in self.facts.items()))

    def link(self, pages_dir, extra_wanted=()):
        """Load the redirects and Wikidata numbers that matter."""
        want = set(extra_wanted)
        for _, sen, _, man, you in self.people:
            want.update(a for a, _ in sen if a)
            want.update(a for a, _ in man if a)
            want.update(a for a in you if a)
        f = self.facts
        for r in f["season"]:
            want.add(r["club"])
            want.add(r["league"][0])
            want.update(a for a, _ in r["stadiums"] + r["managers"])
            want.update(q["title"] for s in r["squads"] for q in s["rows"])
        for r in f["club"] + f["national"]:
            want.update(a for a, _ in r["grounds"] + r.get("managers", []) + r.get("coach", []))
            want.update(q["title"] for s in r["squads"] for q in s["rows"])
            want.add((r.get("league") or [None])[0])
        for r in f["squads"]:
            want.update(q["title"] for s in r["squads"] for q in s["rows"])
            want.update(q.get("club_title") for s in r["squads"] for q in s["rows"])
        for k in ("navbox", "player list", "manager list"):
            for r in f[k]:
                want.update(q["title"] for q in r["rows"])
                want.add(r.get("team"))
                want.add(r.get("team_link"))
                want.add(r.get("team_text"))
                want.update(a for a, _ in r.get("coach", []))
        for r in f["caps list"] + f["scorer list"]:
            want.update(q["title"] for q in r["rows"])
            want.update(c[0] for q in r["rows"] for c in q.get("clubs", ()))
        for r in f["club records"]:
            want.add(r["team"])
            want.update(q["title"] for t in r["tables"] for q in t["rows"])
        for r in f["venue"]:
            want.update(x["team"] for x in r["tenants"])
        for r in f["competition"]:
            want.add(season_name(r["title"]))
            for t in r.get("standings") or ():
                want.update([t["box"][0]] if t["box"] else ())
                want.update(["Template:" + t["template"]] if "template" in t else ())
                want.update(title for c in t["clubs"] for title in (c[0], c[3]))
        for r in f["league table"]:
            want.update(c[0] for t in r["tables"] for c in t["clubs"])
        want.update(page for page, *_ in self.divisions if page)
        want.update([season_name(t) for t in (*{page for page, *_ in self.divisions if page}, *extra_wanted, *(r["league"][0] for r in f["season"]), *((r.get("league") or [None])[0] for r in f["club"]))])
        want.discard(None)
        want.update({re.sub(r" (?:players|footballers)$", "", c) for _, _, cats, _, _ in self.people for c in cats if c.endswith((" players", " footballers"))})
        self.titles.load_redirects(pages_dir, want, self.titles.page)
        self.titles.load_qids(pages_dir)
        self.put_tables_in()
        self.log(f"redirects kept: {len(self.titles.redirect):,}; pages with a Wikidata number: {sum(1 for p in self.titles.page.values() if p in self.titles.qid):,} of {len(self.titles.page):,}")

    def put_tables_in(self):
        """"2024–25 Serie A" shows {{2024–25 Serie A table}}: the league tables that stand in templates go where the page shows them."""
        tables, n = {r["title"]: r["tables"] for r in self.facts["league table"]}, 0
        for r in self.facts["competition"]:
            if any("template" in t for t in r.get("standings") or ()):
                out = []
                for t in r["standings"]:
                    here = [t] if "template" not in t else [{**x, "at": t["at"] + x["at"], "box": t["box"], "doubt": max(t["doubt"], x["doubt"]), "pos": t["pos"]} for x in tables.get((self.titles.final("Template:" + t["template"]) or "")[9:], ())]
                    n += len(here) if "template" in t else 0
                    out += here
                r["standings"] = out
        self.log(f"league tables that stand in templates: {len(tables):,}, shown on pages {n:,} times")

    # ---------------------------------------------------------------- teams
    @staticmethod
    def named_apart(name, title):
        """The box of a club bears another name than its page: "FC Brugg" on the page Brugg, "Real Terme" on
        the page Galzignano Terme. "Al-Hilal United" on the page Al-Hilal United FC is the same name."""
        a, b = sports_words(name), sports_words(title)
        return bool(a) and (a != b or fold(title) == " ".join(b) and fold(name) != fold(title))

    def build_teams(self, wd):
        self.wd = wd
        ti = self.titles
        self.countries, self.nation_team = build_countries(self.facts["national"], ti, wd)     # nation_team: team id -> country id
        self.country_team = {}
        for tid, cid in self.nation_team.items():
            self.country_team.setdefault(cid, tid)
        ids = {n: self.country_team.get(self.countries.by_name.get(fold(n))) for n in STATES}
        self.states = {ids[n]: years for n, years in STATES.items() if ids[n]}       # team id -> its first and last year
        about = []                                     # pages about clubs that aren't a club's page
        for kind in ("club", "national"):
            for r in self.facts[kind]:
                tid = ti.id_of(r["title"])
                if tid in self.teams or _NOT_A_TEAM.search(r["title"]) or any(_NO_CLUB_CATS.search(c) for c in r["cats"]):
                    continue
                if _ABOUT_TEAMS.search(r["title"]):
                    about.append((tid, r))
                    if ti.id_of(_ABOUT_ONE.sub("", r["title"])) or not re.search(r"(?i)football clubs in", " ".join(r["cats"])) or not r["title"].startswith("History of"):
                        continue                       # "History of Valle d'Aosta Calcio" is the only page that club has
                classes = [wd.label(c) or "" for c in wd.items(tid, "P31")]
                k = team_kind(r["title"], r["name"], kind, r["cats"], classes, league=(r.get("league") or [None])[0] or "", lead=r.get("lead") or "")
                other = k == "club" and bool(classes) and not any(_A_CLUB.search(c) for c in classes) and self.named_apart(r["name"] or "", r["title"])
                if k == "club" and any(re.search(r"(?i)\bfilm\b|\bderby\b|\bdance\b", c) for c in classes):
                    continue                           # a page that borrows the box of a club
                if k == "club" and SECOND_TEAM.search((r.get("lead") or "")[:300]) and r["title"] not in ONCE_A_CLUB and r["title"] not in OWN_CLUB:
                    k = "reserve"
                if k == "national" and tid not in self.nation_team:
                    k = "representative"
                cid = self.nation_team.get(tid) or self.countries.find(HOME.get(r["title"]))
                if cid is None and kind == "national":
                    cid = self.nation_named(r["title"]) or self.countries.find(r["name"]) or next((c for c in wd.items(tid, "P1532") + wd.items(tid, "P17") if c in self.countries.row), None)
                if cid is None:
                    cid = country_of(r["cats"], r["lead"], tid, self.countries, wd)
                if k in ("club", "reserve", "youth") and cid and cid == self.countries.by_name.get("monaco"):
                    cid = self.countries.by_name.get("france")       # a club from Monaco is a French club: it has never played anywhere else
                self.teams[tid] = {"id": tid, "title": r["title"], "kind": k, "country": cid, "page": r, "box": kind, "match_names": self.match_names(r["title"], r["name"], wd, tid)}
                if other:                              # FC Brugg has its box on the page of the town of Brugg
                    self.teams[tid]["on_page_of"] = classes[0]
        for tid, r in about:                           # a link to "History of Dundalk F.C. (1903–1965)" means Dundalk
            x = ti.id_of(_ABOUT_ONE.sub("", r["title"]))
            if tid not in self.teams and x in self.teams:
                self.same[tid] = x
        self.log(f"teams with a page: {len(self.teams):,} " + str(dict(Counter(str(t["kind"]) for t in self.teams.values()))))
        # teams that only Wikidata describes
        by_words = defaultdict(set)
        for t in self.teams.values():
            if t["kind"] == "club":
                for nm in t["match_names"]:
                    by_words[(" ".join(sports_words(nm)), t["country"])].add(t["id"])
        added = 0
        for tid in wd.team_ids:
            if tid in self.teams or tid in self.same:
                continue
            label = wd.label(tid)
            title = wd.one(tid, "enwiki")
            if not label or _NOT_A_TEAM.search(label) or _ABOUT_TEAMS.search(title or label):
                continue
            classes = [wd.label(c) or "" for c in wd.items(tid, "P31")]
            what = " ".join(classes) + (wd.one(tid, "description") or "")
            if what and not A_TEAM.search(what) or classes and not any(A_TEAM.search(c) for c in classes) and re.search(r"(?i)^(?:human|position|profession|occupation|holding company|nation at|list of|wikimedia list)", classes[0]):
                continue                               # "assistant coach", "Germany at the FIFA World Cup", City Football Group
            if classes and all(re.search(r"(?i)\bleague\b|\bcompetition\b|\bseason\b", c) for c in classes if A_TEAM.search(c)) and any(A_TEAM.search(c) for c in classes):
                continue                               # a player's club that turns out to be a person, a river, a lighthouse or a whole league
            sports = set(wd.items(tid, "P641"))
            if sports and not sports & FOOTBALL_KIN:   # Remco Evenepoel's cycling teams, W. G. Grace's cricket clubs
                continue
            k = team_kind(title or label, label, "national" if re.search(r"(?i)national .*team|\bolympic (?:football|soccer) team$", label) else "wikidata", [], classes, wd.one(tid, "description") or "")
            cid = (self.nation_named(label) if k in ("national", "national youth", "representative") else None) or country_of([], wd.one(tid, "description"), tid, self.countries, wd)
            if k == "national":
                k = "representative"
            if k == "club":
                twins = by_words.get((" ".join(sports_words(label)), cid), set()) if sports_words(label) else set()
                exact = {t for t in twins if fold(label) in self.teams[t]["match_names"]}
                if len(exact or twins) == 1:           # a second Wikidata entry for a club we already have
                    self.same[tid] = next(iter(exact or twins))
                    continue
            self.teams[tid] = {"id": tid, "title": title if title and ti.final(title) == title else None, "kind": k, "country": cid, "page": None, "box": "wikidata", "label": label, "match_names": self.match_names(None, label, wd, tid)}
            added += 1
            if self.teams[tid]["title"]:
                self.by_title[title] = tid
        self.find_countries()
        self.join_sections()
        self.find_lines()
        self.find_parents()
        self.nation_sides = {}                         # (country, "21" / "olympic" / "b" …) -> that national side
        for t in sorted(self.teams.values(), key=lambda t: (t["page"] is None, -int(wd.one(t["id"], "sitelinks") or 0), t["id"])):
            if t["kind"] == "national youth" and t["country"]:
                words = base_title(t["title"]) if t["title"] else t.get("label") or ""
                m = re.search(r"(?i)\bunder-?\s?(\d\d)\b|\bu-?(\d\d)\b|\b(olympic|youth|amateur|B|military|student|university)\b", words)
                if m:
                    self.nation_sides.setdefault((t["country"], m.group(1) or m.group(2) or m.group(3).lower()), t["id"])
        self.log(f"teams known only to Wikidata: {added:,}; second entries for a club we have: {len(self.same):,}; clubs whose second team has a record of its own: {len(self.sides):,}")

    def nation_named(self, title):
        """The country in the name of a national side: "Scotland national under-18 football team", "Greece Olympic football team"."""
        base = re.split(r"(?i)\s+(?:men's\s+|women's\s+)?(?:national|olympic|official|under-?\s?\d\d|u-?\d\d)\b", base_title(title))[0]
        return self.countries.by_name.get(fold(base))

    def find_countries(self):
        """A country for clubs whose page doesn't name one outright: the one the other clubs of its categories share ("Football clubs in Kolkata"), the one in its first sentence
        ("an Indian professional football club"), or the one its town lies in."""
        wd, by_name, company, words = self.wd, self.countries.by_name, defaultdict(Counter), Majority()
        def first(t):
            m = _A_CLUB_OF.search((t["page"].get("lead") or "")[:300]) if t["page"] else _CLUB_FROM.search(wd.one(t["id"], "description") or "")
            return fold(m.group(1)) if m else None
        for t in self.teams.values():
            if t["country"] and t["kind"] in ("club", "reserve", "youth", "college", "representative"):
                for c in t["page"]["cats"] if t["page"] else ():
                    company[c][t["country"]] += 1
                if w := first(t):
                    words.add(w, [t["country"]])
        gone = {t["id"] for t in self.teams.values() if t["country"] and t["kind"] in ("club", "reserve") and self.countries.row[t["country"]]["is_former"]}        # "Football clubs in Yugoslavia": in which of today's countries?
        sure = {c: n.most_common(1)[0][0] for c, n in company.items() if n.most_common(1)[0][1] >= 3 and n.most_common(1)[0][1] >= 0.95 * sum(n.values())}
        found = Counter()
        for t in self.teams.values():
            if t["country"] and t["id"] not in gone or t["kind"] in (None, "national"):
                continue
            i, desc = t["id"], wd.one(t["id"], "description") or ""
            old, t["country"] = t["country"], None
            for c in wd.items(i, "P17"):               # "Second Polish Republic", "Nazi Germany": known by another name today
                t["country"] = t["country"] or by_name.get(fold(wd.label(c) or ""))
            how = "country"
            if not t["country"] and t["page"]:
                votes = Counter(sure[c] for c in t["page"]["cats"] if c in sure)
                if votes and votes.most_common(1)[0][1] > 0.7 * sum(votes.values()):
                    t["country"], how = votes.most_common(1)[0][0], "categories"
            if not t["country"] and (w := first(t)):
                t["country"], how = by_name.get(w) or words.best(w, 0.9, 3), "first sentence"
            if not t["country"] and (m := re.search(r" (?:in|from) (?:the )?([A-Z].*)$", desc)):
                t["country"], how = self.countries.find(m.group(1)), "description"
            if not t["country"]:
                t["country"] = next((c for place in wd.items(i, "P131") + wd.items(i, "P159") for c in wd.items(place, "P17") if c in self.countries.row), None)
                how = "town"
            if not t["country"] and t["kind"] == "college" and "men's soccer" in (t["title"] or t.get("label") or ""):
                t["country"], how = by_name.get("united states"), "college"
            if old and (not t["country"] or self.countries.row[t["country"]]["name"] not in PARTS.get(self.countries.row[old]["name"], ())):
                t["country"], how = old, "of a country that is gone"
            found[how if t["country"] else "none"] += 1
        self.log(f"countries for teams that name none: {dict(found)}")

    def sections(self):
        """{sports club: its football team} where both have a record. Wikidata says that the team is part of the club, or the team's page is titled like a department
        ("ÍR (men's football)", "Strømsgodset Toppfotball") and shares a name with the sports club."""
        wd, whole, sporty = self.wd, set(), set()
        for t in self.teams.values():
            if t["kind"] in ("club", "other"):
                words = " | ".join(wd.label(c) or "" for c in wd.items(t["id"], "P31"))
                if re.search(r"(?i)multi-?\s?sports? club|sports organi[sz]ation", words) or re.search(r"(?i)\bsports club\b", words) and not re.search(r"(?i)football", words) or len(wd.items(t["id"], "P641")) > 1 or re.search(r"\(sports club\)$", t["title"] or ""):
                    whole.add(t["id"])
                elif re.search(r"(?i)\bsports club\b", words):
                    sporty.add(t["id"])
        by_name = defaultdict(set)
        for i in whole | sporty:
            for nm in self.teams[i]["match_names"]:
                by_name[(nm, self.teams[i]["country"])].add(i)
        found = defaultdict(set)
        for x, t in self.teams.items():
            if t["kind"] != "club" or not t["page"] or x in whole:
                continue
            up = {y for y in wd.items(x, "P361") + wd.items(x, "P749") if y in whole and (self.kin(y, x) or 2736 in wd.items(y, "P641") and y in wd.items(x, "P361"))}
            if not up and re.search(r"(?i)\((?:men's |association )?(?:football|soccer)(?: club| team)?\)$|\b(?:fotboll|(?:topp)?fotball|fodbold|football)$", t["title"]):
                full = t["page"].get("full_name")
                up = {y for nm in t["match_names"] for y in by_name[(nm, t["country"])] if y in whole} or (by_name[(fold(full), t["country"])] if full else set())
            for y in up:
                found[y].add(x)
        return {y: min(xs, key=lambda i: (-int(wd.one(i, "sitelinks") or 0), i)) for y, xs in found.items() if len(xs) == 1 or all(self.kin(y, x) for x in xs)}

    def join_sections(self):
        """Fenerbahçe S.K. is a sports club, Fenerbahçe S.K. (football) its football team. Players' pages link to either; both mean the team."""
        found = self.sections()
        no_page = defaultdict(list)                    # a sports club whose page isn't a football club's is known by its name in Wikidata
        for i, t in self.teams.items():
            if not t["page"]:
                no_page[t["title"] or t.get("label")].append(i)
        for a, b in JOIN.items():
            y, x = self.titles.id_of(a), self.titles.id_of(b)
            for y in [y] if y in self.teams else no_page[a]:
                if x in self.teams and y != x:
                    found[y] = x
        for y, x in found.items():
            if x in self.same or y in self.same or x in found:
                continue
            self.same[y] = x
            self.teams[x]["match_names"] |= self.teams[y]["match_names"]
            self.teams.pop(y)
        self.log(f"football teams joined to their sports club: {len(found):,}")

    def find_lines(self, more=()):
        """Clubs that carried one name one after the other: AC Cesena until 2018, Cesena FC since. Players' pages often link to the wrong one of them, and the years of a spell tell.
        self.line: team id -> {team id: (first year, last year)} of the whole line; self.lineage: team id -> the best known club of its line."""
        wd = self.wd
        def names(t):
            shown = {base_title(t["title"]) if t["title"] else "", (t["page"] or {}).get("name") or t.get("label") or ""}
            return {" ".join(w for w in sports_words(re.sub(r"\([^()]*\)", " ", nm)) if not re.fullmatch(r"(?:18|19|20)\d\d", w)) for nm in shown} - {""}
        clubs = {i: t for i, t in self.teams.items() if t["kind"] == "club" and t["box"] != "name" and t["country"]}
        more = [*more, *((self.titles.id_of(a), self.titles.id_of(b)) for a, b in LINES.items())]
        life = {}
        for i, t in clubs.items():
            m = re.search(r"\((\d{4})[–-](\d{4})\)$", t["title"] or "")          # "Minnesota United FC (2010–2016)"
            life[i] = [int(m.group(1)), int(m.group(2))] if m else [self.lifetime(i)[0] or 0, self.lifetime(i)[1] or 9999]
        after, by_name = {(a, b) for a, b in more if a in clubs and b in clubs}, defaultdict(set)       # (the older club, the one that took its place)
        for i, t in clubs.items():
            for nm in names(t):
                by_name[(nm, t["country"])].add(i)
            for prop in ("P1365", "P1366"):            # replaces, replaced by
                for j in wd.items(i, prop):
                    j = self.same.get(j, j)
                    if j in clubs and j != i and clubs[j]["country"] == t["country"] and self.kin(i, j):
                        after.add((j, i) if prop == "P1365" else (i, j))
        for a, b in after:                             # the new club counts the old one's years as its own; as a club of its own it began when the other ended
            if life[a][1] < 9999 and life[b][0] <= life[a][1] and life[b][1] > life[a][1]:
                life[b][0] = life[a][1]
        for g in by_name.values():
            for a in g if len(g) > 1 else ():
                for b in g:
                    if a != b and (life[a][0] < life[b][0] and life[b][0] >= life[a][1] - 1 or life[a][0] == life[b][0] and life[a][1] < life[b][1]):       # or both claim the same first year
                        after.add((a, b))
                        life[b][0] = max(life[b][0], life[a][1])
        group = {}
        for a, b in after:
            g = group.get(a, {a}) | group.get(b, {b})
            for i in g:
                group[i] = g
        self.line = {i: {j: tuple(life[j]) for j in g} for i, g in group.items()}
        self.lineage = {}
        known = lambda i: (-int(wd.one(i, "sitelinks") or 0), i)
        for g in {id(g): g for g in group.values()}.values():
            chain = []
            for i in sorted(g, key=known):             # two clubs that exist side by side (UD and SD Logroñés) can't both be the old one's heir
                if all(life[i][1] <= life[j][0] + 1 or life[i][0] >= life[j][1] - 1 for j in chain):
                    chain.append(i)
            self.lineage.update({i: chain[0] for i in chain if len(chain) > 1})
        self.log(f"clubs that share their name with an earlier or later club: {len(self.line):,}, in {len(set(self.lineage.values())):,} lines")

    def in_time(self, tid, start, end=None):
        """The club of that name which existed in these years: [[Cesena FC]] from 2005 to 2007 can only mean the old AC Cesena."""
        if not start or not tid:
            return tid
        end = max(end or start, start)
        if tid in self.heirs:
            b, first, last = self.heirs[tid]
            if first - 1 <= start and end <= last + 1 and self.cannot_be(tid, start, end) and self.alive(b, start, end):
                return b
        line = self.line.get(tid)
        if not line:
            return tid
        fits = [i for i, (a, b) in line.items() if a <= end and b >= start]
        if tid in fits or not fits:
            return tid
        if len(fits) > 1:
            fits = [i for i in fits if line[i][0] <= start <= line[i][1]]
        return fits[0] if len(fits) == 1 else tid

    def find_parents(self):
        """Second teams and youth teams belong to a club: by Wikidata's 'parent club', else by name."""
        wd, by_name, anywhere = self.wd, {}, defaultdict(set)
        langs = lambda t: int(wd.one(t["id"], "sitelinks") or 0)
        for t in self.teams.values():
            t["known"] = 0 if t["title"] in ROBOT_PAGES else langs(t)            # Wikipedia pages in how many languages
        ranked = sorted(self.teams.values(), key=lambda t: (-langs(t), t["id"]))
        for t in ranked:
            if t["kind"] == "club":
                for nm in (base_title(t["title"]) if t["title"] else None, t["page"]["name"] if t["page"] else t.get("label")):
                    if nm:
                        by_name.setdefault((" ".join(sports_words(nm)), t["country"]), t["id"])
                        anywhere[" ".join(sports_words(nm))].add(t["id"])
        self.sides = defaultdict(list)                 # club -> its second teams, best known first
        for t in ranked:                               # "FC Spartak-2 Moscow": only the club above it tells what the 2 means
            if t["kind"] == "club" and re.search(r"[\s-](?:2|II|III|B)\b", (base_title(t["title"]) if t["title"] else "") + " " + (t.get("label") or "")) and any(x != t["id"] and x in self.teams and self.teams[x]["kind"] == "club" for x in wd.items(t["id"], "P749") + wd.items(t["id"], "P361")):
                t["kind"] = "reserve"
        for t in ranked:
            if t["kind"] not in ("reserve", "youth"):
                continue
            own = base_title(t["title"]) if t["title"] else t.get("label") or ""
            parent = next((x for prop in ("P749", "P361", "P831") for x in wd.items(t["id"], prop) if x in self.teams and self.teams[x]["kind"] == "club"), None)
            if not parent and t["title"] in PARENT and self.titles.id_of(PARENT[t["title"]]) in self.teams:
                parent = self.titles.id_of(PARENT[t["title"]])
            if not parent:
                stem = re.sub(r"(?i)-[23](?!\d)|\s+(?:II|III|B|C|2|U-?\d\d|(?:reserves?|under-\d\ds?|B team|II|development squad|junior squads)(?: and .*)?|(?:football |soccer |youth )?academy|castilla|cantera|(?:youth|junior)(?: academy| sector| team| school)?|youth and (?:academy|reserves)|development|atl[eè]tic|next gen|futuro|primavera|juvenil(?: [a-c])?)$|^jong\s+", "", own)
                tagged = stem != own or own != (t["title"] or own)         # "Real Madrid CF (youth)" is Real Madrid's
                words = " ".join(sports_words(stem))
                parent = by_name.get((words, t["country"])) if tagged else None
                if tagged and not parent and (not t["country"] or UK in wd.items(t["id"], "P17")):        # Swansea City's boys play in England
                    could = sorted((self.teams[x] for x in anywhere.get(words, ()) if UK not in wd.items(t["id"], "P17") or self.teams[x]["country"] in BRITISH), key=lambda c: -langs(c))
                    if len(could) == 1 or could and langs(could[0]) >= max(20, 2 * langs(could[1])):
                        parent = could[0]["id"]
            if not parent and t["page"]:               # "Betis Deportivo is the reserve team of Real Betis"
                parent = next((p for words in self.said_parent(t["page"].get("lead") or "") if (p := by_name.get((words, t["country"])) or min(anywhere.get(words, ()), default=None) if len(anywhere.get(words, ())) == 1 or (words, t["country"]) in by_name else None) and p != t["id"]), None)
            if parent:
                t["parent"], t["country"] = parent, self.teams[parent]["country"] or t["country"]
                if t["kind"] == "reserve":
                    self.sides[parent].append(t["id"])

    @staticmethod
    def said_parent(lead):
        """The names a second team's first lines can give for its club, longest first: "the reserve team of Spanish club Real Betis" -> "real betis", …"""
        m = re.search(r"(?i)\b(?:reserves?|second|farm|youth|development(?:al)?|academy|affiliated?|under-?\d\ds?|B)(?:[ -](?:team|side|squad|club|academy|system|affiliate))*s? (?:of|for|to) (?:the )?", lead[:400])
        if not m:
            return
        words = re.split(r"[,;:()\[\]\n]|\. |\.$| (?:and|which|that|who|based|playing|in|from|since|for|by|with|competing|currently)\b", lead[m.end():m.end() + 90])[0].split()
        for a in range(min(len(words), 6)):
            if words[a][:1].isupper() or words[a][:1].isdigit():
                for b in range(len(words), max(a, len(words) - 3), -1):
                    nm = " ".join(sports_words(" ".join(words[a:b])))
                    if nm and (b == len(words) or " " in nm) and nm not in ("soccer", "football"):
                        yield nm

    def side_of(self, club, words):
        """The second team (or academy) of a club: its own record when there is one, else a steady number made from the club's."""
        third, young = bool(_THIRD.search(words)), bool(_YOUNG.search(words))
        if not young:
            own = [x for x in self.sides.get(club, ()) if bool(_THIRD.search(base_title(self.teams[x]["title"] or self.teams[x].get("label") or ""))) == third]
            if own:
                return own[0]
        kind, t = "youth" if young else "reserve", self.teams[club]
        sid = name_id(f"{club} {kind} {3 if third else 2}")
        if sid not in self.teams:
            base = re.sub(r"^(?:A\.?F\.?C\.?|F\.?C\.?)\s+|\s+(?:A\.?F\.?C\.?|F\.?C\.?|S\.?C\.?)$", "", base_title(t["title"]) if t["title"] else t.get("label") or "?")
            self.teams[sid] = {"id": sid, "title": None, "kind": kind, "country": t["country"], "page": None, "box": "name", "label": base + (" youth" if young else " C" if third else " B"), "match_names": set(), "parent": club}
            self.new_teams.append(self.teams[sid])
        return sid

    def is_side(self, words, tid):
        """Do these words mean the second team of a club? In Argentina the letter in brackets is the town: Central Córdoba (R) play in Rosario. And Croydon Amateurs were Croydon FC."""
        m, t = SIDE.search(words or ""), self.teams[tid]
        if not m or fold(words) in t["match_names"] or SIDE.search(self.name_of(tid) or ""):       # "Willem II" is the club itself
            return False
        land = (self.countries.row.get(t["country"]) or {}).get("name")
        return not (land == "Argentina" and re.fullmatch(r"\s\(\w\)", m[0]) or land in _BRITAIN and m[0].lower() == "amateurs")

    def link_id(self, title, name, note=None):
        """The team behind a link in a career table, minding what the reader sees: [[FC Metz|Metz B]] is the second team. The note "(amateurs)" isn't: Ukrainian pages
        say so when the club itself played in the amateur championship."""
        tid = self.team_id(title)
        if tid and self.teams[tid]["kind"] == "club":
            for words in (name, re.sub(r"(?i)\bamateurs\b", "", note or "")):
                if self.is_side(words, tid):
                    return self.side_of(tid, words)
        elif tid and name and self.teams[tid]["kind"] == "national":        # [[Netherlands national football team|Netherlands U17]]
            nation, side = self.nation_side(name)
            if not side and (m := _NATION_SIDE.fullmatch(name.strip())) and not m.group("c"):       # just "U-17"
                nation, side = self.teams[tid]["country"], self.nation_side(f"{self.countries.row[self.teams[tid]['country']]['name']} {name.strip()}")[1]
            if side:
                return self.nation_sides.get((nation, side)) or self.small_team(f"{self.countries.row[nation]['name']} {'U' if side.isdigit() else ''}{side}")
        return tid

    def name_of(self, tid):
        t = self.teams[tid]
        return base_title(t["title"]) if t["title"] else t.get("label")

    def match_names(self, title, name, wd, tid):
        """All names of a team. Not those of its second team, which Wikidata gives for a few clubs as well: "TSG Hoffenheim II" next to "TSG Hoffenheim"."""
        own = [name or "", *([base_title(title)] if title else ()), *((wd.f[tid].get("label", []) + wd.f[tid].get("alias", [])) if tid in wd.f else ())]
        out = {fold(n) for n in own}
        if not any(SIDE.search(n) for n in own[: 1 + bool(title)]):
            out -= {fold(n) for n in own if SIDE.search(n) and fold(re.sub(r"\s+", " ", SIDE.sub(" ", n)).strip()) in out}
        return {n for n in out if n}

    def team_id(self, title):
        """The team a link leads to, or None when it leads to a town, a person or nothing."""
        if not title:
            return None
        if title in self._cache:
            return self._cache[title]
        tid = self.titles.id_of(title)
        if tid not in self.teams and tid not in self.same:
            tid = self.by_title.get(self.titles.final(title))
        tid = self.same.get(tid, tid)
        tid = self.apart.get((tid, fold(base_title(title))), tid)
        if tid not in self.teams:
            tid = None
        self._cache[title] = tid
        return tid

    def nation_side(self, name):
        """'Ukraine-21' -> (Ukraine, '21'); 'Brazil Olympic' -> (Brazil, 'olympic'); anything else -> (None, None)."""
        m = _NATION_SIDE.search(name or "")
        nation = self.countries.by_name.get(fold(name[: m.start()])) if m else None
        if not nation:
            return None, None
        if m.group("c"):                               # "Italy (Olympic)", "France (unofficial)"
            m = _NATION_SIDE.search("x " + m.group("c"))
            if not m or m.group("c"):
                return nation, None
        return nation, m.group("age") or {"b": "b", "a'": "b"}.get(m.group("w").lower(), m.group("w").lower().rstrip("s"))

    def small_team(self, name, title=None):
        """A club without a page: gets a steady number made from its name."""
        name = tidy(name) or "?"
        nation, side = self.nation_side(name)
        if side:                                       # "Russia U-15" and "Russia U15", "Macedonia U18" and "North Macedonia U18"
            title, name = None, f"{self.countries.row[nation]['name']} {'U' + side if side.isdigit() else side.upper() if len(side) == 1 else side.capitalize()}"
        tid = name_id(title or name)
        if tid not in self.teams:
            k = team_kind(name, name, "national" if re.search(r"(?i)\bU-?\d\d$|national", name) else "club", [], [])
            nation = nation or self.countries.by_name.get(fold(re.sub(r"(?i)\s*national.*$", "", name)))
            if side:
                k = "national youth"
            elif k == "national" or nation or _NO_CLUB.search(name):
                k = "representative"
            elif k == "club" and not re.search(r"(?i)\b(?:a?\.?f\.?c|s\.?c|c\.?f)\b", name):          # "Kunimi High School" and "Meiji University" are no clubs; "Loughborough University F.C." may be
                k = "youth" if _SCHOOL.search(name) else "college" if _UNIVERSITY.search(name) else k
            self.teams[tid] = {"id": tid, "title": None, "kind": k, "country": nation, "page": None, "box": "name", "label": name, "match_names": {fold(name)}}
            self.new_teams.append(self.teams[tid])
        return tid

    # ---------------------------------------------------------------- what a club name means for one person
    def surroundings(self, p, wd, tm, nations):
        """The countries and teams that are certain for this person. An unlinked "Everton" on a Chilean's page isn't the English club."""
        near, known, listed = set(nations), set(), set()
        for part in ("senior", "national", "youth", "college", "managed"):
            for s in (p or {}).get(part, []):
                t = self.link_id(s["team"], s["name"])
                if t:
                    near.add(self.teams[t]["country"])
        for r in (wd["P54"] + wd["P6087"]) if wd else ():
            listed.add(self.same.get(r[0], r[0]))
        for r in (tm["seasons"] + tm["squads"]) if tm else ():
            known.add(self.tm_club(r["club_id"], int(r["season"])))
        if p:
            for c in p.get("cats", []):
                known.add(self.cat_team.get(c) or self.cat_managed.get(c))
            known.update(t for t, _ in self.listed.get(p["title"], ()))
            known.update(t for t, _ in self.managed_lists.get(p["title"], ()))
        known &= self.teams.keys()
        near.update(self.teams[t]["country"] for t in known)
        near.discard(None)
        if near & BRITISH:
            near |= BRITISH
        # Wikidata's list was partly filled by matching names, so a club in a country nothing else points to proves nothing: Serbians of FK Sopot are listed at Poland's KP Sopot
        known |= {t for t in listed & self.teams.keys() if not near or self.teams[t]["country"] in near}
        return near, known

    def lifetime(self, tid):
        """(first year, last year) of a team, as far as anybody says."""
        if tid not in self._life:
            t, wd = self.teams[tid], self.wd
            p = t["page"] or {}
            self._life[tid] = tuple(int(d[:4]) if d else None for d in (p.get("founded") or iso_date(wd.one(tid, "P571"))[0], p.get("dissolved") or iso_date(wd.one(tid, "P576"))[0]))
        return self._life[tid]

    def usual(self, key, near, known, strange=False, year=None):
        """What a bare name nearly always means on other players' pages, when that team fits this person's surroundings.
        Dover F.C. closed in 1983, the year Dover Athletic began: the year a spell started tells such names apart."""
        if key not in self.labels.seen:
            return None
        def alive(t):
            first, last = self.lifetime(t)
            return not year or (first or 0) <= year and (last or 9999) > year
        here = [(n, t) for t, n in self.labels.seen[key].items() if t in self.teams and (t in known or not strange and self.teams[t]["country"] in near)]
        if not here:
            return None
        best, live = self.labels.best(key, 0.85, 3), [(n, t) for n, t in here if alive(t)]
        if best not in (t for _, t in here):
            best = None
        gone = lambda t: bool(year and t not in known and not self.alive(t, year, year))      # "Armadale" in 2026 isn't the club that closed in 1935
        if best and (alive(best) or not live):
            return None if gone(best) else best
        n, top = max(live or here)
        top = top if n >= max(2, 0.85 * sum(n for n, _ in live or here)) else best
        return None if top and gone(top) else top

    def at_home(self, words, near, year):
        """The only club in his countries that is called just this: "Büki TK", or "Jošanica" for FK Jošanica. Only for names that hardly anybody links:
        what "Rangers" means is told by the others who were there, and a Londoner's "Rangers" isn't Stafford Rangers. Everybody links a big club,
        so there only its full name will do: "AFC Malmö" and "FC Leverkusen" are small clubs of their own."""
        if self.called is None:
            self.called = defaultdict(set)
            for i, t in self.teams.items():
                if t["kind"] == "club" and t["box"] != "name":
                    for nm in t["match_names"]:
                        if key := tuple(sports_words(nm)):
                            self.called[key].add((i, frozenset(fold(nm).split())))
        if sum(self.labels.seen.get(fold(words), {}).values()) > 2:
            return None
        mine = set(fold(words).split())
        can = [(t, other) for t, other in self.called.get(tuple(sports_words(words)), ()) if self.teams[t]["country"] in near and (mine <= other or other <= mine) and (not year or self.alive(t, year, year))]
        if len({t for t, _ in can}) != 1:
            return None
        t = can[0][0]
        return t if self.own.get(t, (0, None))[0] < 50 or len(mine) > 1 and any(other == mine for _, other in can) else None

    def resolve(self, title, name, local, around, note=None, year=None, national=False, until=None):
        """The team that a line in a career table means. Returns (team id, how we know), or (None, …) for women's football, futsal and the like.
        national: True for a line among his national teams, "maybe" for a coach's line, where a bare "Ghana" is the national team as well."""
        tid, how = self._resolve(title, name, local, around, note, year, national)
        return (self.in_time(tid, year, until) if tid else tid), how

    def _resolve(self, title, name, local, around, note, year, national):
        tid = self.link_id(title, name, note)
        if tid and national is False and self.teams[tid]["kind"] == "national" and name and not self.alike(name, tid):
            title = tid = None                         # [[Soviet Union national football team|L.R. Vicenza]], in the club career of an Italian
        if tid:
            return tid, "link"
        near, known = around
        if name and "[[" in name and not title and (m := re.search(r"\[\[([^\[\]|]+)(?:\|([^\[\]]*))?", name)):       # a link somebody forgot to close
            return self._resolve(m.group(1).strip(), tidy(m.group(2) or m.group(1)), local, around, note, year, national)
        for x in (title, name):
            if x and (WOMEN.search(x) or OTHER_CODE.search(x)):
                return None, "other football"
        words = name or title or ""
        if _NOT_A_TEAM.search(words):
            return None, "not a team"
        if _NO_NAME.search(words):
            return (self.small_team(words + " XI"), "name only") if national is True and re.search(r"(?i)\bleague$", words) else (None, "not a team")
        if title and re.search(r"(?i)unofficial|\bresults\b", title):         # [[Denmark national football team results (unofficial matches)|Denmark]]
            return self.small_team(words + " unofficial"), "name only"
        k = fold(words)
        land = self.countries.by_name.get(k)
        if national and land and (not title or fold(base_title(title)) in self.countries.by_name) and land in self.country_team:       # "Ghana", or a link to the country itself
            return self.country_team[land], "usual meaning"
        if k in local:                                 # linked elsewhere on the same page, or named in Wikidata's list for him
            return local[k], "same page"
        nation, side = self.nation_side(words)
        if side:
            t = self.nation_sides.get((nation, side))
            return (t, "usual meaning") if t else (self.small_team(words), "name only")
        own = fold(re.sub(r"\s*\([^()]*\)\s*$", "", title)) if title else k
        strange = bool(title and re.search(r"\([^()]*\)\s*$", title))        # [[Everton (Chile)]] without a page: not the club everybody knows
        for key in dict.fromkeys((k, own)):
            if t := self.usual(key, near, known, strange, year):
                return t, "usual meaning"
        if national is not True and not strange and (t := self.at_home(words, near, year) or title and self.at_home(title, near, year)):
            return t, "same name"
        if SIDE.search(words):                         # "Shakhtar-2 Donetsk", "Everton reserves": the second team of a club we know
            club = fold(re.sub(r"\s+", " ", SIDE.sub(" ", words)).strip(" -()"))
            t = local.get(club) or self.usual(club, near, known, year=year)
            if t and self.teams[t]["kind"] == "club" and self.teams[t]["box"] != "name":
                if self.is_side(words, t):
                    return self.side_of(t, words), "second team"
                m = re.search(r"\((\w)\)$", words)
                if m and any(w.startswith(m[1].lower()) for w in fold(self.name_of(t)).split()):
                    return t, "usual meaning"              # Talleres (C) are the ones of Córdoba
        if land:                                       # "Bulgaria, 1992–93" among his clubs: he played there, nobody says where
            return None, "only a country"
        return self.small_team(words, title), "name only"

    # ---------------------------------------------------------------- learning from the crowd
    def split_up(self):
        """[[PKNS F.C.]] leads to the page of Selangor, but the two stood in the table of one league for nine years. Such a link means the other club of its country that bears
        its name, when Wikidata has one. self.apart: (club, name in the link) -> that other club."""
        met, called = defaultdict(set), defaultdict(set)
        for i, t in self.teams.items():
            for nm in t["match_names"] if t["kind"] == "club" else ():
                called[nm].add(i)
        for r in self.facts["competition"]:
            for t in r.get("standings") or ():
                here = defaultdict(dict)
                for title, name, *_ in t["clubs"]:
                    if title and (i := self.team_id(title)) and self.teams[i]["kind"] == "club" and not self.is_side(name, i):
                        here[i].setdefault(title, fold(name))
                for i, links in here.items():
                    for title in links if len(set(links.values())) > 1 else ():
                        if self.titles.final(title) != title:
                            met[i, fold(base_title(title))].add(r["title"])
        for (i, nm), pages in met.items():
            other = [x for x in called[nm] if x != i and self.teams[x]["country"] == self.teams[i]["country"]] if len(pages) > 1 and nm not in self.teams[i]["match_names"] else []
            if len(other) == 1:
                self.apart[i, nm] = other[0]
        self._cache.clear()
        self.log(f"old names that lead to another club of the same league: {len(self.apart):,}")

    def align(self):
        """[[Fimleikafélag Hafnarfjarðar|FH]] leads to a sports club, not to its football team. For players with such a link, the one team in Wikidata's list
        that began in the same year and isn't linked elsewhere on the page is the team meant; when players agree, the page stands for that team."""
        spells = defaultdict(list)
        for i, t, y in self.player_spells():
            t = self.same.get(t, t)
            if t in self.teams and y:
                spells[i].append((t, y))
        votes, words, bare, far = defaultdict(Counter), defaultdict(Counter), Counter(), Counter()
        for (title, sen, *_), when in zip(self.people, self.first_years):
            ids = [self.link_id(t, nm) for t, nm in sen]
            mine = spells.get(self.titles.id_of(title), ()) if not all(ids) or any(t and self.titles.id_of(t) is None for t, _ in sen) else ()
            for (t, nm), tid, (y, _) in zip(sen, ids, when):
                if t and (tid is None or self.titles.id_of(t) is None):
                    page = self.titles.final(t)
                    words[page][fold(nm)] += 1
                    free = {x for x, z in mine if z == y and (x not in ids or x == tid)}
                    if y and len(free) == 1:
                        x = next(iter(free))
                        votes[page][x] += 1
                        lands = {self.teams[i]["country"] for i in ids if i and i != x} - {None}
                        far[(page, x)] += bool(lands) and self.teams[x]["country"] not in lands
                elif tid is None and y and mine:
                    free = {x for x, z in mine if z == y and x not in ids}
                    if len(free) == 1 and self.alike(nm, x := next(iter(free))) and self.teams[x]["country"] in {self.teams[i]["country"] for i in ids if i}:
                        self.labels.add(fold(nm), [x])
                        bare[fold(nm)] += 1
        won = Counter()
        for page, c in votes.items():
            (x, n), total = c.most_common(1)[0], sum(c.values())
            old = self.by_title.get(page)
            if WOMEN.search(page) or OTHER_CODE.search(page) or re.search(r"(?i)^list of|unofficial|\bresults\b|\bseason\b|\bolympics\b", page) or n < 0.75 * total or x == old:
                continue
            if page in self.contests or SIDE.search(page) and self.teams[x]["kind"] == "club":                            # [[Premier Soccer League|Real Rovers]]
                continue
            if far[(page, x)] > 0.5 * n and not (n < 3 and self.alike(page, x, exact=True)) and fold(page) not in self.teams[x]["match_names"] \
                    and self.teams[x]["country"] not in self.wd.items(self.titles.id_of(page), "P17"):        # the Serbians of FK Sopot are listed at KP Sopot in Poland
                continue
            shown = sum(k for w, k in words[page].items() if self.alike(w, x)) / sum(words[page].values())           # [[Soviet Second League|RShVSM Alma-Ata]] says nothing about the league
            if self.alike(page, x, exact=True) or shown >= 0.75 and (n >= 3 or self.alike(page, x)):
                self.by_title[page] = x
                won["pages"] += 1
                if old and old in self.teams and self.teams[old]["page"] is None and self.teams[x]["kind"] == self.teams[old]["kind"] == "club":      # the sports club's own entry says nothing more
                    self.same[old] = x
                    self.teams.pop(old)
                    won["sports clubs"] += 1
        for page, club in LINKS.items():
            if self.titles.id_of(page) is None and (x := self.team_id(club)):
                self.by_title[page] = x
        for t in self.teams.values():
            if t.get("parent") in self.same:
                t["parent"] = self.same[t["parent"]]
        self._cache.clear()
        self.log(f"links understood from what Wikidata lists for the same players: {won['pages']:,} pages, {won['sports clubs']:,} of them whole sports clubs, {sum(bare.values()):,} names without a link")

    def alike(self, name, tid, exact=False):
        """Can a written name stand for this team? "Dover" can stand for Dover Athletic, "Toronto Italia" can't stand for the Toronto Falcons."""
        mine = set(sports_words(name))
        for nm in self.teams[tid]["match_names"] if mine else ():
            its = set(sports_words(nm))
            if mine == its or not exact and its and (mine <= its or its <= mine):
                return True
        return False

    def named(self, name, tid):
        """Is this one of the team's names, word for word? (apart from "FC" and "football club")"""
        mine, names = list(sports_words(name or "")), self.teams[tid]["match_names"]
        return any(list(sports_words(nm)) == mine for nm in names) if mine else fold(name or "") in names

    def learn(self):
        """What a bare club name and a category nearly always mean, from everyone's linked careers."""
        cats, mcats, shown = Majority(), Majority(), defaultdict(Counter)
        self.contests = {f["title"] for f in self.facts["competition"]}
        for t in ITSELF:
            if x := self.team_id(t):
                self.teams[x]["match_names"].add(fold(t))
        self.split_up()
        self.align()
        for title, sen, cs, man, you in self.people:
            ids = []
            for t, nm in sen:
                tid = self.link_id(t, nm)
                if tid:
                    ids.append(tid)
                    self.labels.add(fold(nm), [tid])
                    shown[tid][nm] += 1
            for c in cs:
                if c.endswith((" players", " international footballers", " footballers")):
                    if ids:
                        cats.add(c, ids)
                else:
                    m = [x for x in (self.link_id(t, nm) for t, nm in man) if x]
                    if m:
                        mcats.add(c, m)
        self.shown = shown
        generic = re.compile(r"(?i)\b(?:league|liga|serie|ligue|premier|division|championship|cup|games|olympics|expatriate|bundesliga|eredivisie|ekstraklasa|allsvenskan|eliteserien|superliga|segunda|primera|division|copa|euro|\d{4}|college|draft|football conference|a-league|usl|mls|soccer players|people|sportspeople|men's footballers|women|rugby|cricket|futsal|beach soccer|gaelic|hurling|hockey|basketball|baseball|softball|volleyball|handball|water polo|lacrosse|netball|american football|canadian football|australian rules|arena football|of football)\b")
        contests = {fold(x) for f in self.facts["competition"] for x in (f["title"], base_title(f["title"]), f.get("name")) if x}
        for c in cats.total:
            base = re.sub(r" (?:players|footballers)$", "", c)
            if fold(base) in contests and not self.team_id(base) or _NOT_PLAYED.search(base):     # "DDR-Oberliga players": half of them played for East Germany, the others didn't
                continue
            nation = re.search(r"(?i)\binternational (?:footballers|soccer players)$", c)
            direct = None if nation else self.link_id(base, base)      # "FC Bayern Munich footballers", "Arsenal F.C. players", "FC St. Pauli II players"
            best = cats.best(c, 0.5, 3)
            if best and not nation and not self.alike(base, best) and not (SIDE.search(base) and self.teams[best]["kind"] in ("reserve", "youth") and self.teams[best].get("parent") and self.alike(SIDE.sub(" ", base), self.teams[best]["parent"])):
                best = None                            # "Kansas City Wizards players" are Sporting's; most of the "Stella Maris players" went on to Shamrock Rovers
            elif best and not nation and SIDE.search(base) and self.teams[best]["kind"] == "club" and fold(base) not in self.teams[best]["match_names"]:
                best = self.side_of(best, base)        # "CSKA-2 Kyiv players"
            if direct and (not best or best == direct or self.teams[direct]["kind"] is not None):
                self.cat_team[c] = direct
            elif best and not generic.search(c[: nation.start()] if nation else c) and (nation or c.endswith(" players") or self.alike(base, best)):       # "Andorran footballers" says nothing about the club most of them had
                self.cat_team[c] = best
        for c in mcats.total:
            base = re.sub(r" (?:managers|head coaches|coaches)$", "", c)
            best = self.team_id(base) or mcats.best(c, 0.6, 3)
            if best and not generic.search(c):
                self.cat_managed[c] = best
        self.log(f"categories understood: {len(self.cat_team):,} for players, {len(self.cat_managed):,} for managers")
        self.eras()

    def eras(self):
        """Links that mean an earlier (or later) club than the page they lead to. The editors who sort players into categories know it: Bragantino's players until 2019 are filed under
        Clube Atlético Bragantino, though their pages link to Red Bull Bragantino; Bali United's page took over the links to Putra Samarinda.
        self.own: club -> (players filed under it, the year before which hardly any of them came); self.heirs: club -> (the other club, first year, last year) for spells it can't mean itself."""
        own, pair, abroad = defaultdict(list), defaultdict(list), defaultdict(list)
        for (_, sen, cs, *_), when in zip(self.people, self.spans):
            filed = {self.cat_team.get(c) for c in cs} - {None}
            mine = [self.link_id(t, nm) for t, nm in sen[:len(when)]] if filed else []
            spare = [x for x in filed - set(mine) if self.teams[x]["kind"] == "club"]
            for a, y in zip(mine, when):
                start, end = divmod(y, 10000)
                if not a or not start or self.teams[a]["kind"] != "club":
                    continue
                if a in filed:
                    own[a].append(start)
                    continue
                can = [b for b in spare if self.teams[b]["country"] == self.teams[a]["country"] and self.alive(b, start, end)]
                if len(can) == 1:
                    pair[a].append((can[0], start, end))
                elif not can and not self.alive(a, start, end):
                    far = [b for b in spare if self.alive(b, start, end) and (self.near(a, b) or self.related(a, b))]
                    if len(far) == 1:
                        abroad[a].append((far[0], start, end))
        self.own = {a: (len(ys), sorted(ys)[len(ys) // 10]) for a, ys in own.items()}
        self.heirs, more, n = {}, [], 0
        for a, seen in abroad.items():                 # Al-Oruba of Qatar closed in 1972; the players of later years are filed under Al-Orouba in Oman
            for b, k in Counter(x[0] for x in seen).most_common(1):
                if k >= 4 and k >= 0.6 * len(seen):
                    self.heirs[a] = (b, min(s for x, s, _ in seen if x == b), max(e for x, _, e in seen if x == b))
        for a, seen in pair.items():
            odd = [x for x in seen if self.cannot_be(a, x[1], x[2])]
            for b, k in Counter(x[0] for x in odd).most_common(1):
                old = self.lifetime(b)[1]
                if k >= 4 and k >= 0.6 * len(odd) and (old or self.related(a, b)):
                    self.heirs[a] = (b, min(s for x, s, _ in odd if x == b), max(e for x, _, e in odd if x == b))
            for b, k in Counter(x[0] for x in seen).most_common(1):          # the same club under a new name, with a page for each time
                if k >= 5 and k >= 0.6 * len(seen) and self.lifetime(b)[1] and self.related(a, b) and (self.lifetime(a)[0] or 0) <= (self.lifetime(b)[0] or 0) and (self.lifetime(a)[1] or 9999) > self.lifetime(b)[1]:
                    more.append((b, a))
        self.find_lines(more)
        self.log(f"clubs whose links mean another club in some years: {len(self.heirs):,}, and {len(more):,} that began anew under one more page")

    def alive(self, tid, start, end):
        first, last = self.lifetime(tid)
        return (first or 0) <= start + 1 and (last or 9999) >= min(end, NOW) - 1

    def related(self, a, b):
        return self.kin(a, b) or self.kin(b, a)

    def cannot_be(self, tid, start, end):
        """These years lie outside the club's life, or long before anybody was filed under it."""
        first, last = self.lifetime(tid)
        n, early = self.own.get(tid, (0, None))
        return bool(first and end < first or last and start > last or n >= 10 and end < early)

    def filed_as(self, tid, start, end, filed, boxed, shown=None):
        """The club of this page's own categories that a link to tid means in these years, if it can't well be tid itself. shown: the name in the box.
        "Ávila" can only be Real Ávila, though he is filed under "Real Madrid players" and both clubs share a word."""
        if not start or tid in filed or self.teams[tid]["kind"] != "club":
            return None
        end = max(end or start, start)
        (first, last), n = self.lifetime(tid), self.own.get(tid, (0, None))[0]
        can = []
        for b in filed - boxed:
            if self.teams[b]["kind"] != "club" or self.teams[b]["country"] != self.teams[tid]["country"] or not self.alive(b, start, end):
                continue
            begun, over = self.lifetime(b)
            if n and first and first <= start + 1 and (not last or end <= last) and self.heirs.get(tid, (None,))[0] != b:
                no = self.cannot_be(tid, start, end)
                if n >= 10 and not no and self.cannot_be(b, start, end):
                    continue                           # the first Mouscron in 2005; nobody is filed under the second one before 2010
                if not self.alike(shown or "", b) and self.alike(shown or "", tid):
                    continue                           # "Ávila"
                if self.named(shown, tid) and not self.named(shown, b) and not (no and over):
                    continue                           # "FC United of Manchester"; but "RWDM Brussels" in 2001 is the RWD Molenbeek that ended in 2002
            if self.related(tid, b) and (self.cannot_be(tid, start, end) or over and ((first or 0) <= (begun or 0) or not n and over <= (last or 9999))):
                can.append(b)
            elif self.heirs.get(tid, (None,))[0] == b and self.cannot_be(tid, start, end):
                can.append(b)
        return can[0] if len(can) == 1 else None

    # ---------------------------------------------------------------- lists, squads, shirt numbers
    def named_team(self, text, national=None):
        """A team from a heading or a list title: 'Arsenal F.C.', 'Spain', 'Group B – Czech Republic'."""
        if not text:
            return None
        tid = self.team_id(text)
        if tid:
            return tid
        t = re.sub(r"(?i)^(?:group \w+\s*[–:-]\s*)|\s*\(.*?\)\s*$|\s+men's$|\s+national (?:football|soccer) team$", "", text).strip()
        cid = self.countries.by_name.get(fold(t))
        if cid and national is not False:
            return self.country_team.get(cid)
        return None if national else self.labels.best(fold(t), 0.85, 3)

    def season_label(self, team, ts):
        """The season a club's current squad belongs to: '2026–27', or '2026' where the league runs in the calendar year."""
        page = (self.teams.get(team) or {}).get("page") or {}
        m = re.search(r"(20\d\d)(?:[–-](\d\d))?", page.get("season_page") or "")
        year, month = int(ts[:4]), int(ts[5:7])
        if m and not m.group(2):
            year = int(m.group(1)) if int(m.group(1)) == year - 1 else year       # the new season hasn't begun
            return str(year), year
        cal = self.calendar.get((self.teams.get(team) or {}).get("country"))
        if cal and not (m and m.group(2)):
            return str(year), year
        y = year if month >= 7 else year - 1
        return f"{y}–{(y + 1) % 100:02d}", y

    def complete_lists(self):
        """self.all_listed: the teams and years for which a list such as "List of Italy international footballers" or "List of Manchester United F.C. players" holds (nearly) everybody who has the category and played."""
        seen = defaultdict(list)
        for (title, sen, cats, *_), when in zip(self.people, self.first_years):
            there = {t for t, _ in self.listed.get(title, ())}
            for t in {self.cat_team.get(c) for c in cats} - {None}:
                if self.teams[t]["kind"] in ("national", "club") and (began := [a for (page, name), (a, apps) in zip(sen, when) if a and apps and self.link_id(page, name) == t]):
                    seen[t].append((min(began), t in there))
        self.all_listed = set()
        for t, rows in seen.items():
            for y in {a for a, _ in rows}:
                near = [x for a, x in rows if abs(a - y) <= 4]
                if len(near) >= 15 and sum(near) >= 0.97 * len(near) and any(x for a, x in rows if abs(a - y) <= 1):       # Kosovo's list begins in 2014 and says nothing about 2010
                    self.all_listed.add((t, y))
        self.first_years = None                        # nothing below needs them
        self.log(f"teams whose lists name everybody who played there, at least for some years: {len({t for t, _ in self.all_listed}):,}")

    def collect_lists(self):
        ti = self.titles
        cal = defaultdict(Counter)
        for r in self.facts["season"]:
            tid = self.team_id(r["club"])
            m = re.match(r"(\d{4})([–-]\d\d)?", r["title"])
            if tid and m and int(m.group(1)) >= 2015:
                cal[self.teams[tid]["country"]][bool(m.group(2))] += 1
        self.calendar = {c: v[False] > v[True] for c, v in cal.items()}
        person = lambda title: ti.final(title) if title and ti.kind.get(ti.final(title)) == "person" else None
        n = Counter()
        self.team_seasons = {}

        def shirts(tid, rows, season, year, src):
            for q in rows:
                who = person(q["title"])
                if who and q["no"] is not None and q["no"] > 0:
                    self.numbers[who].append((tid, season, year, q["no"], src))
                    n[src] += 1

        for r in self.facts["season"]:
            name = re.sub(r"^\d{4}(?:[–-]\d{2,4})?\s+|\s+season$", "", r["title"])
            tid = self.team_id(r["club"]) or self.team_id(SEASONS_OF.get(name, name))
            m = re.match(r"(\d{4})(?:[–-](\d{2,4}))?", r["title"])
            if not tid or not m or self.teams[tid]["kind"] in (None, "other") or WOMEN.search(r["title"]):
                continue
            y = int(m.group(1))
            season = f"{y}–{m.group(2)[-2:]}" if m.group(2) and m.group(2)[-2:] != "00" else f"{y}–{y + 1}" if m.group(2) else str(y)
            tid = self.in_time(tid, y)                 # "1987–88 Clydebank F.C. season" is about the club that folded in 2002
            self.team_seasons[(tid, y)] = (season, r)
            for s in r["squads"]:
                if any(_SQUAD_SKIP.search(h) for h in s["headings"]):
                    continue
                shirts(tid, s["rows"], season, y, "O" if away(s["headings"]) else "L")
        for r in self.facts["club"]:
            tid = ti.id_of(r["title"])
            if tid not in self.teams or self.teams[tid]["kind"] in (None, "other") or r["dissolved"]:
                continue
            season, y = self.season_label(tid, r["ts"])
            for s in r["squads"]:
                h = " / ".join(s["headings"])
                if _SQUAD_SKIP.search(h) or re.search(r"\b(?:19|20)\d\d\b", h) or not re.search(r"(?i)squad|players|roster|team|loan", h):
                    continue
                shirts(tid, s["rows"], season, y, "O" if away(s["headings"]) else "L")
        for r in self.facts["navbox"]:
            if r["kind"] == "club squad":
                tid = self.team_id(re.sub(r"(?i)\s+squad$", "", r["name"])) or self.named_team(r["team_text"], national=False)
                if tid and self.teams[tid]["kind"] in ("club", "reserve"):
                    season, y = self.season_label(tid, r["ts"])
                    if int(r["ts"][:4]) >= SEASON_NOW - 1:
                        shirts(tid, r["rows"], season, y, "L")
            elif r["kind"] == "national squad" and (r["sport"] in (None, "football", "soccer", "association football")):
                comp = r["comp"] or re.sub(r"^.*? squad\s+", "", r["name"])
                comp = ti.final(comp) or comp
                m = re.search(r"\b(19\d\d|20\d\d)\b", comp or "")
                tid = self.team_id(r["team_link"]) or self.named_team(r["country"], national=True)
                if not tid or not m or not _COMP_WORDS.search(comp) or WOMEN.search(r["name"] + (r["comp_text"] or "")) or re.search(r"(?i)under|u-?\d\d", r["name"]):
                    continue
                comp, y = tournament_name(comp), int(m.group(1))
                if "Olympic" in comp and y >= 1992:    # Olympic football has been an under-23 event since 1992
                    tid = self.olympic_team(tid) or tid
                for q in r["rows"]:
                    who = person(q["title"])
                    if who:
                        self.squads[who].append((tid, comp, y, q["no"], None, None))
                        n["tournament boxes"] += 1
        for r in self.facts["squads"]:
            t = r["title"]
            m = re.search(r"\b(19\d\d|20\d\d)\b", t)
            if not m or WOMEN.search(t) or re.search(r"(?i)under-?\s?\d\d|u-?\d\d|youth|toulon|qualif|futsal|beach", t) or not _COMP_WORDS.search(t):
                continue
            comp, y = tournament_name(re.sub(r"\s+squads?(?:\s*\(.*\))?$", "", t)), int(m.group(1))
            for s in r["squads"]:
                h = [x for x in s["headings"] if not re.match(r"(?i)group|squad|statistic|round|final|pool", x)] or s["headings"]
                tid = next((x for x in (self.named_team(x, national=True) for x in reversed(h)) if x), None)
                if not tid or any(re.search(r"(?i)women", x) for x in s["headings"]):
                    continue
                if "Olympic" in comp and y >= 1992:
                    tid = self.olympic_team(tid) or tid
                for q in s["rows"]:
                    who = person(q["title"])
                    if who:
                        self.squads[who].append((tid, comp, y, q["no"] or None, q.get("club_title"), q.get("caps")))
                        n["tournament pages"] += 1
        for r in self.facts["player list"]:
            name = r["team"]
            tid = self.team_id(name) or self.named_team(name)
            if not tid or self.teams[tid]["kind"] is None:
                continue
            people = [(who, q) for q in r["rows"] if (who := person(q["title"]))]
            if self.teams[tid]["kind"] == "club" and CAPS_ONLY.search(r["title"]):       # "List of Yeovil Town F.C. internationals": the figures are caps
                people = [(who, {**q, "apps": None, "goals": None}) for who, q in people]
            for who, q in people:
                self.listed[who].append((tid, q))
                n["club lists"] += 1
            for q in r["rows"]:
                if words := fold(q["name"] or "").split():
                    self.unlinked[tid].add(" ".join(words) if person(q["title"]) else words[-1])       # the whole name where the link leads to somebody: that can be a namesake
                    if not person(q["title"]):
                        self.no_page[tid].append((q["name"], q.get("start")))
            if self.teams[tid]["kind"] == "club":
                self.club_lists.append((r["title"], int((r.get("ts") or "9999")[:4]), tid, people))
            if self.teams[tid]["kind"] == "club" and not CAPS_ONLY.search(r["title"]) or self.teams[tid]["kind"] == "national" and re.search(r"(?i)international footballers|national (?:football|soccer) team players", r["title"]):
                self.strangers += [(people, tid, {**q, "name": name}) for q in r["rows"] if (q["apps"] or 0) > 0 and not person(q["title"]) and (name := person_name(q["name"]))]
        for r in self.facts["caps list"]:
            self.caps_list.update((who, q["caps"]) for q in r["rows"] if (who := person(q["title"])))
        for r in self.facts["scorer list"]:
            for q in r["rows"]:
                if who := person(q["title"]):
                    self.scorer_lists.append((r["title"], who, [(t, g, a) for c, g, a in q["clubs"] if (t := self.team_id(c))]))
        for r in self.facts["club records"]:
            tid = self.team_id(r["team"]) or self.named_team(r["team"])
            if tid and self.teams[tid]["kind"] == "club":
                self.club_tables.append((r["title"], int((r.get("ts") or "9999")[:4]), tid, [[(who, q) for q in t["rows"] if (who := person(q["title"]))] for t in r["tables"]]))
        for r in self.facts["manager list"] + [x for x in self.facts["navbox"] if x["kind"] == "managers"]:
            tid = self.team_id(r["team"]) or self.named_team(r["team"])
            if not tid or self.teams[tid]["kind"] in (None, "other"):
                continue
            cover = self.manager_cover.setdefault(tid, {"who": set(), "from": 9999, "to": 0})
            for q in r["rows"]:
                q = dict(q)
                if "from" in q:
                    q["start"], q["end"] = int(q["from"][:4]), int(q["to"][:4]) if q["to"] else None
                cover["who"].update(x for x in (ti.final(q["title"]), fold(base_title(q["title"] or "")), fold(q.get("name") or "")) if x)
                if q["start"]:
                    cover["from"], cover["to"] = min(cover["from"], q["start"]), max(cover["to"], q["end"] or q["start"])
                who = person(q["title"])
                if not who:
                    if q["start"] and (name := person_name(q.get("name")) or person_name(q["title"])):
                        self.unnamed.append((tid, {**q, "name": name}))
                    continue
                if q["start"]:
                    self.managed_lists[who].append((tid, q))
                    n["manager lists"] += 1
        self.complete_lists()
        for r in self.facts["club"] + self.facts["national"]:
            tid = ti.id_of(r["title"])
            if tid in self.teams:
                now = [ti.id_of(a) for a, _ in r.get("managers", []) + r.get("coach", [])]
                now = {x for x in now if x}
                if now:
                    self.current_manager[tid] = now
        for t, d in self.wd.d.items():
            for target, s, e, how, rank in d.get("P286", []):
                self.head_coach_of[target].append((self.same.get(t, t), s, e))
        self.log("read from lists: " + ", ".join(f"{v:,} {k}" for k, v in n.items()))

    def not_on_list(self, tid, title, shown, start, end):
        """The club keeps a full list of its managers for those years and this person isn't on it."""
        c = self.manager_cover.get(tid)
        if not c or len(c["who"]) < 12 or not start:
            return False
        return c["from"] - 1 <= start and (end or start) <= c["to"] + 1 and not c["who"] & {title, fold(base_title(title or "")), fold(shown or "")}

    def olympic_team(self, tid):
        """Spain -> Spain under-23 / Olympic, when that team has a page."""
        base = re.split(r"(?i)\s+(?:men's )?national", base_title(self.teams[tid]["title"] or ""))[0]
        for t in (f"{base} national under-23 football team", f"{base} Olympic football team", f"{base} men's national under-23 soccer team", f"{base} men's national under-23 football team"):
            x = self.team_id(t)
            if x and self.teams[x]["kind"] == "national youth":
                return x
        return None

    # ---------------------------------------------------------------- Transfermarkt's numbers
    def link_transfermarkt(self, tm, register_teams):
        """Match Transfermarkt's club numbers to ours: by Wikidata, by the id register, then by name and country."""
        by_tm, claims = {}, defaultdict(set)
        for t, f in self.wd.f.items():
            for v in f.get("P7223", []):
                if v.isdigit() and (self.same.get(t, t) in self.teams):
                    claims[int(v)].add(self.same.get(t, t))
        for v, ts in claims.items():                   # two entries, one number: the club with a page, then the better known one
            by_tm[v] = min(ts, key=lambda t: (self.teams[t]["page"] is None, -int(self.wd.one(t, "sitelinks") or 0), t))
        for num, q in register_teams.items():
            q = self.same.get(q, q)
            if q in self.teams:
                by_tm.setdefault(num, q)
        names, missing = dict(tm.execute("SELECT club_id, name FROM clubs")), []
        league = {int(c): lg for c, lg in tm.execute("SELECT club_id, domestic_competition_id FROM clubs") if lg}
        seen = {int(c) for (c,) in tm.execute("SELECT DISTINCT club_id FROM seasons UNION SELECT DISTINCT club_id FROM squads") if c}
        for tid, name in tm.execute("SELECT national_team_id, name FROM national_teams"):
            cid = self.countries.by_name.get(fold(name))
            if cid in self.country_team:
                by_tm[int(tid)] = self.country_team[cid]
        for c in seen:
            t = by_tm.get(c)
            if t is None and c in names:
                t = self.labels.best(fold(names[c]), 0.85, 3)
            if t and self.teams[t]["kind"]:
                self.tm_team[c] = t
                if c in league:
                    self.tm_league[t] = league[c]
            else:
                missing.append(names.get(c, c))
        for c, t in by_tm.items():                     # clubs that only appear in transfers
            if c not in self.tm_team and c not in (75, 123, 515, 2077, 2113) and self.teams[t]["kind"]:       # unknown, retired, no club, banned, career break
                self.tm_team[c] = t
        self.log(f"Transfermarkt clubs matched: {len(self.tm_team):,} of {len(seen):,}; named ones missing: {[m for m in missing if isinstance(m, str)][:15]}")

    def tm_club(self, number, year=None):
        """Our team for a Transfermarkt club number, in the season that began in this year."""
        years = self.tm_year.get(number)
        if years and year:                             # the club of the nearest season that is settled, among those that existed: Belenenses before 2018, B-SAD after it
            near = [years[y] for y in sorted(years, key=lambda y: (abs(y - year), y))]
            lived = [t for t in (*near, self.tm_team[number]) if (self.lifetime(t)[0] or 0) <= year <= (self.lifetime(t)[1] or 9999)]
            return (lived or near)[0]
        t = self.tm_team.get(number)
        return self.in_time(t, year, year + 1) if t and year else t

    def tm_split(self, tm, number_of):
        """Transfermarkt can have one number for a club that folded and the one that took its place, while Wikipedia has a page for each (Beerschot, Kerkyra,
        Belenenses and B-SAD). The pages of the men who played there in a season say which of the two it was. number_of: person id -> his Transfermarkt number."""
        careers = {}
        for (title, sen, *_), when in zip(self.people, self.spans):
            n = number_of.get(self.titles.id_of(title))
            if n and when:
                careers[n] = [(t, y // 10000, y % 10000) for (page, nm), y in zip(sen, when) if y >= 10000 and (t := self.link_id(page, nm)) and self.teams[t]["kind"] == "club"]
        votes, men = defaultdict(Counter), Counter()
        def vote(player, club, year, fits):
            c = int(club) if str(club).isdigit() else None
            here = {t for t, a, b in careers.get(int(player), ()) if fits(a, b)} if c in self.tm_team else None
            if here:
                men[(c, year)] += 1
                votes[(c, year)].update(here)
        for player, club, y in tm.execute("SELECT player_id, club_id, season FROM seasons WHERE apps > 0 UNION SELECT player_id, club_id, season FROM squads"):
            y = int(y)
            vote(player, club, y, lambda a, b: a <= y + 1 and b >= y)
        for player, club, d in tm.execute("SELECT player_id, to_club_id, date FROM transfers WHERE date IS NOT NULL AND date <= ?", (self.today,)):
            y = int(d[:4])
            vote(player, club, y - (int(d[5:7]) < 6), lambda a, b: a == y)
        sure = defaultdict(dict)
        for (c, y), v in votes.items():
            base = self.tm_team[c]
            if self.teams[base]["kind"] != "club":
                continue
            other, n = max(((t, n) for t, n in v.items() if t != base), key=lambda x: (x[1], -x[0]), default=(None, 0))
            if n >= 3 and n >= 0.6 * men[(c, y)] and n > 2 * v[base]:
                sure[c][y] = other
            elif v[base] >= 2 and v[base] > 2 * n:
                sure[c][y] = base
        self.tm_year = {c: ys for c, ys in sure.items() if sum(t != self.tm_team[c] for t in ys.values()) >= 1 and any(self.kin(self.tm_team[c], t) or sum(x == t for x in ys.values()) >= 3 for t in set(ys.values()) if t != self.tm_team[c])}
        for c, ys in self.tm_year.items():
            for t in set(ys.values()):
                if self.tm_team[c] in self.tm_league:
                    self.tm_league.setdefault(t, self.tm_league[self.tm_team[c]])
        self.log(f"Transfermarkt numbers that stand for two clubs: {len(self.tm_year)}: " + "; ".join(sorted(f"{self.name_of(self.tm_team[c])} is {'/'.join(sorted({self.name_of(t) + ' ' + str(min(y for y, x in ys.items() if x == t)) for t in ys.values()}))}" for c, ys in self.tm_year.items()))[:1500])
        self.on_tm = set(self.tm_team.values()) | {t for ys in self.tm_year.values() for t in ys.values()}
        for c, y, lg, n, known, other, other_known in tm.execute("SELECT club_id, season, league_id, league_games, league_known, other_games, other_known FROM club_seasons"):
            t = self.tm_club(int(c), int(y))
            if t and lg and n >= 26 and known == n:
                whole = other_known == other and not (lg == "GB1" and int(y) < 2022)      # the copy has no English League Cup matches before 2022
                self.tm_season[(t, int(y))] = "all" if whole else "league"

    def near(self, a, b):
        """Two spellings of one name: Al-Oruba and Al-Orouba."""
        one, two = (" ".join(sports_words(base_title(self.teams[t]["title"]) if self.teams[t]["title"] else self.teams[t].get("label") or "")) for t in (a, b))
        return one != two and len(one) > 4 and difflib.SequenceMatcher(None, one, two).ratio() >= 0.85

    def kin(self, a, b):
        """Do two teams share a name? The club that folded and its successor nearly always do."""
        return any(self.alike(nm, b) for nm in self.teams[a]["match_names"])


def tournament_name(t):
    """One spelling per tournament: 'Football at the 2008 Summer Olympics – Men's tournament' -> '2008 Summer Olympics'."""
    m = re.search(r"(19\d\d|20\d\d) (Summer Olympics|Asian Games)", t)
    if m:
        return m.group(0)
    t = re.sub(r"(?i)\s+(?:final tournament|finals?|runners-up|champions|third place|fourth place|squads?)\b.*$", "", t) if not re.search(r"League Finals", t) else t
    t = re.sub(r"^UEFA European Championship (\d{4})|^(\d{4}) UEFA European (?:Football )?Championship", lambda m: f"UEFA Euro {m.group(1) or m.group(2)}", t)
    return re.sub(r"\s+", " ", t).strip()
