"""Reading Wikipedia's source text: templates, links, years, dates, numbers and heights.

Pure functions with no network or database access, so every rule here is covered by test_wikitext.py.
"""
import html
import re

LINK = re.compile(r"\[\[([^\[\]|\n]*)(?:\|([^\[\]\n]*))?\]\]")
_TOKEN = re.compile(r"\[\[[^\[\]\n]*\]\]|\{\{|\}\}|\|")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_REF = re.compile(r"<ref\b[^>]*?/\s*>|<ref\b[^>]*>.*?</ref\s*>", re.S | re.I)
_NOWIKI = re.compile(r"</?nowiki\s*/?>", re.I)


def strip_noise(text):
    """Remove comments and footnotes. They can hold braces and pipes that would break the template reader."""
    return _NOWIKI.sub("", _REF.sub("", _COMMENT.sub("", text)))


# ---------- templates ----------
def read_template(text, start):
    """text[start:] begins with '{{'. Returns (name, [(key or None, value)], end), or None if it never closes."""
    depth, pieces, last = 0, [], start + 2
    for m in _TOKEN.finditer(text, start):
        tok = m.group()
        if tok == "{{":
            depth += 1
        elif tok == "}}":
            depth -= 1
            if depth == 0:
                pieces.append(text[last:m.start()])
                name = pieces[0].strip()
                params = []
                for p in pieces[1:]:
                    k, eq, v = p.partition("=")
                    # "=" only names a parameter when it comes before any nested template or link
                    if eq and "{{" not in k and "[[" not in k and "<" not in k:
                        params.append((k.strip(), v.strip()))
                    else:
                        params.append((None, p.strip()))
                return name, params, m.end()
        elif tok == "|" and depth == 1:
            pieces.append(text[last:m.start()])
            last = m.end()
    return None


def key(name):
    """Parameter names are written many ways (national_caps1, nationalcaps1, National caps1): one spelling for all."""
    return re.sub(r"[\s_\-]+", "", name).lower()


def find_templates(text, name_rx):
    """Every template whose name matches name_rx, outermost first: [(name, {key: value}, start, end)]."""
    out, pos = [], 0
    rx = re.compile(r"\{\{\s*(?:template\s*:\s*)?(?=(?:" + name_rx + r"))", re.I)
    while True:
        m = rx.search(text, pos)
        if not m:
            return out
        t = read_template(text, m.start())
        if not t:                                     # never closes: try to end it at a line holding only "}}"
            stop = text.find("\n}}", m.start())
            t = read_template(text[:stop + 3], m.start()) if stop > 0 else None
            if not t:
                pos = m.end()
                continue
        name, params, end = t
        d, n = {}, 0
        for k, v in params:
            if k is None:
                n += 1
                k = str(n)
            k = key(k)
            if v or k not in d:                       # the last value wins, but an empty repeat doesn't erase a real one
                d[k] = v
        out.append((re.sub(r"\s+", " ", name.replace("_", " ")).strip(), d, m.start(), end))
        pos = end


def boxes_around(text, start, end):
    """The values of the infoboxes that text[start:end] stands in, the nearest first: a footballer who became a president has his career in a box within a box."""
    out = {}
    for m in reversed(list(re.finditer(r"\{\{\s*infobox\b", text[:start], re.I))):
        t = read_template(text, m.start())
        if t and t[2] >= end:
            for k, v in t[1]:
                if k and v and "{{infobox" not in re.sub(r"\s", "", v[:40]).lower():
                    out.setdefault(key(k), v)
    return out


# ---------- text ----------
_KEEP_FIRST = {"nowrap", "nobold", "small", "smaller", "abbr", "big", "larger", "nobr", "no wrap", "resize", "normal", "noitalic", "nobreak", "center", "allow wrap", "wrap", "midsize", "sort", "tooltip", "bold", "italic correction", "nowr"}
_LISTS = {"ubl", "unbulleted list", "hlist", "flatlist", "plainlist", "br entries", "bulleted list", "plain list", "flat list", "ublist", "ubli", "br list", "unbulleted", "cslist", "comma separated entries", "blist", "collapsible list", "br separated entries", "brentries"}
_DASH = {"snd", "spnd", "ndash", "en dash", "–", "spaced ndash", "spaced en dash", "dash", "endash", "nsndns", "spndash", "snds", "mdash", "em dash"}
_SPACE = {"nbsp", "spaces", "space", "pad", "thinsp", "thin space", "sp", "break", "br", "clear", "ns"}


