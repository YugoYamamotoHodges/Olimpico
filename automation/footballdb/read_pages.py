"""Step 2: read every downloaded Wikipedia page and write down the facts it holds.

usage: python read_pages.py PAGES_DIR FACTS_DIR [--jobs 4]
In:  *.pages.zst, one JSON page per line (from get_wikipedia.py or read_dump.py)
Out: per file, .people.zst (players and managers) and .facts.zst (clubs, national teams, grounds, seasons, squads, lists …), one JSON record per line
"""
import argparse
import concurrent.futures as cf
import glob
import io
import json
import os
import re
import sys

import zstandard as zstd

import lists
import pages
import squads
import standings
import tables
import templates
from wikitext import categories, date, find_templates, links, plain, strip_noise

FOOTBALL_PERSON = re.compile(r"footballers|soccer players|association football (?:goalkeepers|defenders|midfielders|forwards|players|managers|coaches|wingers|fullbacks|central defenders|sweepers)|football managers|soccer (?:managers|coaches)|FIFA World Cup (?:players|managers)|(?:F\.?C\.?|A\.?F\.?C\.?|CF|SC|United|City|Town|Rovers|Athletic) (?:players|managers)$", re.I)
OTHER_SPORT = re.compile(r"rugby|american football|gridiron|gaelic|australian rules|futsal|beach soccer|cricket|NFL|college football", re.I)


def read_pages_file(path):
    with open(path, "rb") as fh:
        for line in io.TextIOWrapper(zstd.ZstdDecompressor().stream_reader(fh, read_across_frames=True), encoding="utf8", newline="\n"):
            yield json.loads(line)


def person_without_box(p):
    """Footballers whose page has another kind of infobox, or none: name, birth and categories still identify them."""
    cats = categories(p["x"])
    foot = [c for c in cats if FOOTBALL_PERSON.search(c) and not OTHER_SPORT.search(c)]
    births = next((c for c in cats if re.fullmatch(r"\d{4} births", c)), None)
    alive = births or any(c in ("Living people", "Possibly living people") or re.fullmatch(r"\d{4} deaths", c) for c in cats)
    if not foot or not alive:
        return None
    x = strip_noise(p["x"])
    box = find_templates(x, r"infobox")
    d = box[0][1] if box else {}
    dob, prec = date(d.get("birthdate", ""))
    lead = plain(x[box[0][3] if box else 0:][:1500])[:400]
    if not dob and (m := re.search(r"\((?:[^()]*?;\s*)?(?:born|b\.)\s+([^()]{4,40})\)|\(([^()–]{4,30})\s*[–-]\s*[^()]{4,40}\)", lead)):
        dob, prec = date(m.group(1) or m.group(2))
    if not dob and births:
        dob, prec = births[:4] + "-01-01", "year"
    sort = re.search(r"\{\{\s*DEFAULTSORT\s*[:|]\s*([^{}\n]+)\}\}", x, re.I)
    shown = pages.base_title(p["t"])
    first, last = pages.split_name(shown, sort.group(1).strip() if sort else "")
    return {"page_id": p["id"], "title": p["t"], "rev": p["rev"], "ts": p["ts"], "known_as": shown, "first": first, "last": last, "dob": dob, "dob_precision": prec, "cats": cats, "lead": lead,
            "templates": pages.footer_templates(x), "box": p["b"][:2], "no_box": True, "youth": [], "college": [], "senior": [], "national": [], "managed": []}


def competition(p):
    """Cups, league seasons and awards are kept as plain text fields: they fill later tables (winners, top scorers)."""
    x = strip_noise(p["x"])
    b = find_templates(x, templates.CUP_BOX)
    if not b:
        return None
    name, d, _, end = b[0]
    keep = {k: [plain(v)[:200], links(v)[:8]] for k, v in d.items() if v and re.search(r"winner|champion|runner|^levels?$|^first$|^last$|^(?:folded|dissolved|disbanded)$|confed|second|third|fourth|scorer|player|goalkeeper|season|year|countr(?:y|ies)|host|date|teams?$|title|promoted|relegated|founded|current|most|name|venue|stadium|goals|manofthematch|referee|team\d|score|event|league|mvp|young|bestplayer|award|holder", k) and not re.search(r"image|caption|size|upright|website|logo", k)}
    r = {"box": name.lower(), "page_id": p["id"], "title": p["t"], "ts": p["ts"], "fields": keep, "cats": categories(x)[:25]}
    if "league season" in r["box"]:
        r["standings"] = standings.read_standings(p["x"])
    return r


