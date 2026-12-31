"""Comparing names. fold() removes case, accents and punctuation; norm() is exactly the rule the game uses on answers."""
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
