"""Builds the whole football database with one command, on Windows, Mac or Linux.

    python -m pip install -r requirements.txt
    python run.py                      everything, into the folder football-data next to this file

It can be stopped at any time. Run the same command again and it carries on from the step it was at.

    python run.py --data D:\\football   keep the files somewhere else (needs about 8 GB free; most of it is given back at the end)
    python run.py --fresh              a new edition: fetch the newest Wikipedia copy and ask Wikidata everything again
    python run.py --from build         do one step and everything after it again (steps: see STEPS below)

The finished database is football-data/football.db. Open it with DB Browser for SQLite (free), or load it into Supabase with load_postgres.py.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MATCHES = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/transfermarkt-datasets.duckdb"      # github.com/dcaribou/transfermarkt-datasets
REGISTER = "https://raw.githubusercontent.com/withqwerty/reep/main/data/"                               # github.com/withqwerty/reep
STEPS = {
    "wikipedia": "download the Wikipedia copy and keep the football pages (26 GB to download: 1 to 4 hours)",
    "read": "read players, clubs, stadiums, seasons and squads from those pages (about 10 minutes)",
    "matches": "download and summarise the match records (since 2012) and the player register",
    "wikidata": "ask Wikidata about the same people and teams, and for players without an English page (about an hour)",
    "build": "compare the sources and write the database (about 10 minutes)",
}


def say(*words):
    print(time.strftime("%H:%M:%S"), *words, flush=True)


def tool(name, *args, tries=1):
    """Run one of the other scripts in this folder; stop everything if it fails."""
    for i in range(tries):
        code = subprocess.call([sys.executable, os.path.join(HERE, name), *map(str, args)], env={**os.environ, "PYTHONUTF8": "1", "PYTHONHASHSEED": "0"})      # Windows would write names in its own alphabet; the fixed seed gives the same file for the same sources
        if code == 0:
            return
        if i + 1 < tries:
            say(f"{name} stopped before the end; trying again in a minute")
            time.sleep(60)
    sys.exit(f"\n{name} did not finish. What it printed above says why. Run the same command again to carry on from here.")


def download(url, path):
    import requests
    if os.path.exists(path):
        return
    say("downloading", url.rsplit("/", 1)[-1])
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(path + ".part", "wb") as f:
            for block in r.iter_content(1 << 20):
                f.write(block)
        if r.headers.get("content-length") and not r.headers.get("content-encoding") and os.path.getsize(path + ".part") != int(r.headers["content-length"]):
            raise RuntimeError("the download was cut off")
    os.replace(path + ".part", path)


def main():
    ap = argparse.ArgumentParser(description="Builds the football database.", epilog="steps: " + "; ".join(f"{k} = {v}" for k, v in STEPS.items()))
    ap.add_argument("--data", default=os.path.join(HERE, "football-data"), help="folder for the downloads and the database")
    ap.add_argument("--fresh", action="store_true", help="start a new edition with the newest data")
    ap.add_argument("--from", dest="start", choices=STEPS, help="redo this step and the ones after it")
    ap.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 2) - 1)), help="how much to do at the same time")
    a = ap.parse_args()
    d = lambda *p: os.path.join(a.data, *p)
    os.makedirs(a.data, exist_ok=True)
    order = list(STEPS)
    redo = set(order if a.fresh else order[order.index(a.start):] if a.start else [])
    marks = {s: d(s + ".done") for s in order}
    for s in redo:
        if os.path.exists(marks[s]):
            os.remove(marks[s])
    if a.fresh:
        for x in ("pages", "facts"):
            shutil.rmtree(d(x), ignore_errors=True)
        for x in ("matches.duckdb", "register_people.csv", "register_teams.csv", "wikidata.sqlite", "wikidata.sqlite-wal", "wikidata.sqlite-shm"):
            if os.path.exists(d(x)):
                os.remove(d(x))

    def wikipedia():
        if shutil.disk_usage(a.data).free < 8e9:
            sys.exit("There is less than 8 GB free on this disk. Make room, or choose another place with --data.")
        tool("get_dump.py", d("pages"), "--jobs", a.jobs, tries=3)

    def read():
        shutil.rmtree(d("facts"), ignore_errors=True)
        tool("read_pages.py", d("pages"), d("facts"), "--jobs", a.jobs)

    def matches():
        download(MATCHES, d("matches.duckdb"))
        download(REGISTER + "people.csv", d("register_people.csv"))
        download(REGISTER + "teams.csv", d("register_teams.csv"))
        tool("read_transfermarkt.py", d("matches.duckdb"), d("matches.sqlite"))

    def wikidata():
        for stage in ("pages", "links", "links"):         # the second round of links picks up what the first one pointed to
            tool("list_ids.py", stage, d("facts"), d("pages"), d("wikidata.sqlite"), d("ids"))
            for kind in ("team", "venue", "other", "person"):
                tool("get_wikidata.py", d("ids", kind + ".txt"), d("wikidata.sqlite"), "--kind", kind, "--size", 400 if kind == "person" else 250, tries=5)
        tool("list_ids.py", "clubs", d("facts"), d("pages"), d("wikidata.sqlite"), d("ids"))          # players of known clubs who have no English page
        tool("get_wikidata.py", d("ids", "club.txt"), d("wikidata.sqlite"), "--kind", "players", "--size", 50, tries=5)
        for stage, kind in (("players", "person"), ("links", "team"), ("links", "other")):
            tool("list_ids.py", stage, d("facts"), d("pages"), d("wikidata.sqlite"), d("ids"))
            tool("get_wikidata.py", d("ids", kind + ".txt"), d("wikidata.sqlite"), "--kind", kind, "--size", 400 if kind == "person" else 250, tries=5)

    def build():
        out, before = d("football.db"), d("football-previous.db")
        if os.path.exists(out):                        # the last build is kept: it's where the ids come from, and something to fall back on
            os.replace(out, before)
        with open(d("pages", "copy_date.txt")) as f:
            date = f.read().strip()
        extra = ["--previous", before] if os.path.exists(before) else []
        tool("build.py", "--facts", d("facts"), "--pages", d("pages"), "--wikidata", d("wikidata.sqlite"), "--transfermarkt", d("matches.sqlite"), "--register-people", d("register_people.csv"),
             "--register-teams", d("register_teams.csv"), "--corrections", os.path.join(HERE, "corrections.csv"), "--dump-date", f"{date[:4]}-{date[4:6]}-{date[6:]}", "--jobs", a.jobs, "--out", out, *extra)

    for i, s in enumerate(order, 1):
        if os.path.exists(marks[s]):
            say(f"step {i} of {len(order)} ({s}): already done")
            continue
        say(f"step {i} of {len(order)}: {STEPS[s]}")
        {"wikipedia": wikipedia, "read": read, "matches": matches, "wikidata": wikidata, "build": build}[s]()
        open(marks[s], "w").close()
    say("finished. The database is", d("football.db"))


if __name__ == "__main__":
    main()