def _one(name, params):
    n = re.sub(r"\s+", " ", name.replace("_", " ")).strip().lower()
    pos = [v for k, v in params if k is None or re.fullmatch(r"\d+", k)]
    if n in _KEEP_FIRST:
        if n == "sort" and len(pos) > 1:
            return pos[1]
        if n == "resize" and len(pos) > 1:
            return pos[1]
        return pos[0] if pos else ""
    if n in _LISTS:
        vals = pos if pos else [v for k, v in params if v and not re.search(r"style|class|title|indent|framestyle", k or "", re.I)]
        return "\n".join(re.sub(r"^\s*[*#]+\s*", "", ln) for v in vals for ln in v.split("\n"))
    if n in _DASH:
        return "–"
    if n in _SPACE:
        return "\n" if n in ("break", "br", "clear") else " "
    if n in ("circa", "c.", "ca", "circa.", "c"):
        return "c. " + " – ".join(pos[:2])
    if n in ("lang", "langx") and len(pos) > 1:
        return pos[1]
    if n.startswith("lang-") and pos:
        return pos[0]
    if n in ("sortname", "sort name", "sn") and len(pos) > 1:
        return f"{pos[0]} {pos[1]}"
    if n in ("nihongo", "transl", "transliteration", "transl.") and pos:
        return pos[0] if n == "nihongo" else pos[-1]
    if n in ("ill", "interlanguage link", "interlanguage link multi", "link-interwiki", "illm", "ill-wd2"):
        return _ill_label(dict(params)) or (pos[0] if pos else "")
    if n in ("flag", "flagu", "flagcountry", "flag decoration name", "country", "fb", "fbu", "fbw", "fb-rt", "flagg") and pos:
        return pos[0]
    if n in ("!", "pipe"):
        return "|"
    if n in ("=",):
        return "="
    if n in ("'", "'s", "’"):
        return "'s" if n == "'s" else "'"
    if n in ("start date", "start date and age", "start-date", "start-date and age", "start date and years ago", "end date", "end date and age", "film date", "date", "start and end dates", "founded date and age", "foundation date and age", "sda", "eda", "start year", "start year and age", "start and end date", "startdate", "startdate and age", "enddate"):
        return "/".join(p for p in pos[:3] if p)
    if n in ("birth date", "birth date and age", "death date", "death date and age", "birth year and age", "birth-date", "birth-date and age", "dob", "bda", "dda", "bya", "dya", "birthdate and age", "birth year", "death year", "death year and age"):
        return "/".join(p for p in pos[:3] if p)
    if n in ("url", "official url", "official website") and pos:
        return pos[0]
    if n in ("formatnum", "val", "number", "gaps", "fmt") and pos:
        return pos[0]
    if m := re.match(r"(?:formatnum|lc|uc|lcfirst|ucfirst)\s*:\s*(.+)", name, re.S | re.I):      # {{formatnum: 61905}}
        return m.group(1)
    if n in ("convert", "cvt") and pos:
        return " ".join(pos[:2])
    if n in ("height",):
        return " ".join(f"{v} {k}" for k, v in params if k in ("m", "cm", "ft", "in", "meters", "feet", "inches"))
    if n in ("frac", "fraction") and pos:
        return pos[0]
    return ""


def expand(text, depth=0):
    """Replace templates with the text they show (or nothing), innermost first."""
    if "{{" not in text or depth > 8:
        return text
    out, pos = [], 0
    while True:
        i = text.find("{{", pos)
        if i < 0:
            out.append(text[pos:])
            break
        t = read_template(text, i)
        if not t:
            out.append(text[pos:i])
            pos = i + 2
            continue
        name, params, end = t
        out.append(text[pos:i])
        out.append(expand(_one(name, params), depth + 1))
        pos = end
    return "".join(out)


_TAG_BREAK = re.compile(r"<\s*/?\s*br\s*/?\s*>|</?(?:p|li|ul|ol|div)\b[^>]*>", re.I)
_TAG = re.compile(r"</?[a-zA-Z][^<>]*>")
_EXT = re.compile(r"\[(?:https?:)?//[^\s\]]+\s*([^\]]*)\]")


def plain(text, keep_lines=False):
    """What a reader sees: links become their label, templates their text, tags and quote marks go."""
    t = expand(strip_noise(text or ""))
    t = LINK.sub(lambda m: (m.group(2) if m.group(2) else m.group(1).lstrip(":")), t)       # before the line breaks: [[Northern Premier League|Northern<br>Premier]]
    t = _TAG_BREAK.sub("\n", t)
    t = _TAG.sub("", t)
    t = _EXT.sub(r"\1", t)
    t = re.sub(r"'{2,}", "", t)
    t = html.unescape(t).replace("\u00a0", " ").replace("\u200e", "").replace("\u200b", "").replace("\u00ad", "").replace("\ufeff", "")
    if keep_lines:
        return "\n".join(x for x in (re.sub(r"[ \t]+", " ", ln).strip(" *#;:") for ln in t.split("\n")) if x)
    return re.sub(r"\s+", " ", t).strip()


