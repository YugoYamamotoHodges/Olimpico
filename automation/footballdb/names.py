"""Comparing names. fold() removes case, accents and punctuation; norm() is exactly the rule the game uses on answers."""
import difflib
import re
import unicodedata

SPECIAL = {"ø": "o", "ł": "l", "ß": "ss", "æ": "ae", "œ": "oe", "đ": "d", "ð": "d", "þ": "th", "ı": "i", "ħ": "h", "ə": "a", "ŋ": "n", "ɑ": "a"}
STRIP = {"fc", "afc", "cf", "sc", "the", "vs", "v", "versus"}


def fold(s):
    s = "".join(SPECIAL.get(c, c) for c in str(s or "").lower())
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    s = re.sub(r"['’‘`´ʻʼ.]", "", s.replace("&", " and "))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def norm(s):
    parts = fold(s).split()
    return " ".join([w for w in parts if w not in STRIP] or parts)


def spelt_alike(a, b):
    """Two folded names that may be one person's: "yuriy krasnozhan" and "yuri krasnozhan", "pepe bordalas" and "jose bordalas"."""
    a, b = a.split(), b.split()
    if not a or not b:
        return False
    like = lambda x, y: difflib.SequenceMatcher(None, x, y).ratio()
    first, last = like(a[0], b[0]), like(a[-1], b[-1])
    return last >= 0.9 or last >= 0.75 and (a[0][0] == b[0][0] or first >= 0.5) or last >= 0.7 and first >= 0.6
