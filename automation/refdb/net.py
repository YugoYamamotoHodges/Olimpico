"""Polite HTTP helpers: one shared pace per host, retries with back-off, a clear User-Agent."""
import http.client, json, time, urllib.parse, urllib.request, urllib.error

UA = "OlimpicoRefDB/1.0 (https://playolimpico.com; daily soccer trivia reference data)"
_last = {}
PACE = {"en.wikipedia.org": 0.35, "query.wikidata.org": 1.0, "www.wikidata.org": 0.35, "api.football-data.org": 6.5, "www.fifauteam.com": 3.0}


def _wait(host):
    gap = PACE.get(host, 0.2)
    t = _last.get(host, 0) + gap - time.time()
    if t > 0:
        time.sleep(t)
    _last[host] = time.time()


def fetch(url, data=None, headers=None, tries=6, timeout=90):
    host = urllib.parse.urlparse(url).netloc
    h = {"User-Agent": UA, "Api-User-Agent": UA, **(headers or {})}
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    for attempt in range(tries):
        _wait(host)
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(min(60, 4 * (attempt + 1)))
                continue
            if e.code == 404:
                return None
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):   # incl. answers cut off mid-way
            if attempt == tries - 1:
                raise
            time.sleep(3 * (attempt + 1))
    return None


def get_json(url, **kw):
    raw = fetch(url, **kw)
    return json.loads(raw) if raw else None


def sparql(query):
    """Wikidata Query Service (POST, so long VALUES lists are fine)."""
    for attempt in range(4):   # the query service sometimes cuts a long answer off mid-way: ask again
        raw = fetch("https://query.wikidata.org/sparql", data={"query": query, "format": "json"},
                    headers={"Accept": "application/sparql-results+json"})
        try:
            return json.loads(raw)["results"]["bindings"]
        except (ValueError, TypeError, KeyError):
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("Wikidata query kept returning broken results")


def val(b, k):
    x = b.get(k)
    return x["value"] if x else None


def qid(uri):
    return uri.rsplit("/", 1)[-1] if uri else None