_NEXT = re.compile(r"(?:^|\s+)(?:[A-Za-z][A-Za-z_]*\s+=\s|[A-Za-z]+_[a-z_]+\s*=).*$", re.S)       # "Ruiru Education = St George": the stroke before the next line of the box was forgotten
_DIRT = re.compile(r"[{}\[\]|<>\u200a\u200b\ufeff\u00a0]|''|\s\s|^[\s,;:/–—-]|[\s,;:/–—-]$|^\W+$")


def neat(text, name=False):
    """A text as it goes into the database, without what a broken link, a flag or a cut-off list left behind. None when nothing readable remains; a person's name needs a letter."""
    if "=" in text:
        text = _NEXT.sub("", text)
    if _DIRT.search(text):
        t = re.sub(r"^\d+px\|\w+ ", "", text)             # "20px|Chile Arturo Vidal"
        t = re.sub(r"(?<=\w)\s*\[[^\[\]]*\]$", "", t)     # "Sun Jihai [孙继海]"
        t = re.sub(r"\[\[[^\[\]|]*\|", "", t)             # "[[Kingdom of Yugoslavia|Kingdom of Serbs, Croats and Slovenes]": the end of the link is missing
        t = re.sub(r"\s*\|\s*", ", ", re.sub(r"[{}\[\]<>]+|''+", "", t))
        text = re.sub(r"[\s\u200a\u200b\ufeff]+", " ", t).strip(" ,;:/–—-")
    return text if re.search(r"[^\W\d_]" if name else r"\w", text) else None


def title_of(target):
    """A link target as an article title: no section, spaces for underscores, first letter upper-case."""
    t = html.unescape(target).replace("_", " ").split("#")[0]
    t = re.sub(r"\s+", " ", t).strip().lstrip(":").strip()
    return t[:1].upper() + t[1:] if t else ""


def _ill_label(d):
    """What {{ill|Myongji University|ko|명지대학교|lt=…}} shows. "display=1" is a switch, not a label."""
    return d.get("lt") or (x if (x := (d.get("display") or "").strip()).lower() not in ("1", "y", "yes", "true", "on", "force") else None) or None


def links(text):
    """[(article title, label)] for every article link, including {{ill|…}} links; files and categories are left out."""
    out = []
    t = strip_noise(text or "")
    for m in LINK.finditer(t):
        tgt = title_of(m.group(1))
        if not tgt or re.match(r"(?i)(file|image|category|template|wikipedia|help|portal|wikt|w|d|s|wikidata|[a-z]{2,3}(-[a-z]+)?):", tgt):
            continue
        out.append((tgt, plain(m.group(2) or m.group(1)), m.start()))
    for name, d, s, _ in find_templates(t, r"ill\s*\||interlanguage link|ill-wd2|illm"):
        if d.get("1"):
            out.append((title_of(d["1"]), plain(_ill_label(d) or d["1"]), s))
    if "ortname" in t:                                # {{sortname|Tom|Parker|Tom Parker (footballer)}} is a link too
        for name, d, s, _ in find_templates(t, r"sort ?name\s*\|"):
            shown = f"{plain(d.get('1', ''))} {plain(d.get('2', ''))}".strip()
            if shown and not d.get("nolink"):
                out.append((title_of(d.get("3") or shown + (f" ({d['dab']})" if d.get("dab") else "")), shown, s))
    out.sort(key=lambda x: x[2])
    return [(a, b) for a, b, _ in out]


def categories(text):
    return [title_of(m.group(1)) for m in re.finditer(r"\[\[\s*[Cc]ategory\s*:\s*([^\]|\n]+)(?:\|[^\]\n]*)?\]\]", text)]


# ---------- numbers ----------
def integer(text):
    """First whole number in a cell ('606', '{{0}}5', '1,006', '12 (3)', '37+'), or None ('?', '', '—'). "−34" is None too: those are the goals a goalkeeper let in."""
    t = plain(text)
    if re.match(r"^\s*[(\[]?\s*[-\u2212\u2013\u2012\u2014]\s*\d", t):
        return None
    m = re.search(r"(?<![\d.])(\d{1,3}(?:[,\u202f\u2009 ]\d{3})+|\d+)(?![\d]*\.\d)", t)
    if not m or re.match(r"^\s*\?", t):
        return None
    n = int(re.sub(r"\D", "", m.group(1)))
    return n if n < 10_000_000 else None


