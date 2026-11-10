"""Olímpico reference database: who played for which club and national team, from several sources, cleaned.

    python refdb/build.py --out OUTDIR [--only Q9617,Q30] [--no-tm] [--no-openfootball] [--no-icons]

Writes OUTDIR/refdb.sqlite and OUTDIR/report.md. Set FOOTBALL_DATA_KEY to add football-data.org squads.
Every membership records which sources list it; a membership is "answer-ready" when no cleaning rule flagged it."""
import argparse, collections, json, os, sqlite3, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import sources as S
from clean import Membership, merge_people, clean_name, norm

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="out")
ap.add_argument("--only", default="")
ap.add_argument("--no-tm", action="store_true")
ap.add_argument("--no-openfootball", action="store_true")
ap.add_argument("--no-icons", action="store_true")
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)
log = collections.Counter()
examples = collections.defaultdict(list)
t0 = time.time()


def note(rule, n=1, ex=None):
    log[rule] += n
    if ex is not None and len(examples[rule]) < 8:
        examples[rule].append(ex)


def say(*a):
    print(f"[{time.time() - t0:6.0f}s]", *a, flush=True)


teams_cfg = json.load(open(os.path.join(os.path.dirname(__file__), "teams.json")))
if args.only:
    keep = set(args.only.split(","))
    teams_cfg = {k: ([t for t in v if t["qid"] in keep] if k != "stars" else v) for k, v in teams_cfg.items()}
teams = S.resolve_teams(teams_cfg)
say(f"{len(teams)} teams resolved")

people_raw = []                     # every person record from every source (merged later)
members = {}                        # (person key, team key) -> Membership
def mem(pkey, tkey):
    return members.setdefault((pkey, tkey), Membership(pkey, tkey))


# ---------- 1. Wikidata ----------
for t in teams:
    ppl, stmts = S.wikidata_members(t)
    people_raw += ppl
    seen = set()
    for s in stmts:
        k = (s["person"], s.get("apps"), s.get("goals"), s.get("start"), s.get("end"))
        if k in seen:
            note("duplicate Wikidata statements merged", ex=s["person"]); continue
        seen.add(k)
        mem(s["person"], t["key"]).add("wd", s["apps"], s["start"], s["end"], s.get("goals"))
    say(f"wd {t['name']}: {len({s['person'] for s in stmts})} people")

# ---------- 2. Wikipedia categories ----------
for t in teams:
    if not t["category"]:
        note("team without a Wikipedia category", ex=t["name"]); continue
    titles = S.wikipedia_category(t["category"])
    if not titles and t["category"].endswith(" players"):      # some clubs use "… footballers" (FC Bayern Munich footballers)
        alt = t["category"][:-len(" players")] + " footballers"
        titles = S.wikipedia_category(alt)
        if titles:
            t["category"] = alt
    if not titles:
        note("Wikipedia category empty or missing", ex=t["category"])
    ppl = S.titles_to_people(titles)
    people_raw += ppl
    found = {p["enwiki"] for p in ppl}
    for title in titles:
        if title not in found:
            note("Wikipedia name with no Wikidata item (dropped: no id)", ex=title)
    for p in ppl:
        mem(p["qid"], t["key"]).add("wp")
    say(f"wp {t['name']}: {len(titles)} in category, {len({p['qid'] for p in ppl})} matched")

