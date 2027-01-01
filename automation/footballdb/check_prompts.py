"""Check the database against prompts that were already played.

usage: python check_prompts.py football.db prompts.json [--only TEXT] [--show 12] [--json out.json]

prompts.json: [{"id": ..., "q": "Name a player who has played for ...", "answers": [["Name", tier, "alias", ...], ...]}, ...]

Every prompt the tables can answer is turned into a query. The report shows, for each prompt, the published answers the database misses
and the players the database adds. Keep the output private: it contains answers.
"""
import argparse
import json
import re
import sys
from collections import Counter

import db
from names import fold, norm

COUNTRY = {"the United States": "United States", "USMNT": "United States", "the Netherlands": "Netherlands", "Ivory Coast": "Ivory Coast"}
DEMONYM = {"Brazilian": "Brazil", "Argentine": "Argentina", "Dutch": "Netherlands", "American": "United States", "Spanish": "Spain", "English": "England", "French": "France", "German": "Germany", "Italian": "Italy", "Portuguese": "Portugal"}
LEAGUE = {"Premier League": "Premier League", "La Liga": "La Liga", "Serie A": "Serie A", "Bundesliga": "Bundesliga", "Ligue 1": "Ligue 1", "Eredivisie": "Eredivisie", "Portugal's Primeira Liga": "Primeira Liga", "MLS": "Major League Soccer"}
POSITION = {"goalkeeper": "Goalkeeper", "defender": "Defender", "midfielder": "Midfielder", "forward": "Forward"}


