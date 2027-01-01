"""Step 4: ask Wikidata (CC0) about the same people, teams and grounds. It is the second opinion on every club, date and number.

usage: python get_wikidata.py IDS.txt STORE.sqlite --kind person|team|venue|other [--threads 2]
       python get_wikidata.py CLUBS.txt STORE.sqlite --kind players        who played for these clubs and has no English Wikipedia page
IDS.txt holds one Wikidata number per line (Q615 or 615). Answers are kept in STORE.sqlite, so a stopped run carries on where it was.
"""
import argparse
import csv
import io
import os
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

URL = "https://query.wikidata.org/sparql"
AGENT = os.environ.get("WIKI_USER_AGENT", "football-db-builder/1.0 (python-requests)")

# plain facts: property -> value, fetched as simple triples
SIMPLE = {
    "person": "P21 P106 P413 P27 P1532 P2048 P2446 P2447 P1559 P1477 P552 P641",
    "team": "P31 P17 P571 P576 P749 P361 P2094 P159 P131 P1448 P1813 P1449 P7223 P462 P641 P1532 P155 P156 P1365 P1366 P3441 P1705 P127 P488",
    "venue": "P31 P17 P131 P571 P1619 P576 P3999 P625 P1083 P1448 P2541 P462 P466 P84 P7217 P361 P276 P127 P186 P5816 P1436",
    "other": "P31 P17 P131 P3983 P3441 P298 P1532 P30 P361 P641 P118 P279 P297 P1366 P1365 P576 P571 P2094 P276",
}
# statements that carry dates or numbers: property -> {qualifier: column}
DATED = {
    "person": {"P54": {"P1350": "apps", "P1351": "goals", "P580": "start", "P582": "end", "P1618": "number", "P1642": "how"},
               "P6087": {"P580": "start", "P582": "end", "P39": "how", "P2868": "how2"}},
    "team": {"P115": {"P580": "start", "P582": "end"}, "P286": {"P580": "start", "P582": "end", "P39": "how"}, "P118": {"P580": "start", "P582": "end"}},
    "venue": {}, "other": {},
}
LATIN = ("es", "pt", "pt-br", "fr", "de", "it", "nl", "sv", "nb", "da", "fi", "pl", "cs", "sk", "hu", "ro", "hr", "sl", "tr", "ca", "eu", "gl", "sq", "et", "lt", "lv", "is", "id", "vi")
COLS = ("start", "end", "apps", "goals", "number", "how", "how2")


class Throttle:
    """Shared pause when the service asks us to slow down."""
    until = 0.0
    lock = threading.Lock()


def ask(query, tries=9):
    for i in range(tries):
        wait = Throttle.until - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            r = requests.post(URL, data={"query": query}, headers={"User-Agent": AGENT, "Accept": "text/csv", "Accept-Encoding": "gzip"}, timeout=90)
        except requests.RequestException as e:
            print(f"no answer ({type(e).__name__}), trying again", flush=True)
            time.sleep(4 * (i + 1))
            continue
        if r.status_code == 200 and "java.util.concurrent.TimeoutException" not in r.text[-3000:]:
            return list(csv.reader(io.StringIO(r.content.decode("utf8"))))[1:]
        if r.status_code in (429, 503):
            pause = min(float(r.headers.get("retry-after", 0) or 0) or 8 * (i + 1), 120)
            with Throttle.lock:
                Throttle.until = max(Throttle.until, time.time() + pause)
            print(f"asked to wait {pause:.0f}s ({r.status_code})", flush=True)
        else:
            time.sleep(3 * (i + 1))
    raise RuntimeError("Wikidata did not answer")


q = lambda s: s.rsplit("/", 1)[-1] if s.startswith("http://www.wikidata.org/") else s
IN_ORDER = 'hint:Query hint:optimizer "None" .'              # look things up in the order written: eight times faster for lists of ids


