"""The sources. Each returns plain records; build.py merges and cleans them.

  wd  Wikidata (CC0)                      every "member of sports team" statement, with appearances and years
  wp  English Wikipedia (CC BY-SA)        "<Club> players" / "<Country> men's international footballers" categories
  tm  transfermarkt-datasets (CC0 repo,   appearances (2012 onward) and transfers, joined to Wikidata by Transfermarkt ids
      data scraped from Transfermarkt)
  of  openfootball (public domain)        which clubs played in each top league each season
  fd  football-data.org (free tier)       current squads; only with FOOTBALL_DATA_KEY set, and needs the attribution line
"""
import json, os, re, subprocess, urllib.parse
from net import sparql, val, qid, get_json, fetch
from clean import clean_name, clean_team_label, norm

FOOTBALLER = "Q937857"
FEMALE = "Q6581072"


# ---------- teams ----------
def resolve_teams(teams):
    """Club and national-team items: English Wikipedia title and Transfermarkt team id. National teams resolve to every
    senior men's team item for the country (Wikidata splits some, e.g. West Germany)."""
    out = []
    ids = " ".join("wd:" + c["qid"] for c in teams["clubs"])
    info = {qid(val(b, "t")): b for b in sparql(f"""SELECT ?t ?title ?tm WHERE {{ VALUES ?t {{ {ids} }}
      OPTIONAL {{ ?a schema:about ?t ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?title }}
      OPTIONAL {{ ?t wdt:P7223 ?tm }} }}""")}
    for c in teams["clubs"]:
        b = info.get(c["qid"], {})
        title = val(b, "title")
        out.append({"key": c["qid"], "kind": "club", "name": c["name"], "items": [c["qid"]], "enwiki": title,
                    "category": (title + " players") if title else None, "tm": [val(b, "tm")] if val(b, "tm") else []})
    for n in teams["countries"]:
        rows = sparql(f"""SELECT ?nt ?l ?tm WHERE {{ ?nt wdt:P31 wd:Q135408445 ; wdt:P1532 wd:{n['qid']} .
          OPTIONAL {{ ?nt rdfs:label ?l FILTER(LANG(?l) = "en") }} OPTIONAL {{ ?nt wdt:P7223 ?tm }} }}""")
        keep = [b for b in rows if not re.search(r"under-|U-?\d\d|youth|olympic|amateur| B team|women", val(b, "l") or "", re.I)]
        out.append({"key": n["qid"], "kind": "national", "name": n["name"], "items": sorted({qid(val(b, "nt")) for b in keep}),
                    "category": n["category"], "tm": sorted({val(b, "tm") for b in keep if val(b, "tm")})})
    return out


# ---------- people details (shared) ----------
PERSON_FIELDS = """?p wikibase:sitelinks ?sl .
      OPTIONAL { ?p rdfs:label ?label FILTER(LANG(?label) = "en") }
      OPTIONAL { ?a schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?title }
      OPTIONAL { ?p wdt:P2446 ?tm }  OPTIONAL { ?p wdt:P21 ?g }  OPTIONAL { ?p wdt:P569 ?dob }
      BIND(EXISTS { ?p p:P106/ps:P106 wd:Q937857 } AS ?fb)  BIND(EXISTS { ?p wdt:P31 wd:Q5 } AS ?human)"""


def person_from(b):
    return {"qid": qid(val(b, "p")), "label": val(b, "label"), "enwiki": val(b, "title"), "sitelinks": int(val(b, "sl") or 0),
            "tm": val(b, "tm"), "female": qid(val(b, "g")) == FEMALE, "footballer": val(b, "fb") == "true",
            "dob": (val(b, "dob") or "")[:10] or None, "human": val(b, "human") == "true"}


def people_by_qid(qids):
    out = []
    qids = sorted(set(qids))
    for i in range(0, len(qids), 300):
        ids = " ".join("wd:" + q for q in qids[i:i + 300])
        out += [person_from(b) for b in sparql(f"SELECT * WHERE {{ VALUES ?p {{ {ids} }}\n {PERSON_FIELDS} }}")]
    return out