class Asker:
    """Turns the words of a prompt into a query."""

    def __init__(self, path):
        self.con = db.read_only(path)
        self.con.create_function("fold", 1, fold, deterministic=True)
        self._team = {}

    def team(self, name, kind="club"):
        name = name.strip()
        k = (name, kind)
        if k not in self._team:
            types = "('club')" if kind == "club" else "('national')"
            q = f"""SELECT t.team_id FROM teams t WHERE t.team_type IN {types} AND (t.search_name = ? OR t.name = ? OR t.wikipedia_title = ?
                    OR EXISTS (SELECT 1 FROM team_names n WHERE n.team_id = t.team_id AND n.name = ?)) ORDER BY t.languages DESC LIMIT 1"""
            r = self.con.execute(q, (norm(name), name, name, name)).fetchone()
            self._team[k] = r[0] if r else None
        return self._team[k]

    def nation(self, name):
        return self.team(COUNTRY.get(name, name), "national")

    def league(self, name):
        name = LEAGUE.get(name, name)
        r = self.con.execute("SELECT competition_id FROM competitions WHERE name = ? ORDER BY (transfermarkt_id IS NOT NULL) DESC, tier LIMIT 1", (name,)).fetchone()
        return r[0] if r else None

    PLAYED = "SELECT player_id FROM player_teams WHERE team_id = {t} AND has_played IS NOT 0"

    def since(self, t, year):
        """Played for the team in or after a year: from the season rows when there are any, else from the dates of the spell."""
        return f"""SELECT pt.player_id FROM player_teams pt WHERE pt.team_id = {t} AND pt.has_played IS NOT 0 AND (pt.last_year IS NULL AND (pt.is_current = 1 OR pt.first_year >= {year} - 1) OR pt.last_year >= {year})
                   AND NOT EXISTS (SELECT 1 FROM player_seasons s WHERE s.player_id = pt.player_id AND s.team_id = {t} GROUP BY s.player_id HAVING max(CASE WHEN coalesce(s.all_appearances, s.league_appearances, 1) > 0 THEN s.start_year END) < {year} - 1 AND max(s.start_year) >= coalesce(pt.last_year, 9999) - 1)"""

    def query(self, q):
        """Returns (kind, SQL that yields ids) or None when these tables can't answer it."""
        t, n, L = self.team, self.nation, self.league
        m = re.match(r"Name a player who has played for both (.+?) and (.+?)(?: since (\d{4}))?$", q)
        if m:
            a, b, y = t(m[1]), t(m[2]), m[3]
            if a and b:
                return "player", f"{self.since(a, y)} INTERSECT {self.since(b, y)}" if y else f"{self.PLAYED.format(t=a)} INTERSECT {self.PLAYED.format(t=b)}"
        m = re.match(r"Name a player who has played in both (.+?) and (?:the )?(.+?)(?: since (\d{4}))?(?: and for (.+))?$", q)
        if m:
            a, b, y = L(re.sub("^the ", "", m[1])), L(m[2]), int(m[3] or 1900)
            if a and b:
                s = "SELECT player_id FROM player_leagues WHERE league_id = {l} AND last_season >= {y}"
                sql = f"{s.format(l=a, y=y - 1)} INTERSECT {s.format(l=b, y=y - 1)}"
                if m[4] and t(m[4]):
                    sql += f" INTERSECT {self.PLAYED.format(t=t(m[4]))}"
                return "player", sql
        m = re.match(r"Name an? (goalkeeper|defender|midfielder|forward) who has played for (.+?)(?: since (\d{4}))?(?: and was born in (\d{4}) or later)?$", q)
        if m and " or " not in m[2]:
            x = n(m[2]) or t(m[2])
            if x:
                sql = self.since(x, m[3]) if m[3] else self.PLAYED.format(t=x)
                return "player", f"SELECT player_id FROM player_positions WHERE position = '{POSITION[m[1]]}' AND player_id IN ({sql})" + (f" AND player_id IN (SELECT player_id FROM players WHERE date_of_birth >= '{m[4]}')" if m[4] else "")
        m = re.match(r"Name an? (\w+)(?: player)? who has played for (.+?)(?: since (\d{4}))?$", q)
        if m and m[1] in DEMONYM and " or " not in m[2]:
            x = t(m[2])
            c = self.con.execute("SELECT country_id FROM countries WHERE name = ?", (DEMONYM[m[1]],)).fetchone()
            if x and c:
                return "player", f"SELECT player_id FROM player_nationalities WHERE country_id = {c[0]} AND player_id IN ({self.since(x, m[3] or 1900)})"
        m = re.match(r"Name a player who has played for (.+?)(?: since (\d{4}))?$", q)
        if m and " or " not in m[1]:
            x = t(m[1])
            if x:
                return "player", self.since(x, m[2]) if m[2] else self.PLAYED.format(t=x)
        m = re.match(r"Name someone who (?:has )?managed (.+?)$", q)
        if m and t(m[1]):
            return "manager", f"SELECT manager_id FROM manager_spells WHERE team_id = {t(m[1])}"
        m = re.match(r"Name a player from (.+?)'s? (\d{4}) (World Cup|Copa América)-winning squad$", q) or re.match(r"Name a player from (.+?)'s? (Euro) (\d{4})-winning squad$", q)
        if m and n(m[1]):
            name = f"{m[2]} FIFA World Cup" if m[3] == "World Cup" else f"UEFA Euro {m[3]}" if m[2] == "Euro" else f"{m[2]} Copa América"
            return "player", f"SELECT player_id FROM tournament_squads WHERE team_id = {n(m[1])} AND tournament = '{name}'"
        m = re.match(r"Name a player from (.+?)'s? (\d{4})[–-](\d\d) .*$", q)
        if m and t(m[1]):
            return "player", f"SELECT player_id FROM season_squads WHERE team_id = {t(m[1])} AND start_year = {m[2]} AND length(season) = 7"
        m = re.match(r"Name a player who first played for (.+?) in the (\d{4})s$", q)
        if m and t(m[1]):
            return "player", f"SELECT player_id FROM player_teams WHERE team_id = {t(m[1])} AND has_played IS NOT 0 AND first_year BETWEEN {m[2]} AND {int(m[2]) + 9}"
        m = re.match(r"Name a player who made his (.+?) debut in the (\d{4})s$", q)
        if m and n(m[1]):
            return "player", f"SELECT player_id FROM player_teams WHERE team_id = {n(m[1])} AND has_played IS NOT 0 AND first_year BETWEEN {m[2]} AND {int(m[2]) + 9}"
        m = re.match(r"Name a player with (\d+) or more (appearances|caps) for (.+?) \((?:joined|debut) (\d{4}) or later\)$", q)
        if m:
            x = t(m[3]) if m[2] == "appearances" else n(m[3])
            if x:
                return "player", f"SELECT player_id FROM player_teams WHERE team_id = {x} AND coalesce(all_appearances, league_appearances) >= {m[1]} AND first_year >= {m[4]}"
        m = re.match(r"Name a player who scored (\d+) or more goals for (.+?) \(debut (\d{4}) or later\)$", q)
        if m and n(m[2]):
            return "player", f"SELECT player_id FROM player_teams WHERE team_id = {n(m[2])} AND league_goals >= {m[1]} AND first_year >= {m[3]}"
        m = re.match(r"Name an? (.+?) player with an? (\w) in their name, since (\d{4})$", q)
        if m and t(m[1]):
            return "player", f"SELECT player_id FROM players WHERE instr(search_name, '{m[2].lower()}') > 0 AND player_id IN ({self.since(t(m[1]), m[3])})"
        m = re.match(r"Name a Premier League player whose surname starts with (\w)$", q)
        if m:
            return "player", f"SELECT player_id FROM players WHERE fold(last_name) LIKE '{m[1].lower()}%' AND player_id IN (SELECT player_id FROM player_leagues WHERE league_id = {L('Premier League')})"
        m = re.match(r"Name a club (.+?) played for$", q)
        if m:
            p = self.con.execute("SELECT player_id FROM players WHERE search_name = ? ORDER BY languages DESC LIMIT 1", (norm(m[1]),)).fetchone()
            if p:
                return "team", f"SELECT team_id FROM player_teams JOIN teams USING (team_id) WHERE player_id = {p[0]} AND team_type = 'club' AND has_played IS NOT 0"
        m = re.match(r"Name a (?:club|team) (.+?) has managed$", q)
        if m:
            p = self.con.execute("SELECT manager_id FROM managers WHERE search_name = ? ORDER BY languages DESC LIMIT 1", (norm(m[1]),)).fetchone()
            if p:
                return "team", f"SELECT team_id FROM manager_spells WHERE manager_id = {p[0]}"
        m = re.match(r"Name a football stadium that holds ([\d,]+) or more$", q)
        if m:
            return "stadium", f"SELECT stadium_id FROM stadiums WHERE capacity_most >= {m[1].replace(',', '')} AND is_open = 1 AND stadium_id IN (SELECT stadium_id FROM team_stadiums)"
        m = re.match(r"Name a football club founded before (\d{4})$", q)
        if m:
            return "team", f"SELECT team_id FROM teams WHERE team_type = 'club' AND founded < '{m[1]}'"
        m = re.match(r"Name the home ground of a (\d{4})[–-]\d\d Premier League club$", q)
        if m:
            return "stadium", f"SELECT stadium_id FROM teams WHERE stadium_id IS NOT NULL AND team_id IN (SELECT team_id FROM team_seasons WHERE start_year = {m[1]} AND league_id = {L('Premier League')})"
        m = re.match(r"Name a (?:(\d{4})[–-]\d\d|club in the (\d{4})[–-]\d\d) Premier League or EFL(?: club with “(.+)” in its name)?$", q)
        if m:
            ls = ", ".join(str(L(x)) for x in ("Premier League", "EFL Championship", "EFL League One", "EFL League Two"))
            return "team", f"SELECT team_id FROM teams WHERE team_id IN (SELECT team_id FROM team_seasons WHERE start_year = {m[1] or m[2]} AND league_id IN ({ls}))" + (f" AND name LIKE '%{m[3]}%'" if m[3] else "")
        m = re.match(r"Name an MLS club, past or present$", q)
        if m:
            return "team", f"SELECT team_id FROM team_seasons WHERE league_id = {L('MLS')}"
        m = re.match(r"Name a club that has played in Brazil's Série A$", q)
        if m:
            return "team", f"SELECT team_id FROM team_seasons WHERE league_id = {L('Campeonato Brasileiro Série A')}"
        m = re.match(r"Name an? (\w+) who has played for (.+?) or (.+?) since (\d{4})$", q)
        if m and t(m[2]) and t(m[3]) and (m[1] in POSITION or m[1] in DEMONYM):
            who = f"SELECT player_id FROM player_positions WHERE position = '{POSITION[m[1]]}'" if m[1] in POSITION else f"SELECT player_id FROM player_nationalities JOIN countries USING (country_id) WHERE name = '{DEMONYM[m[1]]}'"
            return "player", f"{who} INTERSECT SELECT player_id FROM ({self.since(t(m[2]), m[4])} UNION {self.since(t(m[3]), m[4])})"
        # a college without a page has no country: then the player's own country speaks (most of them are universities in Japan)
        college = ("SELECT player_id FROM player_youth_spells LEFT JOIN teams USING (team_id) LEFT JOIN countries USING (country_id) WHERE is_college = 1 AND (countries.name = 'United States' OR team_id IS NULL AND player_id NOT IN "
                   "(SELECT player_id FROM player_nationalities JOIN countries USING (country_id) WHERE name IN ('Japan', 'South Korea')))")
        england, usa = f"SELECT player_id FROM player_leagues WHERE league_id = {L('Premier League')}", self.PLAYED.format(t=n("USMNT"))
        for words, sql in (("Name a Premier League player who played US college soccer", f"{england} INTERSECT {college}"), ("Name a player who has played in the Premier League and NCAA Division I", f"{england} INTERSECT {college}"),
                           ("Name a USMNT player who has played in the Premier League", f"{england} INTERSECT {usa}"), ("Name a pro player who played US college soccer", college),
                           ("Name a USMNT player (debut 1990 or later) who played college soccer in the US", f"{usa} AND first_year >= 1990 INTERSECT {college}"),
                           ("Name a goalkeeper who has scored a goal in a professional match", "SELECT player_id FROM players JOIN player_teams USING (player_id) WHERE position = 'Goalkeeper' AND (league_goals > 0 OR all_goals > 0)")):
            if q == words:
                return "player", sql
        m = re.match(r"Name an international footballer who is (\d)\.(\d\d) m .*or shorter$", q)
        if m:
            return "player", f"SELECT player_id FROM players WHERE height_cm <= {m[1] + m[2]} AND player_id IN (SELECT player_id FROM player_teams JOIN teams USING (team_id) WHERE team_type = 'national' AND has_played IS NOT 0)"
        if q == "Name someone who managed Chelsea under Roman Abramovich":
            return "manager", f"SELECT manager_id FROM manager_spells WHERE team_id = {t('Chelsea')} AND start_date < '2022-05' AND coalesce(end_date, '2027') > '2003-07'"
        m = re.match(r"Name a British football ground with “(.+)” in its name$", q)
        if m:
            return "stadium", f"SELECT stadium_id FROM stadiums WHERE country_id IN (SELECT country_id FROM countries WHERE name IN ('England', 'Scotland', 'Wales', 'Northern Ireland')) AND (name LIKE '%{m[1]}%' OR stadium_id IN (SELECT stadium_id FROM stadium_names WHERE name LIKE '%{m[1]}%'))"
        m = re.match(r"Name a football stadium in (.+?), past or present$", q)
        if m:
            return "stadium", f"SELECT stadium_id FROM stadiums WHERE city LIKE '%{m[1]}%' OR metro_city LIKE '%{m[1]}%'"
        m = re.match(r"Name a club with (.+?) in its name$", q)
        if m:
            words = re.findall(r"[“\"](.+?)[”\"]", m[1]) or (list("0123456789") if m[1] == "a number" else [])
            if words:
                end = "" if m[1] == "a number" else " "                             # "Saint" is a word of "AS Saint-Étienne" and "St" one of "FC St. Pauli"
                plain = [f"' ' || replace(replace(coalesce({c}, ''), '-', ' '), '.', '') || ' '" for c in ("name", "full_name")]
                return "team", "SELECT team_id FROM teams WHERE team_type = 'club' AND (" + " OR ".join(f"{c} LIKE '%{end}{w}{end}%'" for w in words for c in plain) + ")"
        if q == "Name a national team's nickname":
            return "team", "SELECT team_id FROM teams WHERE team_type = 'national'"
        m = re.match(r"Name a professional soccer player born in (.+)$", q)
        if m:
            return "player", f"SELECT player_id FROM players WHERE birth_place LIKE '%{m[1]}%'"
        return None

    def rows(self, kind, sql):
        """{id: (shown name, {every spelling})}"""
        if kind in ("player", "manager"):
            tab, key = ("players", "player_id") if kind == "player" else ("managers", "manager_id")
            out = {i: (nm, {norm(nm), norm(f or "")}) for i, nm, f in self.con.execute(f"SELECT {key}, known_as, full_name FROM {tab} WHERE {key} IN ({sql})")}
            for i, nm in self.con.execute(f"SELECT player_id, name FROM player_names WHERE player_id IN ({sql})"):
                if i in out:
                    out[i][1].add(norm(nm))
        else:
            tab, key = ("teams", "team_id") if kind == "team" else ("stadiums", "stadium_id")
            out = {i: (nm, {norm(nm), norm(f or "")}) for i, nm, f in self.con.execute(f"SELECT {key}, name, full_name FROM {tab} WHERE {key} IN ({sql})")}
            for i, nm in self.con.execute(f"SELECT {key}, name FROM {tab[:-1]}_names WHERE {key} IN ({sql})"):
                if i in out:
                    out[i][1].add(norm(nm))
        for v in out.values():
            v[1].discard("")
        return out