# ---------- years ----------
_DASHES = r"[\u2013\u2014\u2012\u2010\u2011\u2212\-~\u2192/]|\bto\b|\buntil\b"
_YEAR = r"(?:1[89]\d\d|20\d\d)"
_NOW = r"(?:present|current|now|date|today|ongoing)"


def years(text):
    """'2003–2004' -> (2003, 2004, False); '2021–' -> (2021, None, True); '1976' -> (1976, 1976, False);
    '2001–2003, 2005' -> (2001, 2005, False). Nothing readable -> (None, None, False)."""
    found = spans(text)
    if not found:
        return None, None, False
    starts = [s for s, _, _ in found if s]
    ends = [e for _, e, _ in found if e]
    is_open = found[-1][2]
    return (min(starts) if starts else None), (None if is_open or not ends else max(ends)), is_open


def spans(text):
    """Every separate stretch of years: '2001–2003, 2005' -> [(2001, 2003, False), (2005, 2005, False)]."""
    t = plain(text)
    t = re.sub(r"(?i)\bc(?:irca|a)?\.?\s*(?=\d)", "", t)
    t = re.sub(r"(\d{4})s\b", r"\1", t)
    t = re.sub(r"(?<![\d.])(?:1[89]|20)(?:\d[?xX]|[?xX]{2})(?![\d?xX])", "????", t)                         # 197?, 19xx, 20??: a year nobody knows
    t = re.sub(r"(?<![\d/.])(?:\d{1,2}[/.])?\d{1,2}[/.](?=(?:1[89]|20)\d\d(?!\d))", "", t)                # 10/1987, 01/10/1987, 08.1994, 01.08.1994
    if not t or not re.search(r"\d{4}", t):
        return []
    # drop months and days: "July 2010 – January 2011"
    t = re.sub(r"(?i)\b(?:\d{1,2}(?:st|nd|rd|th)?\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*(?:\d{1,2},?\s+)?(?=\d{4})", "", t)
    t = re.sub(r"(?i)\b(?:spring|summer|autumn|fall|winter|early|late|mid|season)\b-?\s*", "", t)
    out = []
    rx = re.compile(rf"(?P<a>{_YEAR})(?:\.(?=\s*(?:{_DASHES})))?\s*(?:(?P<d>{_DASHES})\s*(?P<b>{_YEAR}|\d\d(?!\d)|{_NOW}|\?+)?)?|(?P<u>\?+)\s*(?:{_DASHES})\s*(?P<b2>{_YEAR})|(?<!\d)(?:^|\s)(?:{_DASHES})\s*(?P<b3>{_YEAR})", re.I)
    for m in rx.finditer(t):
        if m.group("a"):
            a = int(m.group("a"))
            if not m.group("d"):
                out.append((a, a, False))
                continue
            b = m.group("b")
            if not b:
                out.append((a, None, True))
            elif b[0] == "?":
                out.append((a, None, False))
            elif re.fullmatch(_NOW, b, re.I):
                out.append((a, None, True))
            elif len(b) == 2:
                e = a // 100 * 100 + int(b)
                if e < a:                             # 1999–01 ends in 2001; "2012-05" is a month, not a year
                    e = e + 100 if a % 100 >= 85 else a
                out.append((a, e, False))
            else:
                out.append((a, int(b), False))
        elif m.group("b2") or m.group("b3"):
            out.append((None, int(m.group("b2") or m.group("b3")), False))
    return out


# ---------- dates ----------
MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9


def _iso(y, m=None, d=None):
    try:
        y = int(y)
        m = int(m) if m else None
        d = int(d) if d else None
    except (TypeError, ValueError):
        return None
    if not 1000 < y < 2100:
        return None
    if m and not 1 <= m <= 12:
        return None
    if d and not 1 <= d <= [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][(m or 1) - 1]:
        return None
    if m and d:
        return f"{y:04d}-{m:02d}-{d:02d}", "day"
    if m:
        return f"{y:04d}-{m:02d}-01", "month"
    return f"{y:04d}-01-01", "year"


DATE_BOX = r"(?:birth|death|b-da|bda|bya|dob|dda|dya|sda|eda|start|end|d-da|foundation|founded|date)"


def dates(text):
    """Every date in a field, in the order it is written: '1921 (as NK Pomorac); November 2014 (as NK Pomorac 1921)' -> [('1921-01-01', 'year'), ('2014-11-01', 'month')]."""
    t, parts, last = strip_noise(text or ""), [], 0
    split = lambda s: re.split(r"[\n;()]|,(?!\s*\d{4}\b)|\band\b|\bas\b", plain(s, keep_lines=True))
    for _, _, a, b in find_templates(t, DATE_BOX):
        parts += [*split(t[last:a]), t[a:b]]
        last = b
    found = [date(p) for p in parts + split(t[last:])]
    return list(dict.fromkeys(r for r in found if r[0] and 1840 <= int(r[0][:4]) <= 2030))