# ---------- 3. transfermarkt-datasets ----------
scored, leagues = {}, {}
if not args.no_tm:
    try:
        con = S.transfermarkt_open(os.path.join(args.out, "..", "tm.duckdb"))
        tm_by_team = {t["key"]: S.transfermarkt_members(con, t["tm"]) for t in teams}
        all_tm = sorted({x for d in tm_by_team.values() for x in d})
        linked = {p["tm"]: p for p in S.tm_ids_to_people(all_tm)}
        people_raw += list(linked.values())
        name_index = collections.defaultdict(set)      # (team, normalised name) -> person keys, for the name fallback
        label_of = {}
        for p in people_raw:
            if p.get("qid"):
                label_of.setdefault(p["qid"], set()).update(norm(x) for x in (p.get("label"), (p.get("enwiki") or "").split(" (")[0]) if x)
        for (pk, tk) in members:
            for n in label_of.get(pk, ()):
                name_index[(tk, n)].add(pk)
        for t in teams:
            if not t["tm"]:
                note("team without a Transfermarkt id on Wikidata", ex=t["name"])
            for tmid, r in tm_by_team[t["key"]].items():
                p = linked.get(tmid)
                if p:
                    key = p["qid"]
                else:   # no Transfermarkt id on Wikidata: try an exact name match among people already at this team
                    hits = list(name_index.get((t["key"], norm(r["tm_name"])), ()))
                    if len(hits) == 1:
                        key = hits[0]; note("Transfermarkt player linked by name", ex=r["tm_name"])
                    else:
                        key = "tm:" + tmid; note("Transfermarkt player with no Wikidata match (kept, one source)", ex=r["tm_name"])
                        people_raw.append({"tm": tmid, "label": r["tm_name"], "footballer": True})
                mem(key, t["key"]).add("tm", r["apps"], start=r.get("first"))
            say(f"tm {t['name']}: {len(tm_by_team[t['key']])} players")
        # clubs each star has scored against (Transfermarkt's club games, about 2012 onward)
        stars = S.titles_to_people(teams_cfg.get("stars", []))
        scored = {}
        for p in {p["qid"]: p for p in stars if p.get("tm")}.values():
            rows = S.transfermarkt_scored(con, p["tm"])
            items = S.tm_clubs_to_items([r["tm"] for r in rows])
            scored[p["enwiki"]] = [[items.get(r["tm"], (None, None))[0], items.get(r["tm"], (None, r["name"]))[1] or r["name"], r["goals"]] for r in rows]
            unmatched = [r["name"] for r in rows if r["tm"] not in items]
            if unmatched:
                note("opponent club with no Wikidata match (dropped from scored-against)", len(unmatched), ex=f"{p['enwiki']}: {unmatched[0]}")
            say(f"tm scored: {p['enwiki']} vs {len(rows)} clubs")
        # top-league participation since about 2012 (for "played in both X and Y" prompts), keyed by Wikidata id
        raw = S.transfermarkt_leagues(con)
        ids = sorted({t for v in raw.values() for t in v["players"]})
        tm2q = {p["tm"]: p["qid"] for p in S.tm_ids_to_people(ids)}
        for code, v in raw.items():
            leagues[code] = {"name": v["name"], "players": {tm2q[t]: x for t, x in v["players"].items() if t in tm2q}}
            note(f"league players without a Wikidata id ({v['name']}, dropped)", len(v["players"]) - len(leagues[code]["players"]))
        say("tm leagues: " + ", ".join(f"{v['name']} {len(v['players'])}" for v in leagues.values()))
    except Exception as e:
        note("Transfermarkt source failed", ex=str(e)[:200]); say("tm failed:", e)

# ---------- 4. football-data.org (optional) ----------
fd_key = os.environ.get("FOOTBALL_DATA_KEY")
if fd_key:
    squads = S.footballdata_squads(fd_key)
    by_team = {norm(t["name"]): t for t in teams if t["kind"] == "club"}
    info = {}
    for p in people_raw:
        if p.get("qid") and p.get("dob"):
            info[p["qid"]] = (p["dob"], norm(p.get("label") or "").split()[-1:])
    for s in squads:
        t = next((v for k, v in by_team.items() if k and (k in norm(s["team"]) or k == norm(s.get("team_short")))), None)
        if not t:
            continue
        hits = [pk for (pk, tk) in members if tk == t["key"] and info.get(pk) == (s["dob"], norm(s["name"]).split()[-1:])]
        if hits:
            members[(hits[0], t["key"])].add("fd")
        else:
            note("football-data.org squad player not matched", ex=f"{s['name']} ({s['team']})")
    say(f"fd: {len(squads)} squad players read")