# ---------- wd: Wikidata memberships ----------
def wikidata_members(team):
    ids = " ".join("wd:" + i for i in team["items"])
    rows = sparql(f"""SELECT ?p ?st ?apps ?goals ?start ?end ?sl ?label ?title ?tm ?g ?dob ?fb ?human WHERE {{
      VALUES ?team {{ {ids} }}
      ?p p:P54 ?st . ?st ps:P54 ?team . FILTER NOT EXISTS {{ ?st wikibase:rank wikibase:DeprecatedRank }}
      OPTIONAL {{ ?st pq:P1350 ?apps }} OPTIONAL {{ ?st pq:P1351 ?goals }} OPTIONAL {{ ?st pq:P580 ?start }} OPTIONAL {{ ?st pq:P582 ?end }}
      {PERSON_FIELDS} }}""")
    people, stmts = [], {}
    for b in rows:
        people.append(person_from(b))
        stmts[val(b, "st")] = {"person": qid(val(b, "p")), "apps": val(b, "apps"), "goals": val(b, "goals"), "start": val(b, "start"), "end": val(b, "end")}
    return people, list(stmts.values())


# ---------- wp: Wikipedia categories ----------
def wikipedia_category(name):
    titles, cont = [], ""
    while True:
        j = get_json("https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&list=categorymembers"
                     f"&cmtitle={urllib.parse.quote('Category:' + name)}&cmnamespace=0&cmlimit=500{cont}")
        if not j:
            break
        titles += [m["title"] for m in j.get("query", {}).get("categorymembers", []) if not m["title"].startswith("List of ")]
        if "continue" not in j:
            break
        cont = "&cmcontinue=" + urllib.parse.quote(j["continue"]["cmcontinue"])
    return titles


def titles_to_people(titles):
    out = []
    titles = sorted(set(titles))
    for i in range(0, len(titles), 250):
        vals = " ".join(json.dumps(t) + "@en" for t in titles[i:i + 250])
        out += [person_from(b) for b in sparql(f"""SELECT * WHERE {{ VALUES ?title {{ {vals} }}
          ?a schema:name ?title ; schema:isPartOf <https://en.wikipedia.org/> ; schema:about ?p .
          {PERSON_FIELDS} }}""")]
    return out


# ---------- tm: transfermarkt-datasets ----------
TM_URL = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/transfermarkt-datasets.duckdb"


def transfermarkt_open(path):
    if not os.path.exists(path):
        subprocess.run(["curl", "-sSL", "--retry", "4", "-o", path, TM_URL], check=True)
    import duckdb
    return duckdb.connect(path, read_only=True)


def transfermarkt_members(con, team_tm_ids):
    """Players who appeared for (or transferred into) any of these Transfermarkt team ids."""
    cols = lambda t: {r[0] for r in con.execute(f"DESCRIBE {t}").fetchall()}
    ids = [int(x) for x in team_tm_ids]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    out = {}
    app_cols = cols("appearances")
    club_col = "player_club_id" if "player_club_id" in app_cols else "club_id"
    for pid, name, n, first in con.execute(f"""SELECT a.player_id, max(a.player_name), count(*), min(a.date) FROM appearances a
                                        WHERE a.{club_col} IN ({marks}) GROUP BY a.player_id""", ids).fetchall():
        out[str(pid)] = {"tm": str(pid), "tm_name": name, "apps": int(n), "first": str(first)[:10] if first else None}
    tcols = cols("transfers")
    if "to_club_id" in tcols:
        for pid, name in con.execute(f"""SELECT t.player_id, max(t.player_name) FROM transfers t
                                         WHERE t.to_club_id IN ({marks}) GROUP BY t.player_id""", ids).fetchall():
            out.setdefault(str(pid), {"tm": str(pid), "tm_name": name, "apps": 0})
    return out


def tm_ids_to_people(tm_ids):
    out = []
    tm_ids = sorted(set(tm_ids))
    for i in range(0, len(tm_ids), 300):
        vals = " ".join(json.dumps(t) for t in tm_ids[i:i + 300])
        out += [person_from(b) for b in sparql(f"""SELECT * WHERE {{ VALUES ?tmv {{ {vals} }} ?p wdt:P2446 ?tmv .
          {PERSON_FIELDS} }}""")]
    return out


