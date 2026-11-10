"""Every player who has had an Icon card, per edition (FIFA 18 to the current EA Sports FC).

Source: fifauteam.com's per-edition Icon pages (robots.txt allows crawling; fetched once a week, one page per edition).
fut.gg is not used: its terms forbid automated access. EA's own ratings site doesn't list Icons.
FIFA 22 has no full list page; Icons almost always carry over, so FIFA 21 + FIFA 23 cover it (see EXTRA for exceptions).

Pages come in four layouts:
  FIFA 18-19   a plain list of full names            "?? Ruud Gullit<br />"
  FIFA 20      links to one page per Icon            ".../fifa-20-icons-players-list/ruud-gullit"
  FIFA 21      a table with full names               "small.png" ></noscript> Paolo Maldini</td>"
  FIFA 23 on   a table: initial + surname            "<br> Z <strong>Zidane</strong>", sometimes plain "<br>Formiga"
               (only the first table: the page also lists rumoured "Testing" Icons, which must not count)
Names are then matched to English Wikipedia articles about footballers; anything that can't be matched is reported, not guessed.
"""
import html as H, json, os, re, sys, urllib.parse

EDITIONS = {18: "fifa-18", 19: "fifa-19", 20: "fifa-20", 21: "fifa-21", 23: "fifa-23", 24: "fc-24", 25: "fc-25", 26: "fc-26", 27: "fc-27"}
NEXT = ["fc-28", "fc-29", "fc-30"]   # future editions are picked up automatically once fifauteam publishes them
# Icons fifauteam's pages miss or get wrong, by English Wikipedia title (FIFA 22-only Icons would go here)
EXTRA = {}


def _txt(s):
    s = H.unescape(re.sub(r"<[^>]+>", " ", s))
    s = re.sub(r"[? ️‍]|[\U0001F1E6-\U0001F1FF\U000E0000-\U000E007F\U0001F3F4]", " ", s)   # flag emoji (shown as "??")
    return re.sub(r"\s+", " ", s).strip()


def parse(html, slug):
    """[(full name or None, initial or None, surname or None)] for one edition's page."""
    out = []
    if 'data-title="Icon"' in html:                                   # FIFA 23 onward
        # only the main list: later tables log SBCs, upgrades, changes, and "Testing" (rumoured, unreleased Icons)
        tables = [html[a: html.find("</table>", a)] for a in (m.start() for m in re.finditer("<table", html))]
        html = next((t for t in tables if 'data-title="Icon"' in t), "")
        for row in re.split(r"<tr[ >]", html):
            row = row.split("</tr>")[0]
            if 'data-title="Icon"' not in row:
                continue
            cell = row[: row.find("</td>")] if "</td>" in row else row      # the name cell (flags, card face, name)
            m = re.search(r"([^<>]{0,20}?)\s*<strong>([^<]+)</strong>", cell)
            if m:
                ini, sur = _txt(m.group(1)).rstrip(".") or None, _txt(m.group(2))
                full = None
            else:                                                            # "<br>Formiga</td>", "> Karl-Heinz Rummenigge</td>"
                ini, sur = None, None
                full = re.sub(r"^\W+|\s+NEW$", "", _txt(re.sub(r"<noscript>.*?</noscript>", "", cell, flags=re.S)))
            name = full or sur or ""
            if not name or re.search(r"[?:]|\d|^Player Name$", name) or len(name) > 40:
                continue
            out.append((full, ini, sur))
        return out
    rows = re.findall(rf"<tr onclick=[^>]*{slug}-icons-players-list/[^>]*>\s*<td>(.*?)</td>", html, re.S)   # FIFA 21
    if rows:
        return list(dict.fromkeys((re.sub(r"\s+NEW$", "", _txt(r)), None, None) for r in rows))
    slugs = re.findall(rf"{slug}-icons-players-list/([A-Za-z0-9-]+)", html)                            # FIFA 20
    if slugs:
        return list(dict.fromkeys((" ".join(w.capitalize() for w in s.split("-")), None, None) for s in slugs))
    i = html.find("list of all")                                     # FIFA 18 / 19
    if i < 0:
        return out
    block = html[i: i + 60000]
    block = block[: block.find("<h2")] if "<h2" in block else block
    for piece in re.split(r"<br\s*/?>|</div>|</p>", block[block.find(":") + 1:]):
        t = _txt(piece)
        if 2 < len(t) < 40 and not re.search(r"list of|icons|\d", t, re.I):
            out.append((t, None, None))
    return out


