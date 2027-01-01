"""Step 1: take every football page out of the official Wikipedia copy.

usage: python get_dump.py OUT_DIR [--date 20261201] [--jobs 3] [--only TEXT]

Wikimedia publishes a full copy of English Wikipedia twice a month at dumps.wikimedia.org, made for exactly this kind of work, so Wikipedia's own servers
aren't touched. It is about 26 GB in 70-odd parts. Each part is downloaded, checked, read and deleted before the next ones arrive, so about 5 GB of free disk is
enough. Stop it whenever you like: the same command carries on where it left off.

OUT_DIR/<part>.pages.zst   football pages, one JSON object per line
OUT_DIR/<part>.redir.tsv   redirects: old and alternative page names
OUT_DIR/all.qids.tsv       page number and Wikidata number
"""
import argparse
import bz2
import concurrent.futures as cf
import gzip
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import requests
import zstandard as zstd

import templates

SITE = "https://dumps.wikimedia.org"
AGENT = os.environ.get("WIKI_USER_AGENT", "football-db-builder/1.0 (python-requests)")
SAY = threading.Lock()


def say(*a):
    with SAY:
        print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---------------------------------------------------------------- downloading
def get(url, dst, size, sha1):
    """Download with resume; the finished file must match the published size and checksum."""
    part = dst + ".part"
    for attempt in range(12):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        try:
            if have < size:
                with requests.get(SITE + url, headers={"User-Agent": AGENT, "Range": f"bytes={have}-"}, stream=True, timeout=60) as r:
                    r.raise_for_status()
                    with open(part, "ab" if r.status_code == 206 else "wb") as f:
                        for block in r.iter_content(1 << 20):
                            f.write(block)
            h = hashlib.sha1()
            with open(part, "rb") as f:
                for block in iter(lambda: f.read(1 << 22), b""):
                    h.update(block)
            if os.path.getsize(part) == size and h.hexdigest() == sha1:
                os.replace(part, dst)
                return dst
            say("damaged download, starting again:", os.path.basename(dst))
            os.remove(part)
        except requests.RequestException as e:
            say(f"connection lost ({type(e).__name__}), trying again:", os.path.basename(dst))
        time.sleep(min(10 * (attempt + 1), 60))
    raise RuntimeError(f"could not download {url}")


def newest_date():
    page = requests.get(f"{SITE}/enwiki/", headers={"User-Agent": AGENT}, timeout=60).text
    for date in sorted(set(re.findall(r'href="(20\d{6})/"', page)), reverse=True):
        st = status(date)
        if st and all(st["jobs"].get(j, {}).get("status") == "done" for j in ("articlesdump", "pagepropstable")):
            return date
    raise RuntimeError("no finished copy found")


def status(date):
    r = requests.get(f"{SITE}/enwiki/{date}/dumpstatus.json", headers={"User-Agent": AGENT}, timeout=60)
    return r.json() if r.ok else None