# ---------- of: openfootball league seasons ----------
OF_LEAGUES = {"en.1": "Premier League", "es.1": "La Liga", "de.1": "Bundesliga", "it.1": "Serie A", "fr.1": "Ligue 1"}


def openfootball_seasons(first=2010, last=2026):
    rows = []
    for y in range(first, last):
        season = f"{y}-{str(y + 1)[2:]}"
        for code, league in OF_LEAGUES.items():
            raw = fetch(f"https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{code}.json")
            if not raw:
                continue
            d = json.loads(raw)
            matches = d.get("matches") or [m for r in d.get("rounds", []) for m in r.get("matches", [])]
            clubs = sorted({m.get(k) if isinstance(m.get(k), str) else (m.get(k) or {}).get("name") for m in matches for k in ("team1", "team2")} - {None})
            rows += [{"league": league, "season": season, "club": c} for c in clubs]
    return rows


# ---------- fd: football-data.org current squads (optional) ----------
FD_COMPS = ["PL", "PD", "BL1", "SA", "FL1", "DED", "PPL", "ELC", "BSA", "CL"]


def footballdata_squads(key):
    out = []
    for c in FD_COMPS:
        j = get_json(f"https://api.football-data.org/v4/competitions/{c}/teams", headers={"X-Auth-Token": key})
        for t in (j or {}).get("teams", []):
            for p in t.get("squad", []):
                out.append({"team": t.get("name"), "team_short": t.get("shortName"), "name": p.get("name"), "dob": (p.get("dateOfBirth") or "")[:10]})
    return out


# ---------- tm: clubs a star has scored against (club games since about 2012) ----------
def transfermarkt_scored(con, star_tm_id):
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    nat = set()
    if "national_teams" in tables:
        ncols = {r[0] for r in con.execute("DESCRIBE national_teams").fetchall()}
        idc = "national_team_id" if "national_team_id" in ncols else next(iter(ncols))
        nat = {r[0] for r in con.execute(f"SELECT {idc} FROM national_teams").fetchall()}
    rows = con.execute("""SELECT CASE WHEN a.player_club_id = g.home_club_id THEN g.away_club_id ELSE g.home_club_id END AS opp,
                                 CASE WHEN a.player_club_id = g.home_club_id THEN g.away_club_name ELSE g.home_club_name END AS opp_name,
                                 sum(a.goals) FROM appearances a JOIN games g ON g.game_id = a.game_id
                          WHERE a.player_id = ? AND a.goals > 0 GROUP BY 1, 2""", [int(star_tm_id)]).fetchall()
    return [{"tm": str(o), "name": n, "goals": int(gl)} for o, n, gl in rows if o is not None and o not in nat]


def tm_clubs_to_items(tm_ids):
    out = {}
    tm_ids = sorted(set(tm_ids))
    for i in range(0, len(tm_ids), 300):
        vals = " ".join(json.dumps(t) for t in tm_ids[i:i + 300])
        for b in sparql(f"""SELECT ?t ?tmv ?label ?title WHERE {{ VALUES ?tmv {{ {vals} }} ?t wdt:P7223 ?tmv .
              OPTIONAL {{ ?t rdfs:label ?label FILTER(LANG(?label) = "en") }}
              OPTIONAL {{ ?a schema:about ?t ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?title }} }}"""):
            out.setdefault(val(b, "tmv"), (qid(val(b, "t")), val(b, "title") or val(b, "label")))
    return out


# ---------- tm: who played in which top league (Transfermarkt covers about 2012 onward completely) ----------
TM_LEAGUES = {"GB1": "Premier League", "ES1": "La Liga", "IT1": "Serie A", "L1": "Bundesliga", "FR1": "Ligue 1", "NL1": "Eredivisie",
              "PO1": "Primeira Liga", "MLS1": "MLS", "SC1": "Scottish Premiership", "TR1": "Süper Lig", "BE1": "Belgian Pro League"}


def transfermarkt_leagues(con):
    out = {}
    for code, name in TM_LEAGUES.items():
        rows = con.execute("SELECT player_id, count(*), min(date), max(date) FROM appearances WHERE competition_id = ? GROUP BY player_id", [code]).fetchall()
        if rows:
            out[code] = {"name": name, "players": {str(pid): [int(n), str(a)[:4], str(b)[:4]] for pid, n, a, b in rows}}
    return out