def facts(p):
    """All fact records of one page."""
    ns, t = p["ns"], p["t"]
    if ns == 10:
        r = lists.read_navbox(p)
        if r:
            yield {"k": "navbox", "page_id": p["id"], "title": t, "ts": p["ts"], **r}
        elif "updater" in t.lower() or templates.LEAGUE_CODES.match(t):
            yield {"k": "updater", "title": t, "text": p["x"][:400000]}
        elif tables_ := standings.read_table_page(p):
            yield {"k": "league table", "title": t[9:], "tables": tables_}
        elif t.startswith("Template:Country data "):
            m = re.search(r"\|\s*alias\s*=\s*([^\n|}]+)", p["x"])
            yield {"k": "country", "title": t, "name": t[22:], "alias": m.group(1).strip() if m else t[22:], "codes": re.findall(r"\|\s*redir\d+\s*=\s*([^\n|}]+)", p["x"])}
        return
    if ns == 14:
        x = strip_noise(p["x"])
        main = [plain(v) for _, d, _, _ in find_templates(x, r"(?:cat(?:egory)?[ _]*main|main|cat[ _]*more|catmain|see[ _]also)\s*\|") for k, v in d.items() if k.isdigit()]
        yield {"k": "category", "title": t[9:], "parents": categories(x), "main": main[:3]}
        return
    kinds = templates.kinds(p["x"])
    if "person" in kinds:
        r = pages.read_person(p)
        if r:
            if "{|" in p["x"]:
                rows, subs = tables.career_table(p["x"], {t for s in r["senior"] for t in (s["team"], s["name"]) if t})
                if rows:
                    r["seasons"], r["season_totals"] = rows, subs
                if cap := tables.international_table(p["x"]):
                    r["caps_by_year"] = cap
                if m := tables.manager_table(p["x"]):
                    r["manager_record"] = m
            yield {"k": "person", **r}
            return
    if "season" in kinds:
        r = squads.read_season(p)
        if r:
            yield {"k": "season", **r}
            return
    r = pages.read_club(p) if "club" in kinds or not kinds and "clubs" in p["x"] else None
    if r:
        r["squads"] = squads.read_squads(p)
        yield {"k": "club", **r}
        return
    r = pages.read_national(p) if "national" in kinds else None
    if r:
        r["squads"] = squads.read_squads(p)
        yield {"k": "national", **r}
        return
    if "venue" in kinds or not kinds and re.search(r"(?i)(?:venues|stadiums|grounds) (?:in|completed)", p["x"]):
        r = pages.read_venue(p)
        if r:
            yield {"k": "venue", **r}
    if t.startswith("List of"):
        for k, fn in (("player list", lists.read_player_list), ("manager list", lists.read_manager_list), ("club records", lists.read_club_records), ("caps list", lists.read_caps_list), ("scorer list", lists.read_scorer_list)):
            if r := fn(p):
                yield {"k": k, "page_id": p["id"], "title": t, "ts": p["ts"], **r}
        return
    if re.search(r"\bsquads?\b", t):
        s = squads.read_squads(p)
        if s:
            yield {"k": "squads", "page_id": p["id"], "title": t, "ts": p["ts"], "squads": s}
    r = competition(p)
    if r:
        yield {"k": "competition", **r}
        return
    if "(disambiguation)" in t:
        return
    r = person_without_box(p)
    if r:
        yield {"k": "person", **r}


def run_file(job):
    src, dst = job
    counts, errors = {}, []
    people = dst.replace(".facts.zst", ".people.zst")
    with open(dst + ".tmp", "wb") as f1, open(people + ".tmp", "wb") as f2:
        w1, w2 = zstd.ZstdCompressor(level=5).stream_writer(f1), zstd.ZstdCompressor(level=5).stream_writer(f2)
        for p in read_pages_file(src):
            try:
                for r in facts(p):
                    counts[r["k"]] = counts.get(r["k"], 0) + 1
                    (w2 if r["k"] == "person" else w1).write(json.dumps(r, ensure_ascii=False).encode("utf8") + b"\n")
            except Exception as e:                    # one odd page must not stop the run; it is reported at the end
                errors.append(f"{p['t']}: {type(e).__name__} {e}")
        w1.close()
        w2.close()
    os.replace(people + ".tmp", people)
    os.replace(dst + ".tmp", dst)
    return os.path.basename(src), counts, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages")
    ap.add_argument("facts")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--only-new", action="store_true", help="skip files already read")
    a = ap.parse_args()
    os.makedirs(a.facts, exist_ok=True)
    jobs = [(f, os.path.join(a.facts, os.path.basename(f).replace(".pages.zst", ".facts.zst"))) for f in sorted(glob.glob(os.path.join(a.pages, "*.pages.zst")))]
    if a.only_new:
        jobs = [j for j in jobs if not os.path.exists(j[1])]
    total, bad = {}, []
    with cf.ProcessPoolExecutor(a.jobs) as ex:
        for name, counts, errors in ex.map(run_file, sorted(jobs, key=lambda j: -os.path.getsize(j[0]))):
            for k, v in counts.items():
                total[k] = total.get(k, 0) + v
            bad += errors
    print(json.dumps(total))
    print(f"{len(bad)} pages could not be read")
    for b in bad[:40]:
        print("  ", b)
    return 0


if __name__ == "__main__":
    sys.exit(main())
