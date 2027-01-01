"""Knowing which page a link really means: redirects, page numbers and Wikidata numbers.

Everything in the database is joined on ids, and this is where a link such as [[Paris Saint-Germain F.C.]] becomes Q483020.
"""
import datetime
import glob
import io
import json
import os
import re
from collections import Counter, defaultdict

import zstandard as zstd

from names import fold

NOW = int(os.environ.get("FOOTBALL_YEAR") or (datetime.date.today() - datetime.timedelta(days=31)).year)          # the year the pages speak of: in January the newest copy is still December's
CALENDAR = ("MLS1", "BRA1", "ARG1", "NO1", "SE1", "JAP1", "RSK1")         # Transfermarkt's codes of the leagues that run from January to December
SEASON_NOW = int(os.environ.get("FOOTBALL_YEAR") or (datetime.date.today() - datetime.timedelta(days=205)).year)  # the year in which the current European season began
NO_WIKIDATA = 10_000_000_000          # + Wikipedia page number: the page isn't linked to Wikidata yet
ONLY_TRANSFERMARKT = 20_000_000_000   # + Transfermarkt number: no page anywhere
ONLY_A_NAME = 30_000_000_000          # + a hash of the name: a small club that is only ever mentioned by name


class ShortIds:
    """The numbers that go into the database. While building, things without a Wikidata number live in ranges of ten billion, wide enough for every process to work out the same
    number on its own. The database keeps them in four bytes (a third less space for every link and index):
    1,000,000,000 + Wikipedia page number; 1,200,000,000 + Transfermarkt number; 1,500,000,000 and up: known only by name."""
    PAGE, TRANSFERMARKT, NAME, SPAN = 1_000_000_000, 1_200_000_000, 1_500_000_000, 640_000_000

    def __init__(self, ids=()):
        self.of, self.taken = {}, set()
        for i in sorted(i for i in ids if i is not None and i >= ONLY_A_NAME):
            self(i)

    def __call__(self, i):
        if i is None or i < NO_WIKIDATA:
            return i
        if i < ONLY_TRANSFERMARKT:
            return self.PAGE + i - NO_WIKIDATA
        if i < ONLY_A_NAME:
            return self.TRANSFERMARKT + i - ONLY_TRANSFERMARKT
        if i not in self.of:
            n = (i - ONLY_A_NAME) % self.SPAN
            while n in self.taken:                     # two names, one number: the second takes the next one
                n = (n + 1) % self.SPAN
            self.taken.add(n)
            self.of[i] = self.NAME + n
        return self.of[i]


def read_file(path):
    with open(path, "rb") as fh:
        for line in io.TextIOWrapper(zstd.ZstdDecompressor().stream_reader(fh, read_across_frames=True), encoding="utf8", newline="\n"):
            yield json.loads(line)


def fact_files(folder, suffix):
    return sorted(glob.glob(os.path.join(folder, "*" + suffix)))


def read_facts(folder, suffix):
    """Every record in the .people.zst or .facts.zst files, one at a time."""
    for path in fact_files(folder, suffix):
        yield from read_file(path)


def name_id(text):
    """A steady number for something known only by name (FNV-1a over the folded name, so it's the same on every machine)."""
    h = 0xCBF29CE484222325
    for b in fold(text).encode("utf8"):
        h = (h ^ b) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return ONLY_A_NAME + h % 9_000_000_000


class Titles:
    def __init__(self):
        self.page = {}                 # title -> page number, for every page we hold
        self.kind = {}                 # title -> person, club, national, venue, …
        self.redirect = {}             # title -> where it leads
        self.names = defaultdict(list)  # title -> other titles that lead to it (nicknames, old names, spellings)
        self.qid = {}                  # page number -> Wikidata number
        self.by_qid = {}               # Wikidata number -> title

    def add(self, title, page_id, kind):
        self.page[title] = page_id
        self.kind[title] = kind

    def load_redirects(self, folder, wanted, keep_names_for):
        """Only the redirects that matter: from a title we saw in a link, or to a page we hold."""
        for path in sorted(glob.glob(os.path.join(folder, "*.redir.tsv"))):
            with open(path, encoding="utf8") as f:
                for line in f:
                    a, _, b = line.rstrip("\n").partition("\t")
                    if not b or (a.startswith("Template:") and a not in wanted):
                        continue
                    b = b.split("#")[0].strip()
                    b = b[:1].upper() + b[1:]
                    if b in keep_names_for:
                        self.names[b].append(a)
                        self.redirect[a] = b
                    elif a in wanted:
                        self.redirect[a] = b

    def load_qids(self, folder):
        held = {str(p) for p in self.page.values()}
        for path in glob.glob(os.path.join(folder, "*qids.tsv")):
            with open(path, encoding="utf8") as f:
                for line in f:
                    a, _, b = line.partition("\t")
                    if a in held:
                        self.qid[int(a)] = int(b[1:])
        for t, pid in self.page.items():
            if pid in self.qid:
                self.by_qid.setdefault(self.qid[pid], t)

    def final(self, title):
        """Follow redirects (at most four) to the page a link really opens."""
        if not title:
            return None
        for _ in range(4):
            if title in self.page or title not in self.redirect:
                break
            title = self.redirect[title]
        return title

    def id_of(self, title):
        """The Wikidata number behind a title, or a number of our own when the page has none; None for pages we don't hold."""
        t = self.final(title)
        pid = self.page.get(t)
        return None if pid is None else self.qid.get(pid) or NO_WIKIDATA + pid


class Majority:
    """Learns, from thousands of examples, what a category or a bare name nearly always refers to."""

    def __init__(self):
        self.seen, self.total = defaultdict(Counter), Counter()

    def add(self, key, values):
        self.total[key] += 1
        for v in set(values):
            self.seen[key][v] += 1

    def best(self, key, share, least):
        if self.total[key] < least or not self.seen[key]:
            return None
        v, n = self.seen[key].most_common(1)[0]
        return v if n >= share * self.total[key] else None


def sports_words(t):
    """Drop the club words that carry no identity: 'FC Bayern Munich' and 'Bayern Munich F.C.' compare equal."""
    return re.sub(r"\b(?:fc|afc|cf|sc|ac|ssc|as|us|ss|cd|ud|sd|rcd|rc|sv|vfb|vfl|tsg|fk|nk|hnk|gnk|sk|bk|if|ff|il|ik|club|football|futbol|futebol|calcio|clube|de|the|1|association|team)\b", " ", fold(t)).split()