def statements(kind, vals):
    """Clubs, coaching jobs, home grounds … with their dates and numbers, one row per statement."""
    if not DATED[kind]:
        return []
    quals = {k: c for d in DATED[kind].values() for k, c in d.items()}
    props = " ".join(f"p:{p}" for p in DATED[kind])
    parts = " ".join(f"ps:{p}" for p in DATED[kind]) + " " + " ".join(f"pq:{k}" for k in quals) + " wikibase:rank"
    found = {}
    for st, k, v in ask(f"SELECT (STRAFTER(STR(?st), 'statement/') AS ?a) ?q ?v WHERE {{ {IN_ORDER} VALUES ?s {{ {vals} }} VALUES ?pp {{ {props} }} ?s ?pp ?st . VALUES ?q {{ {parts} }} ?st ?q ?v }}"):
        d = found.setdefault(st, {})
        if "/prop/statement/" in k:
            d["prop"], d["target"] = k.rsplit("/", 1)[-1], q(v)
        elif k.endswith("#rank"):
            d["rank"] = v.rsplit("#", 1)[-1].replace("Rank", "").lower()
        else:
            d.setdefault(quals[k.rsplit("/", 1)[-1]], q(v))
    return [(st.split("-")[0].split("$")[0].upper(), d["prop"], d["target"], st, *(d.get(c) for c in COLS), d.get("rank")) for st, d in found.items() if d.get("target")]


def births(vals):
    """Where people were born, in words, and the country that place is in today. Some pages don't say."""
    rows = ask(f'SELECT ?s ?v ?c WHERE {{ {IN_ORDER} VALUES ?s {{ {vals} }} ?s wdt:P19 ?o . ?o rdfs:label ?v FILTER(LANG(?v) = "en") OPTIONAL {{ ?o wdt:P17 ?c }} }}')
    return list(dict.fromkeys(x for a, v, c in rows for x in [(q(a), "birth_place", v), *([(q(a), "birth_country", q(c))] if c else [])]))


def players_of(vals):
    """Men with a match for one of these clubs and no page in the English Wikipedia, so that nobody else would tell us about them (Sedat Balkanlı, 24 games for Galatasaray)."""
    rows = ask(f"""SELECT DISTINCT ?p WHERE {{ {IN_ORDER} VALUES ?club {{ {vals} }} ?st ps:P54 ?club . ?st pq:P1350 ?m . FILTER(?m > 0) ?p p:P54 ?st . ?p wdt:P21 wd:Q6581097 .
        FILTER NOT EXISTS {{ ?a schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> }} }}""")
    return [(q(p), "no page", "1") for p, in rows]