def date(text, which=0):
    """(ISO date, 'day'|'month'|'year') or (None, None). which=1 reads the second date of {{death date and age|…}} (the birth)."""
    t = strip_noise(text or "")
    for name, d, _, _ in find_templates(t, DATE_BOX):
        n = name.lower()
        pos = [plain(d[str(i)]) for i in range(1, 9) if str(i) in d]
        nums = [p for p in pos if re.fullmatch(r"\d{1,4}", p)]
        if len(nums) == len(pos) and nums:
            block = nums[which * 3:which * 3 + 3]
            if block and len(block[0]) == 4:
                r = _iso(*block)
                if r:
                    return r
        if pos:
            r = date_text(pos[which] if len(pos) > which else "")
            if r[0]:
                return r
        if "based on age" in n and pos:
            return None, None
    return date_text(plain(t)) if which == 0 else (None, None)


def date_text(t):
    """'24 June 1987', 'June 24, 1987', '1987-06-24', 'June 1987', '1987'"""
    t = t.strip()
    m = re.search(r"\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})\b", t)
    if m and (r := _iso(*m.groups())):
        return r
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]{3,9})\.?,?\s+(\d{4})\b", t)
    if m and m.group(2).lower() in MONTHS and (r := _iso(m.group(3), MONTHS[m.group(2).lower()], m.group(1))):
        return r
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", t)
    if m and m.group(1).lower() in MONTHS and (r := _iso(m.group(3), MONTHS[m.group(1).lower()], m.group(2))):
        return r
    m = re.search(r"(?<![\d.])(?:(\d{1,2})\.\s?)?(\d{1,2})\.\s?(\d{4})\b", t)                      # 01.07.1994, 07.1994
    if m and (r := _iso(m.group(3), m.group(2), m.group(1))):
        return r
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{4})\b", t)
    if m and m.group(1).lower() in MONTHS and (r := _iso(m.group(2), MONTHS[m.group(1).lower()])):
        return r
    m = re.search(r"\b(1[0-9]\d\d|20\d\d)\b", t)
    if m and (r := _iso(m.group(1))):
        return r
    return None, None


# ---------- height ----------
def height_cm(text):
    """Centimetres from {{height|m=1.70}}, '1.70 m', '183 cm', '6 ft 1 in', 5'11\". Out-of-range values are dropped."""
    t = strip_noise(text or "")
    val = None
    for name, d, _, _ in find_templates(t, r"height|convert|cvt|infobox person/height"):
        n = name.lower()
        num = lambda k: float(m.group()) if (m := re.search(r"\d+(?:\.\d+)?", plain(d.get(k, "")))) else None
        if n.startswith("height") or n.startswith("infobox"):
            m_, cm, ft, inch = num("m") or num("meters"), num("cm"), num("ft") or num("feet"), num("in") or num("inches") or 0
            if m_:
                val = m_ * 100
            elif cm:
                val = cm
            elif ft:
                val = ft * 30.48 + inch * 2.54
        else:
            a, unit = num("1"), plain(d.get("2", "")).lower()
            if a and unit in ("m", "metre", "metres"):
                val = a * 100
            elif a and unit == "cm":
                val = a
            elif a and unit in ("ft", "foot", "feet"):
                val = a * 30.48 + (num("3") or 0) * 2.54
            elif a and unit in ("ftin", "ft in"):
                val = a * 30.48
        if val:
            break
    if val is None:
        p = plain(t).replace(",", ".")
        if m := re.search(r"\b([12]\.\d{1,3})\s*(?:m\b|metres|meters|$|\()", p):
            val = float(m.group(1)) * 100
        elif m := re.search(r"\b(1\d\d|2[0-2]\d)\s*cm", p):
            val = float(m.group(1))
        elif m := re.search(r"\b([4-7])\s*(?:ft|feet|foot|'|\u2032|\u2019)\.?\s*(\d{1,2}(?:\.\d+)?)?\s*(?:(\u00bd|1/2))?", p):
            val = int(m.group(1)) * 30.48 + (float(m.group(2)) if m.group(2) else 0) * 2.54 + (1.27 if m.group(3) else 0)
        elif m := re.search(r"\b([12]\.\d\d)\b", p):
            val = float(m.group(1)) * 100
    return round(val) if val and 140 <= val <= 215 else None
