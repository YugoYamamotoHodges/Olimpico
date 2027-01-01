"""The last touches before the database is closed: numbers given in an earlier build are kept, and corrections made by hand go in.

corrections.csv has one correction per line and can be edited in Excel (save as "CSV UTF-8"):
    table_name,row_key,field,value,reason,made_on
    players,615,date_of_birth,1987-06-24,club website,2027-01-03
    player_teams,615/7156,league_appearances,520,https://…,2027-01-03
    player_teams,615/1130849,DELETE,,never signed: trial only,2027-01-03
    player_teams,615/7156,ADD,first_year=2004; last_year=2021,https://…,2027-01-03
row_key is the table's key, its parts joined with "/". An empty value clears the field.
"""
import csv
import os
import re

import db

PEOPLE = {"player_id", "manager_id"}
TEAMS = {"team_id", "parent_team_id", "lineage_id", "current_team_id", "national_team_id", "club_id"}
GROUNDS = {"stadium_id"}
COMPETITIONS = {"competition_id", "league_id"}
GROUPS = [(PEOPLE, ("players", "managers"), "player_id"), (TEAMS, ("teams",), "team_id"), (GROUNDS, ("stadiums",), "stadium_id"), (COMPETITIONS, ("competitions",), "competition_id")]


def keep_ids(con, previous):
    """An id never changes once given. When a page has since been linked to Wikidata (or its entry was merged), it keeps the number it had in the previous build."""
    con.execute("ATTACH DATABASE ? AS old", (db.address(previous),))
    moved = {}
    for columns, tables, _ in GROUPS:
        change, now, before = {}, set(), {}
        for t in tables:
            key = "manager_id" if t == "managers" else db.keys()[t][0]
            now |= {i for (i,) in con.execute(f"SELECT {key} FROM {t}")}
            marks = [c for c in ("wikipedia_title", "wikidata_id", "transfermarkt_id") if c in dict(db.tables())[t]]
            for mark in marks:                         # the page title first, then Wikidata's number, then Transfermarkt's
                same = " AND coalesce(substr(o.date_of_birth, 1, 4) = substr(n.date_of_birth, 1, 4), 1)" if columns is PEOPLE else ""      # a title can pass to a namesake
                for new, was in con.execute(f"SELECT n.{key}, o.{key} FROM {t} n JOIN old.{t} o ON o.{mark} = n.{mark} WHERE n.{mark} IS NOT NULL{same}"):
                    before.setdefault(new, was)
        for new, was in before.items():
            if new != was and was not in now and was not in change.values():
                change[new] = was
        if change:
            con.execute("CREATE TEMP TABLE IF NOT EXISTS moved (new INTEGER PRIMARY KEY, was INTEGER)")
            con.execute("DELETE FROM moved")
            con.executemany("INSERT INTO moved VALUES (?, ?)", change.items())
            for t, cols in db.tables():
                for c in cols:
                    if c in columns:
                        con.execute(f"UPDATE OR IGNORE {t} SET {c} = (SELECT was FROM moved WHERE new = {c}) WHERE {c} IN (SELECT new FROM moved)")
            word = {"players": "player% manager%", "teams": "team%", "stadiums": "stadium%", "competitions": "competition%"}[tables[0]].split()
            con.execute(f"UPDATE data_issues SET row_id = (SELECT was FROM moved WHERE new = row_id) WHERE ({' OR '.join('table_name LIKE ?' for _ in word)}) AND row_id IN (SELECT new FROM moved)", word)
        moved[tables[0]] = len(change)
    con.commit()
    con.execute("DETACH DATABASE old")
    return moved


def _value(text, kind):
    text = (text or "").strip()
    if text == "":
        return None
    if kind == "BOOLEAN":
        if text.lower() in ("true", "yes", "1"):
            return 1
        if text.lower() in ("false", "no", "0"):
            return 0
        raise ValueError(f"'{text}' is not TRUE or FALSE")
    if kind in ("BIGINT", "SMALLINT", "INTEGER"):
        return int(text)
    if kind == "REAL":
        return float(text)
    if kind == "DATE" and not re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        raise ValueError(f"'{text}' is not a date like 1987-06-24")
    return text