# ---------------------------------------------------------------- choosing pages
KEYS = (b"ootball", b"occer", b"FIFA", b"UEFA")
RX_TITLE, RX_NS, RX_ID = re.compile(rb"<title>(.*?)</title>"), re.compile(rb"<ns>(\d+)</ns>"), re.compile(rb"<id>(\d+)</id>")
RX_REDIR, RX_REV, RX_TS = re.compile(rb'<redirect title="(.*?)" />'), re.compile(rb"<revision>\s*<id>(\d+)</id>"), re.compile(rb"<timestamp>(.*?)</timestamp>")
RX_TEXT = re.compile(rb"<text[^>]*?>(.*)</text>", re.S)
RX_BOX = re.compile(rb"\{\{\s*(?:[Tt]emplate:)?\s*([Ii]nfobox[ _][^|}\n<]{2,60})")
OTHER_CODE = re.compile(rb"(?i)american football|college football|national football league|gridiron|australian rules|rugby|gaelic")
ASSOC = re.compile(rb"(?i)association football|soccer|FIFA|UEFA|footballer|football biography|football club|men's football|CONMEBOL|CONCACAF|premier league")
RX_FB = re.compile(rb"(?i)football|soccer|FIFA|UEFA|CONMEBOL|CONCACAF|premier league|la liga|bundesliga|serie a\b|ligue 1|copa (?:am|lib|sud)|world cup|champions league|euro(?:pa league|pean cup)| F\.C\.| A\.F\.C\.| FC\b|\bFC ")
RX_BOX2 = re.compile(rb"(?i)infobox[ _]+(?:[a-z ]*?)(?:football|soccer|stadium|venue|club season)")
RX_CAT = re.compile(rb"(?i)\[\[ *category *:[^\]\n]*?(?:football|soccer|FIFA|UEFA|premier league|la liga|bundesliga|serie a\b|ligue 1|world cup)")
RX_TABLE = re.compile(rb"(?i)#invoke: *sports[ _]table")               # the league tables that stand in a template of their own
RX_KIND = re.compile(templates.KIND.pattern.encode("utf8"), re.I)     # the same boxes by their older names


def u(b):
    return html.unescape(b.decode("utf8", "replace"))


def wanted(ns, title, raw_title, page):
    """Players, managers, clubs, stadiums, seasons, squads, categories and the templates that go with them."""
    if ns == 10:
        return any(k in page for k in KEYS) or title.startswith("Template:Country data") or "squad" in title.lower() or bool(templates.LEAGUE_CODES.match(title)) or bool(RX_TABLE.search(page))
    if ns == 14:
        return bool(RX_FB.search(page))
    return bool(RX_BOX2.search(page) or RX_KIND.search(page) or RX_CAT.search(page) or RX_FB.search(raw_title))


def unpacked(path):
    """The decompressed bytes of a part, using lbzip2 or bzip2 when the machine has them (faster), else Python."""
    tool = shutil.which("lbzip2") or shutil.which("bzip2")
    if not tool:
        with bz2.open(path, "rb") as f:
            while block := f.read(1 << 23):
                yield block
        return
    p = subprocess.Popen([tool, "-dc", *(["-n", "1"] if tool.endswith("lbzip2") else []), path], stdout=subprocess.PIPE, bufsize=1 << 22)
    while block := p.stdout.read(1 << 23):
        yield block
    if p.wait():
        raise RuntimeError(f"{path} is damaged")


def extract(path, out_dir):
    """Read one part; keep the football pages and all the redirects."""
    name = os.path.basename(path)[:-4]
    pages, redirects = os.path.join(out_dir, name + ".pages.zst"), os.path.join(out_dir, name + ".redir.tsv")
    seen = kept = 0
    with open(pages + ".tmp", "wb") as fo, open(redirects + ".tmp", "w", encoding="utf8", newline="\n") as fr, zstd.ZstdCompressor(level=6).stream_writer(fo) as w:
        buf = b""
        for block in unpacked(path):
            parts = (buf + block).split(b"</page>")
            buf = parts.pop()
            for pg in parts:
                i = pg.find(b"<page>")
                if i < 0:
                    continue
                pg = pg[i:]
                seen += 1
                head = pg[:3000]
                m = RX_NS.search(head)
                ns = int(m.group(1)) if m else -1
                if ns not in (0, 10, 14):
                    continue
                raw_title, r = RX_TITLE.search(head).group(1), RX_REDIR.search(head)
                title = u(raw_title)
                if r:
                    if ns != 14:
                        fr.write(f"{title}\t{u(r.group(1))}\n")
                    continue
                if not wanted(ns, title, raw_title, pg):
                    continue
                tx = RX_TEXT.search(pg)
                if not tx or ns == 0 and OTHER_CODE.search(tx.group(1)) and not ASSOC.search(tx.group(1)) and not RX_KIND.search(tx.group(1)):
                    continue                          # another kind of football; but a stadium that rugby shares stays
                boxes = sorted({b.decode("utf8", "replace").strip().replace("_", " ") for b in RX_BOX.findall(tx.group(1))})
                rec = {"id": int(RX_ID.search(head).group(1)), "ns": ns, "t": title, "rev": int(RX_REV.search(pg).group(1)), "ts": RX_TS.search(pg).group(1).decode(), "b": boxes, "x": u(tx.group(1))}
                w.write(json.dumps(rec, ensure_ascii=False).encode("utf8") + b"\n")
                kept += 1
    os.replace(redirects + ".tmp", redirects)
    os.replace(pages + ".tmp", pages)
    return name, seen, kept