else:
    note("football-data.org skipped (no FOOTBALL_DATA_KEY)")

# ---------- 5. clean ----------
people, conflicts = merge_people(people_raw)
for tmid, a, b in conflicts:
    note("Transfermarkt id on two Wikidata items (conflict, kept apart)", ex=f"{tmid}: {a} / {b}")
note("person records merged (same person seen in several sources)", len(people_raw) - len(people))
drop = set()
for key, p in people.items():
    p["name"] = clean_name(p.get("label"), p.get("enwiki"), p.get("tm_name"))
    if not p["name"]:
        drop.add(key); note("no usable name (null, dropped)", ex=key)
    elif p.get("qid") and p.get("human") is False and not p.get("footballer") and not p.get("tm"):
        drop.add(key); note("not a person (list or group article, dropped)", ex=p["name"])
    elif p.get("female"):
        drop.add(key); note("women's player on a men's team list (dropped)", ex=p["name"])
# Transfermarkt covers official first-team games since about 2012. For clubs it covers well, a player born 1993 or later
# whom it knows but never saw play for the club was almost certainly academy-only (Wikipedia's club categories include them).
tm_cover = collections.Counter(tk for (pk, tk), m in members.items() if m.apps.get("tm"))
teamkind = {t["key"]: t["kind"] for t in teams}
for (pk, tk), m in list(members.items()):
    p = people.get(pk)
    if p and teamkind.get(tk) == "club" and tm_cover[tk] >= 100 and p.get("tm") and (p.get("dob") or "0")[:4] >= "1993" and not m.apps.get("tm") and not m.apps.get("wd"):   # Wikidata counting games overrides (cup-only players)
        m.youth = True
for (pk, tk), m in list(members.items()):
    p = people.get(pk)
    if not p or pk in drop:
        del members[(pk, tk)]; continue
    if not p.get("footballer") and m.src == {"wd"}:
        note("not a footballer on Wikidata, one source (dropped)", ex=p["name"]); del members[(pk, tk)]; continue
    for f in m.check():
        note(f"flagged: {f}", ex=f"{p['name']} @ {tk}")

# ---------- 6. openfootball ----------
league_rows = [] if args.no_openfootball else S.openfootball_seasons()
seen_ls, ls_rows = set(), []
for r in league_rows:
    k = (r["league"], r["season"], norm(r["club"]))
    if k in seen_ls:
        note("duplicate league-season club merged"); continue
    seen_ls.add(k); ls_rows.append(r)
say(f"of: {len(ls_rows)} league-season clubs")

# ---------- 6b. Icon cards per edition (fifauteam.com; see icons.py) ----------
icons_out = {}
if not args.no_icons:
    try:
        import icons as I
        from net import fetch, get_json
        found, misses, _ = I.build(fetch, get_json, norm, log=say)
        icons_out = {q: [e["title"], e["editions"]] for q, e in found.items()}
        for m in misses:
            note("Icon card not matched to a Wikipedia article (left out)", ex=m)
    except Exception as e:   # a site change shouldn't sink the whole build: the autopilot falls back to its own list
        say(f"icons: skipped ({e!r})")

# ---------- 7. write ----------
db = os.path.join(args.out, "refdb.sqlite")
if os.path.exists(db):
    os.remove(db)
