"""The names Wikipedia's football templates go by, including older names that still work and that real clubs still use
("Football club infobox", "Infobox footballer", "Brazil football club season" …). Every reader takes its names from here,
so a page is never missed by one step and found by another.
"""
import re

_S = r"[ _]+"
PERSON_BOX = (r"infobox" + _S + r"(?:football|soccer)" + _S + r"(?:biography(?:" + _S + r"2)?|player|manager)\b|infobox" + _S + r"footballer\b"
              r"|football" + _S + r"(?:biography\b|(?:player|manager)" + _S + r"infobox)|infobox" + _S + r"fu(?:ß|ss)ballspieler")
CLUB_BOX = (r"infobox" + _S + r"(?:association" + _S + r")?(?:football|soccer)" + _S + r"club(?:[ _]*\d)?\s*(?=[|\n<}])"
            r"|infobox" + _S + r"football" + _S + r"team\s*(?=[|\n<}])|football" + _S + r"club" + _S + r"infobox|infobox" + _S + r"college" + _S + r"soccer" + _S + r"team\s*(?=[|\n<}])")
NATIONAL_BOX = (r"infobox" + _S + r"(?:women's" + _S + r")?national" + _S + r"(?:under-\d\d" + _S + r")?(?:football|soccer)" + _S + r"team\s*(?=[|\n<}])"
                r"|infobox" + _S + r"official" + _S + r"football" + _S + r"team|(?:european" + _S + r"national" + _S + r"under-\d\d|national)" + _S + r"football" + _S + r"team\s*(?=[|\n<}])")
VENUE_BOX = r"infobox" + _S + r"(?:stadium|venue|(?:football|soccer)" + _S + r"stadium|sports?" + _S + r"(?:cent(?:re|er)|complex))\s*(?=[|\n<}])"
SEASON_BOX = r"infobox" + _S + r"(?:football|soccer)" + _S + r"club" + _S + r"season|brazil" + _S + r"football" + _S + r"club" + _S + r"season2?"
CUP_BOX = (r"infobox" + _S + r"(?:international" + _S + r"football" + _S + r"(?:competition|tournament)|(?:football|soccer)" + _S + r"tournament(?:" + _S + r"season)?|(?:football|soccer|sports)" + _S + r"league(?:" + _S + r"season)?"
           r"|football" + _S + r"(?:competition|match|country" + _S + r"season)|soccer" + _S + r"match|sports" + _S + r"award|a" + _S + r"league|major" + _S + r"league" + _S + r"soccer)\s*(?=[|\n<}])")

KIND = re.compile(r"\{\{\s*(?:template\s*:\s*)?(?:" + "|".join(f"(?P<{k}>{rx})" for k, rx in (
    ("person", PERSON_BOX), ("season", SEASON_BOX), ("club", CLUB_BOX), ("national", NATIONAL_BOX), ("venue", VENUE_BOX), ("competition", CUP_BOX))) + ")", re.I)
LEAGUE_CODES = re.compile(r"^Template:(?:[A-Z]{2,4}Ls|KVXs)$")        # {{ENGLs|PL}}: league codes used by the '… football updater' templates


def kinds(text):
    """Which of the football infoboxes a page has."""
    return {m.lastgroup for m in KIND.finditer(text)}
