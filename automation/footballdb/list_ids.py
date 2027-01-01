"""Step 4a: which Wikidata numbers to ask about.

usage: python list_ids.py pages FACTS PAGES STORE.sqlite OUT_FOLDER     everything that has a Wikipedia page
       python list_ids.py links FACTS PAGES STORE.sqlite OUT_FOLDER     after that: the teams, grounds, places and words those answers point to
       python list_ids.py clubs FACTS PAGES STORE.sqlite OUT_FOLDER     the clubs and countries whose players without an English page are wanted
       python list_ids.py players FACTS PAGES STORE.sqlite OUT_FOLDER   those players
Writes team.txt, venue.txt, person.txt and other.txt (clubs: club.txt) for get_wikidata.py. Numbers already stored are left out.
"""
import os
import re
import sys

import db
from titles import Titles, read_facts

KIND = {"club": "team", "national": "team", "venue": "venue", "competition": "other", "person": "person"}
POINTS_TO = {                                         # property -> what kind of thing its answer is
    "P31": "other", "P413": "other", "P17": "other", "P131": "other", "P159": "other", "P276": "other", "P749": "team", "P1532": "other",
}


KNOWN = 6                                             # a club with pages in this many languages is one people ask about
NOT_SENIOR = re.compile(r"(?i)\bunder-?\d\d|\bU-?\d\d\b|women|ladies|feminin|youth|academy|reserves?\b|futsal|beach| (?:II|III|B|C)$|\bolympic (?:football|soccer) team")


def stored(path):
    if not os.path.exists(path):
        return set()
    con = db.read_only(path)
    return {i for (i,) in con.execute("SELECT id FROM done")}


def from_pages(facts, pages):
    t = Titles()
    for suffix in (".facts.zst", ".people.zst"):
        for r in read_facts(facts, suffix):
            k = "person" if suffix == ".people.zst" else r["k"]
            if k in KIND and (r["title"] not in t.page or k in ("club", "national")):
                t.add(r["title"], r["page_id"], k)
    t.load_qids(pages)
    out = {}
    for title, k in t.kind.items():
        q = t.qid.get(t.page[title])
        if q:
            out.setdefault(KIND[k], []).append(q)
    return out


def from_links(store):
    con = db.read_only(store)
    out = {"team": [i for (i,) in con.execute("SELECT DISTINCT target FROM dated WHERE prop IN ('P54', 'P6087') AND target IS NOT NULL")],
           "venue": [i for (i,) in con.execute("SELECT DISTINCT target FROM dated WHERE prop = 'P115' AND target IS NOT NULL")],
           "other": [i for (i,) in con.execute("SELECT DISTINCT target FROM dated WHERE prop = 'P118' AND target IS NOT NULL")]}
    for prop, kind in POINTS_TO.items():
        # what teams and grounds point to, and the words for a player's position; his citizenship and birthplace are read from other sources
        rows = con.execute("SELECT DISTINCT f.value FROM facts f JOIN done d ON d.id = f.id WHERE f.prop = ? AND (d.kind IN ('team', 'venue') OR ? = 'P413')", (prop, prop))
        out[kind] += [int(v[1:]) for (v,) in rows if re.fullmatch(r"Q\d+", v)]
    return out


def known_clubs(facts, pages, store):
    """Clubs and national teams that people outside their own country know, the best known first."""
    t = Titles()
    for r in read_facts(facts, ".facts.zst"):
        if KIND.get(r["k"]) == "team" and not NOT_SENIOR.search(r["title"]):
            t.add(r["title"], r["page_id"], r["k"])
    t.load_qids(pages)
    con = db.read_only(store)
    size = {i: int(float(v)) for i, v in con.execute("SELECT id, value FROM facts WHERE prop = 'sitelinks'")}
    ids = {q for title in t.kind if (q := t.qid.get(t.page[title])) and size.get(q, 0) >= KNOWN}
    asked = {i for (i,) in con.execute("SELECT id FROM done WHERE kind = 'players'")}
    return sorted(ids - asked, key=lambda i: (-size[i], i))


def main():
    stage, facts, pages, store, folder = sys.argv[1:6]
    os.makedirs(folder, exist_ok=True)
    if stage == "clubs":
        clubs = known_clubs(facts, pages, store)
        with open(os.path.join(folder, "club.txt"), "w", encoding="utf8") as f:
            f.writelines(f"Q{i}\n" for i in clubs)
        print(f"clubs: {len(clubs):,} to ask about")
        return
    found = from_pages(facts, pages) if stage == "pages" else {"person": [i for (i,) in db.read_only(store).execute("SELECT DISTINCT id FROM facts WHERE prop = 'no page'")]} if stage == "players" else from_links(store)
    done, taken = stored(store), set()
    for kind in ("team", "venue", "person", "other"):
        ids = [i for i in dict.fromkeys(found.get(kind, [])) if i not in done and i not in taken]
        taken.update(ids)
        with open(os.path.join(folder, kind + ".txt"), "w", encoding="utf8") as f:
            f.writelines(f"Q{i}\n" for i in ids)
        print(f"{kind}: {len(ids):,} to ask about")


if __name__ == "__main__":
    main()