def page_numbers(src, dst):
    """page_props.sql.gz -> page number <tab> Wikidata number"""
    rx, n = re.compile(rb"\((\d+),'wikibase_item','(Q\d+)'"), 0
    with gzip.open(src, "rb") as f, open(dst + ".tmp", "wb") as out:
        for line in f:
            if b"wikibase_item" in line:
                for a, b in rx.findall(line):
                    out.write(a + b"\t" + b + b"\n")
                    n += 1
    os.replace(dst + ".tmp", dst)
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out_dir")
    ap.add_argument("--date", help="which copy, e.g. 20261201 (default: the newest finished one)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1), help="parts to read at the same time")
    ap.add_argument("--only", help="only parts whose name contains this (for testing)")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    mark = os.path.join(a.out_dir, "copy_date.txt")
    old = open(mark).read().strip() if os.path.exists(mark) else None
    date = a.date or old or newest_date()
    if old and old != date:
        say(f"this folder holds the copy of {old}: use a new folder, or delete it, to read {date}")
        return 1
    with open(mark, "w") as f:
        f.write(date)
    st = status(date)
    if not st:
        say(f"no copy with the date {date}")
        return 1
    parts = [(n, d["size"], d["sha1"], d["url"]) for n, d in st["jobs"]["articlesdump"]["files"].items() if a.only is None or a.only in n]
    todo = [p for p in parts if not os.path.exists(os.path.join(a.out_dir, p[0][:-4] + ".pages.zst"))]
    say(f"Wikipedia copy of {date}: {len(parts)} parts, {len(todo)} to go ({sum(p[1] for p in todo) / 1e9:.1f} GB)")
    room = threading.Semaphore(a.jobs + 3)                           # don't let downloads pile up on the disk
    readers = cf.ProcessPoolExecutor(a.jobs)
    failed = []

    def fetch(p):
        room.acquire()
        dst = os.path.join(a.out_dir, p[0])
        try:
            if not os.path.exists(dst):
                get(p[3], dst, p[1], p[2])
            job = readers.submit(extract, dst, a.out_dir)
        except Exception as e:
            failed.append(p[0])
            say("FAILED", p[0], e)
            room.release()
            return None

        def finished(f):
            room.release()
            if f.exception():
                failed.append(p[0])
                say("FAILED", p[0], f.exception())
            else:
                os.remove(dst)
                say("{}: {:,} pages, {:,} about football".format(*f.result()))
        job.add_done_callback(finished)
        return job

    with cf.ThreadPoolExecutor(2) as pool:                            # two connections at a time is the site's own limit
        jobs = [j for j in pool.map(fetch, todo) if j]
    cf.wait(jobs)
    readers.shutdown()
    qids = os.path.join(a.out_dir, "all.qids.tsv")
    if not os.path.exists(qids) and not a.only:
        (n, d), = st["jobs"]["pagepropstable"]["files"].items()
        src = get(d["url"], os.path.join(a.out_dir, n), d["size"], d["sha1"])
        say(f"{page_numbers(src, qids):,} pages have a Wikidata number")
        os.remove(src)
    say("finished" if not failed else f"{len(failed)} parts failed: run the same command again")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