def compare(answers, rows):
    """Pair published answers with database rows by any shared spelling; surnames only when they fit exactly one row."""
    index = {}
    for i, (_, names) in rows.items():
        for nm in names:
            index.setdefault(nm, set()).add(i)
    hit, missing = set(), []
    for a in answers:
        spell = [norm(a[0])] + [norm(x) for x in a[2:]]
        ids = index.get(spell[0], set())
        for s in spell[1:]:
            if not ids and " " in s:
                ids = index.get(s, set())
        if not ids:
            tail = [i for i, (_, names) in rows.items() if any(set(spell[0].split()) <= set(x.split()) or set(x.split()) <= set(spell[0].split()) and " " in x for x in names)]
            ids = set(tail) if len(tail) == 1 else set()
        if ids:
            hit |= ids
        else:
            missing.append(a)
    return hit, missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("prompts")
    ap.add_argument("--only")
    ap.add_argument("--show", type=int, default=0)
    ap.add_argument("--json")
    a = ap.parse_args()
    ask, tot, skipped, report = Asker(a.db), Counter(), [], []
    for r in json.load(open(a.prompts, encoding="utf8")):
        if a.only and a.only.lower() not in r["q"].lower():
            continue
        x = ask.query(r["q"])
        if not x:
            skipped.append(r["q"])
            continue
        rows = ask.rows(*x)
        hit, missing = compare(r["answers"], rows)
        extra = [rows[i][0] for i in rows if i not in hit]
        tot.update(prompts=1, answers=len(r["answers"]), found=len(r["answers"]) - len(missing), added=len(extra))
        report.append({"id": r["id"], "q": r["q"], "answers": len(r["answers"]), "missing": [m[0] for m in missing], "added": extra})
        print(f"{len(r['answers']):4} published, {len(r['answers']) - len(missing):4} found, {len(missing):3} missing, {len(extra):4} added | {r['q']}")
        if a.show:
            if missing:
                print("       missing:", "; ".join(m[0] for m in missing[:a.show]))
            if extra:
                print("       added:  ", "; ".join(extra[:a.show]))
    print(dict(tot), f"| not a question for these tables: {len(skipped)}")
    if a.json:
        json.dump({"report": report, "skipped": skipped}, open(a.json, "w", encoding="utf8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(main())