def season_leagues(path):
    """{(club, season): league, or None} for the lines that change the league of a club's season or delete the season."""
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        lines = [r for r in csv.DictReader(f) if (r.get("table_name") or "").strip() == "team_seasons" and (r.get("field") or "").strip() in ("league_id", "DELETE")]
    found = {}
    for r in lines:
        team, _, season = (r.get("row_key") or "").partition("/")
        league = (r.get("value") or "").strip() if r["field"].strip() == "league_id" else ""
        if team.strip().isdigit() and (not league or league.isdigit()):
            found[int(team), season.strip()] = int(league) if league else None
    return found


def corrections(con, path):
    """Apply every line of the file. Returns the lines that could not be applied, each with the reason."""
    if not path or not os.path.exists(path):
        return []
    types, keys, bad = db.types(), db.keys(), []
    with open(path, encoding="utf-8-sig", newline="") as f:
        lines = list(csv.DictReader(f))
    for n, r in enumerate(lines, 1):
        t, field = (r.get("table_name") or "").strip(), (r.get("field") or "").strip()
        try:
            if t not in types or t in ("corrections", "build_info", "data_issues", "sources"):
                raise ValueError(f"no table called '{t}'")
            parts = [p.strip() for p in (r.get("row_key") or "").split("/")]
            if len(parts) != len(keys[t]):
                raise ValueError(f"row_key should be {'/'.join(keys[t])}")
            key = [_value(p, types[t][k]) for p, k in zip(parts, keys[t])]
            where = " AND ".join(f"{k} = ?" for k in keys[t])
            there = con.execute(f"SELECT 1 FROM {t} WHERE {where}", key).fetchone()
            if not (r.get("reason") or "").strip():
                raise ValueError("a correction needs a reason or a source")
            if field == "DELETE":
                if not there:
                    raise ValueError("there is no such row")
                con.execute(f"DELETE FROM {t} WHERE {where}", key)
                if t == "player_teams":                # his spells, seasons, league rows and shirt numbers there go too
                    for x in ("player_spells", "player_seasons", "player_shirt_numbers"):
                        con.execute(f"DELETE FROM {x} WHERE player_id = ? AND team_id = ?", key)
            elif field == "ADD":
                if there:
                    raise ValueError("this row is already there; change its fields instead")
                new = dict(zip(keys[t], key))
                for pair in re.split(r"\s*;\s*", (r.get("value") or "").strip()):
                    if pair:
                        c, eq, v = pair.partition("=")
                        if c.strip() not in types[t]:
                            raise ValueError(f"no column called '{c.strip()}'")
                        new[c.strip()] = _value(v, types[t][c.strip()])
                for c, v in (("sources", "H"), ("n_sources", 1), ("confirmed", 1)):
                    if c in types[t]:
                        new.setdefault(c, v)
                con.execute(f"INSERT INTO {t} ({', '.join(new)}) VALUES ({', '.join('?' * len(new))})", list(new.values()))
            else:
                if field not in types[t] or field in keys[t]:
                    raise ValueError(f"no column called '{field}'")
                if not there:
                    raise ValueError("there is no such row")
                con.execute(f"UPDATE {t} SET {field} = ? WHERE {where}", [_value(r.get("value"), types[t][field]), *key])
                if "sources" in types[t]:
                    con.execute(f"UPDATE {t} SET sources = sources || 'H' WHERE {where} AND instr(sources, 'H') = 0", key)
                if t == "player_teams" and field in ("league_appearances", "league_goals"):       # caps are also shown on the player's own row
                    con.execute(f"UPDATE players SET {'caps' if field == 'league_appearances' else 'international_goals'} = ? WHERE player_id = ? AND national_team_id = ?", [_value(r.get("value"), "SMALLINT"), *key])
            con.execute("INSERT INTO corrections VALUES (?, ?, ?, ?, ?, ?, ?)", (n, t, r["row_key"].strip(), field, r.get("value"), r["reason"], _value(r.get("made_on"), "DATE") or "2026-12-31"))
        except Exception as e:
            bad.append(f"line {n + 1} ({t} {r.get('row_key')} {field}): {e}")
    con.commit()
    return bad