c = sqlite3.connect(db)
c.executescript("""
CREATE TABLE teams(key TEXT PRIMARY KEY, kind TEXT, name TEXT, items TEXT, enwiki TEXT, category TEXT, tm TEXT);
CREATE TABLE people(key TEXT PRIMARY KEY, qid TEXT, name TEXT, enwiki TEXT, sitelinks INT, tm TEXT, dob TEXT);
CREATE TABLE memberships(person TEXT, team TEXT, sources TEXT, n_sources INT, apps_wd INT, apps_tm INT, goals_wd INT, start INT, end INT,
  flags TEXT, answer_ready INT, PRIMARY KEY(person, team));
CREATE TABLE league_seasons(league TEXT, season TEXT, club TEXT);
CREATE TABLE clean_log(rule TEXT, n INT, examples TEXT);
CREATE VIEW answers AS SELECT m.team, p.name, p.qid, p.enwiki, p.sitelinks, m.sources, m.n_sources, m.apps_wd, m.apps_tm
  FROM memberships m JOIN people p ON p.key = m.person WHERE m.answer_ready = 1;
""")
c.executemany("INSERT INTO teams VALUES (?,?,?,?,?,?,?)", [(t["key"], t["kind"], t["name"], ",".join(t["items"]), t.get("enwiki"), t.get("category"), ",".join(t["tm"])) for t in teams])
used = {pk for (pk, _) in members}
c.executemany("INSERT INTO people VALUES (?,?,?,?,?,?,?)", [(k, p.get("qid"), p["name"], p.get("enwiki"), p.get("sitelinks"), p.get("tm"), p.get("dob")) for k, p in people.items() if k in used])
c.executemany("INSERT INTO memberships VALUES (?,?,?,?,?,?,?,?,?,?,?)", [(m.person, m.team, ",".join(sorted(m.src)), m.confidence, m.apps.get("wd"), m.apps.get("tm"), m.goals.get("wd"), m.start, m.end, ",".join(sorted(m.flags)), int(m.answer_ready)) for m in members.values()])
c.executemany("INSERT INTO league_seasons VALUES (?,?,?)", [(r["league"], r["season"], r["club"]) for r in ls_rows])
c.executemany("INSERT INTO clean_log VALUES (?,?,?)", [(k, v, json.dumps(examples[k], ensure_ascii=False)) for k, v in log.most_common()])
c.commit()

# ---------- 8. export for the autopilot (people with a Wikidata id only) ----------
# answers.json: { team: [[qid, name, sources, apps_wd, goals_wd, apps_tm, start, end, answer_ready], ...] }
export = collections.defaultdict(list)
for m in members.values():
    p = people[m.person]
    if p.get("qid"):
        export[m.team].append([p["qid"], p["name"], ",".join(sorted(m.src)), m.apps.get("wd"), m.goals.get("wd"), m.apps.get("tm"), m.start, m.end, int(m.answer_ready)])
dob = {p["qid"]: (p.get("dob") or "")[:4] for p in people.values() if p.get("qid") and p.get("dob")}
json.dump({"built": time.strftime("%Y-%m-%d"), "teams": export, "scored": scored, "leagues": leagues, "born": dob, "icons": icons_out}, open(os.path.join(args.out, "answers.json"), "w"), ensure_ascii=False, separators=(",", ":"))

# ---------- 9. report ----------
L = ["# Olímpico reference database", "", f"Built in {time.time() - t0:.0f}s. {len(teams)} teams, {len(used)} people, {len(members)} memberships.", "",
     "## Per team", "", "| team | answer-ready | 2+ sources | Wikidata only | Wikipedia only | Transfermarkt only | flagged |", "|---|---|---|---|---|---|---|"]
for t in teams:
    ms = [m for m in members.values() if m.team == t["key"]]
    only = lambda s: sum(1 for m in ms if m.src == {s})
    L.append(f"| {t['name']} | {sum(m.answer_ready for m in ms)} | {sum(m.confidence >= 2 for m in ms)} | {only('wd')} | {only('wp')} | {only('tm')} | {sum(not m.answer_ready for m in ms)} |")
L += ["", f"Icon cards: {len(icons_out)} players matched (FIFA 18 to the current EA Sports FC)." if icons_out else "Icon cards: not built this week.", ""]
L += ["", "## Cleaning log", ""]
for k, v in log.most_common():
    L.append(f"- **{k}**: {v}" + (f" — e.g. {', '.join(map(str, examples[k][:5]))}" if examples[k] else ""))
open(os.path.join(args.out, "report.md"), "w").write("\n".join(L) + "\n")
say("done")
print("\n".join(L))