def scrape(fetch):
    """{edition number: [(full, initial, surname)]}"""
    res = {}
    eds = dict(EDITIONS)
    for k, s in enumerate(NEXT):
        eds[28 + k] = s
    for n, slug in eds.items():
        raw = fetch(f"https://www.fifauteam.com/{slug}-icons/")
        if not raw:
            continue
        rows = parse(raw.decode("utf-8", "replace"), slug)
        if rows:
            res[n] = rows
    return res


# ---------- matching names to Wikipedia ----------
PARTICLES = {"van", "von", "de", "del", "da", "di", "dos", "der", "le", "la"}
# card names a search can't settle: a different first name, or a namesake who is a footballer too. Exact English Wikipedia titles.
OVERRIDE = {"Josep Guardiola": "Pep Guardiola", "Carlos Alberto": "Carlos Alberto Torres", "C Alberto": "Carlos Alberto Torres",
            "Raul": "Raúl (footballer)", "Raúl": "Raúl (footballer)", "Raúl González": "Raúl (footballer)", "Xavi": "Xavi (footballer, born 1980)"}


def _key(s, norm):
    return norm(re.sub(r"\s*\(.*?\)\s*$", "", s or ""))


def _search(q, get_json):
    j = get_json("https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&generator=search"
                 f"&gsrsearch={urllib.parse.quote(q)}&gsrlimit=20&prop=pageprops&ppprop=wikibase_item|disambiguation&redirects=1")
    pages = sorted((j or {}).get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
    return [(p["title"], p.get("pageprops", {}).get("wikibase_item")) for p in pages if "disambiguation" not in p.get("pageprops", {})]


def _title(t, get_json):
    """[(title, qid)] for an exact article title, following redirects."""
    j = get_json("https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&redirects=1&prop=pageprops&ppprop=wikibase_item"
                 f"&titles={urllib.parse.quote(t)}")
    return [(p["title"], p.get("pageprops", {}).get("wikibase_item")) for p in (j or {}).get("query", {}).get("pages", []) if not p.get("missing")]


def card(full, ini, sur):
    """Normalise a card name to (first-name hint, surname). The hint is an initial ("Z", "JS") or a fragment ("Rob", "Birgi")."""
    if ini and ini.lower() in PARTICLES:                              # "van <strong>der Sar</strong>"
        ini, sur = None, f"{ini} {sur}"
    if not full and not ini and len(sur.split()) > 1:
        full = sur                                                     # "C Alberto", "Ian Wright" in one tag
    if full:
        w = full.split()
        if len(w) > 1 and w[0].lower() not in PARTICLES:
            return w[0], " ".join(w[1:])
        return None, full
    return ini, sur


def _fits(title, hint, sur, norm):
    """0 = no; 1 = plausible; 2 = good; 3 = exact."""
    t, s = _key(title, norm), norm(sur)
    h = norm(hint) if hint else ""
    if hint and t in (f"{h} {s}", f"{s} {h}"):                         # also family-name-first: "Bum-Kun Cha" -> "Cha Bum-kun"
        return 3
    if t == s:
        return 2 if not hint else 1
    if hint and len(hint) > 2 and t == h:                              # "Ronaldo Nazário" -> "Ronaldo (Brazilian footballer)"
        return 1                                   # mononyms ("Pelé", "Lúcio" for "R Lúcio")
    tw = t.split()
    first_ok = (not hint) or (tw[0].startswith(h) if len(h) > 2 or hint[0].islower() or not hint.isupper() else tw[0][:1] == h[:1])
    if t.endswith(" " + s) and first_ok:
        return 2 if hint else 1
    if t.endswith(" " + s) and tw[0][:1] == h[:1]:                    # misspelt first name: "Gheorge Hagi"
        return 1
    if hint and f" {s} " in f" {t} " and first_ok:                    # "C Alberto" -> "Carlos Alberto Torres"
        return 1
    if not hint and len(s.split()) > 1 and s.split()[-1] == tw[-1] and s.split()[0][:1] == tw[0][:1]:
        return 1
    return 0


def resolve(by_ed, get_json, norm, people_by_qid):
    """Match card names to footballers. Among the articles whose title fits, the best-known footballer wins (Icons are
    nearly always the most famous person with that name). -> ({qid: {"title", "editions", "cards"}}, [unmatched])"""
    cards = {}                                                         # (hint, sur) -> {editions}
    for ed, rows in by_ed.items():
        for full, ini, sur in rows:
            k = card(full, ini, sur)
            label = " ".join(x for x in k if x)
            if label in OVERRIDE:
                k = ("=", OVERRIDE[label])
            cards.setdefault(k, set()).add(ed)
    def search(hint, sur):
        found = []
        qs = [f"{hint} {sur} footballer"] if hint and (len(hint) > 2 or not hint.isupper()) else []
        qs += [f"{sur} footballer", f'intitle:"{sur}" footballer', f'intitle:"{sur}" soccer']
        for q in qs:
            for title, qid in _search(q, get_json):
                sc = _fits(title, hint, sur, norm)
                if sc and qid and qid not in [f[1] for f in found]:
                    found.append((title, qid, sc))
        return found

    def pick(k, cands, info):
        ok = [c for c in cands if info.get(c[1], {}).get("human")]
        if not ok:
            if os.environ.get("ICON_DEBUG"):
                print("MISS", k, [(t, q, sc, {x: info.get(q, {}).get(x) for x in ("footballer", "human", "sitelinks")}) for t, q, sc in cands])
            return None
        top = max(sc for _, _, sc in ok)
        ok = [c for c in ok if c[2] >= min(top, 2)]                   # drop weak fits when a good one exists
        return max(ok, key=lambda c: (bool(info[c[1]].get("footballer")), info[c[1]].get("sitelinks", 0)))

    out, misses = {}, []

    def add(k, eds, t, q, info):
        e = out.setdefault(q, {"title": info.get(q, {}).get("enwiki") or t, "editions": set(), "cards": set()})
        e["editions"] |= eds
        e["cards"].add(" ".join(x for x in k if x and x != "="))

    longs = [k for k in cards if k[0] == "=" or (k[0] and not (k[0].isupper() and len(k[0]) <= 3))]
    shorts = [k for k in cards if k not in longs]
    for batch in (longs, shorts):
        cands = {}
        for k in batch:
            if k[0] == "=":
                cands[k] = [(t, q, 3) for t, q in _title(k[1], get_json) if q]
                continue
            # a short card ("Z Zidane", "Ronaldo") first tries players already matched from full names
            mine = [(e["title"], q, _fits(e["title"], k[0], k[1], norm)) for q, e in out.items()]
            mine = [c for c in mine if c[2] >= 1]
            best = max((c[2] for c in mine), default=0)
            mine = [c for c in mine if c[2] == best]
            cands[k] = mine if len(mine) == 1 else search(*k)
        info = {p["qid"]: p for p in people_by_qid([q for f in cands.values() for _, q, _ in f])}
        for q, e in out.items():
            info.setdefault(q, {"human": True, "footballer": True, "enwiki": e["title"]})
        for k in batch:
            c = pick(k, cands[k], info)
            if c:
                add(k, cards[k], c[0], c[1], info)
            else:
                misses.append(f"{' '.join(x for x in k if x and x != '=')} ({', '.join(map(str, sorted(cards[k])))})")
    for q, e in out.items():
        e["editions"], e["cards"] = sorted(e["editions"]), sorted(e["cards"])
    return out, misses


def build(fetch, get_json, norm, log=print):
    by_ed = scrape(fetch)
    log("icons: " + ", ".join(f"{'FIFA' if e < 24 else 'FC'} {e}: {len(v)}" for e, v in sorted(by_ed.items())))
    from sources import people_by_qid
    found, misses = resolve(by_ed, get_json, norm, people_by_qid)
    log(f"icons: {len(found)} players matched to Wikipedia; unmatched: {misses or 'none'}")
    return found, misses, by_ed


if __name__ == "__main__" and sys.argv[1:2] == ["--live"]:   # python3 icons.py --live <out.json>
    from net import fetch as F, get_json as G   # noqa
    from clean import norm as N
    found, misses, by_ed = build(F, G, N)
    json.dump({"found": found, "misses": misses, "raw": {k: v for k, v in by_ed.items()}}, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
elif __name__ == "__main__":   # offline check against saved pages: python3 icons.py <dir with fifa-18.html ...>
    d = sys.argv[1]
    for n, slug in EDITIONS.items():
        try:
            rows = parse(open(f"{d}/{slug}.html", encoding="utf-8").read(), slug)
        except FileNotFoundError:
            continue
        print(n, len(rows), rows[:3], rows[-2:])