def batch(kind, ids):
    """All facts for a group of ids, halving the group if Wikidata finds it too much."""
    vals = " ".join(f"wd:Q{i}" for i in ids)
    try:
        if kind == "players":
            return [(list(ids), players_of(vals), [])]
        props = " ".join(f"wdt:{p}" for p in SIMPLE[kind].split())
        facts = [(q(a), "sitelinks" if b.endswith("sitelinks") else q(b), q(c)) for a, b, c in ask(f"SELECT ?s ?p ?v WHERE {{ {IN_ORDER} VALUES ?s {{ {vals} }} VALUES ?p {{ {props} wikibase:sitelinks }} ?s ?p ?v }}")]
        for a, b, v, lang in ask(f'SELECT ?s ?p ?v (LANG(?v) AS ?l) WHERE {{ {IN_ORDER} VALUES ?s {{ {vals} }} VALUES ?p {{ rdfs:label skos:altLabel }} ?s ?p ?v FILTER(LANG(?v) IN ("en", "mul")) }}'):
            facts.append((q(a), "alias" if b.endswith("altLabel") else "label" if lang == "en" else "label_mul", v))
        bare = set(ids) - {int(a[1:]) for a, b, _ in facts if b in ("label", "label_mul")}
        if bare and kind in ("team", "person"):        # no English name: take the first of these languages that has one
            best = {}
            for a, v, lang in ask(f"SELECT ?s ?v (LANG(?v) AS ?l) WHERE {{ {IN_ORDER} VALUES ?s {{ {' '.join(f'wd:Q{i}' for i in bare)} }} ?s rdfs:label ?v FILTER(LANG(?v) IN ({', '.join(chr(34) + x + chr(34) for x in LATIN)})) }}"):
                if a not in best or LATIN.index(lang) < best[a][0]:
                    best[a] = LATIN.index(lang), v
            facts += [(q(a), "label_other", v) for a, (_, v) in best.items()]
        if kind == "person":                          # births and deaths need their precision: '1937' is stored as 1 January 1937
            facts += [(q(a), q(p), f"{d}|{prec}") for a, p, d, prec in ask(f"SELECT ?s ?p ?d ?prec WHERE {{ {IN_ORDER} VALUES ?s {{ {vals} }} VALUES (?p ?v) {{ (p:P569 psv:P569) (p:P570 psv:P570) }} ?s ?p ?st . ?st a wikibase:BestRank ; ?v ?n . ?n wikibase:timeValue ?d ; wikibase:timePrecision ?prec }}")]
            facts += births(vals)
        else:
            facts += [(q(a), b, c) for a, b, c in ask(f"""SELECT ?s ?p ?v WHERE {{ VALUES ?s {{ {vals} }} {{ ?s schema:description ?v FILTER(LANG(?v)="en") BIND("description" AS ?p) }}
                UNION {{ ?a schema:about ?s ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?v BIND("enwiki" AS ?p) }} }}""")]
        return [(list(ids), facts, statements(kind, vals))]
    except RuntimeError:
        if len(ids) <= 10:
            raise
        mid = len(ids) // 2
        return batch(kind, ids[:mid]) + batch(kind, ids[mid:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids")
    ap.add_argument("store")
    ap.add_argument("--kind", required=True, choices=[*SIMPLE, "players"])
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--size", type=int, default=250)
    ap.add_argument("--max-minutes", type=float, default=1e9)
    a = ap.parse_args()
    db = sqlite3.connect(a.store, timeout=120)
    db.executescript("""PRAGMA journal_mode=WAL;
      CREATE TABLE IF NOT EXISTS facts (id INTEGER, prop TEXT, value TEXT);
      CREATE TABLE IF NOT EXISTS dated (id INTEGER, prop TEXT, target INTEGER, statement TEXT, start TEXT, "end" TEXT, apps TEXT, goals TEXT, number TEXT, how TEXT, how2 TEXT, rank TEXT);
      CREATE TABLE IF NOT EXISTS done (id INTEGER, kind TEXT, at TEXT, PRIMARY KEY (id, kind)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS ix_facts ON facts(id); CREATE INDEX IF NOT EXISTS ix_dated ON dated(id);""")
    want = [int(s.strip().lstrip("Q")) for s in open(a.ids) if s.strip().lstrip("Q").isdigit()]
    have = {r[0] for r in db.execute("SELECT id FROM done WHERE kind = ?", (a.kind,))}
    todo = [i for i in dict.fromkeys(want) if i not in have]
    groups = [todo[i:i + a.size] for i in range(0, len(todo), a.size)]
    print(f"{len(want):,} asked for, {len(have):,} already stored, {len(todo):,} to fetch in {len(groups)} groups", flush=True)
    t0, n, failed = time.time(), 0, 0
    num = lambda s: int(s[1:]) if s and s[0] == "Q" and s[1:].isdigit() else None
    with ThreadPoolExecutor(a.threads) as ex:
        pending = [ex.submit(batch, a.kind, g) for g in groups]
        for f in pending:
            if (time.time() - t0) / 60 > a.max_minutes:
                for p in pending:
                    p.cancel()
                print("time limit reached; run again to continue", flush=True)
                break
            try:
                res = f.result()
            except Exception as e:
                failed += 1
                print("group failed:", e, flush=True)
                continue
            for ids, facts, rows in res:
                db.executemany("INSERT INTO facts VALUES (?,?,?)", ((num(s), p, v) for s, p, v in facts))
                db.executemany("INSERT INTO dated VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", ((num(s), p, num(o), *rest) for s, p, o, *rest in rows))
                db.executemany("INSERT OR REPLACE INTO done VALUES (?,?,datetime('now'))", ((i, a.kind) for i in ids))
                n += len(ids)
            db.commit()
            if n and n // a.size % 20 == 0:
                print(f"{n:,}/{len(todo):,} in {time.time() - t0:.0f}s", flush=True)
    print(f"finished: {n:,} stored, {failed} groups failed, {time.time() - t0:.0f}s", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
