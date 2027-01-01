"""Copies football.db into a Postgres database such as Supabase.

    python -m pip install "psycopg[binary]"
    set DATABASE_URL=postgresql://...        (Windows; on Mac and Linux: export DATABASE_URL=...)
    python load_postgres.py football.db

In Supabase the address is under Connect > Session pooler. Keep it secret: it opens the whole database.

A free Supabase project has room for the smaller edition only (--small). Give that project an organization of its own: the 500 MB of the free plan count for a whole
organization, and when they are passed Supabase can restrict every project in it. Add --drop-old from the second time on.

Everything goes into a schema of its own called "football". Visitors of the site can't reach it: Supabase's public API only serves the schema "public", and on top
of that every table here is locked for the public roles. The new edition is loaded next to the old one and takes its place in one go once every row has been
counted, so a failed load changes nothing. When space is short, --drop-old removes the old edition first.
"""
import argparse
import os
import re
import sys
import time

import db

# What --small leaves out. Every list of players, managers, teams and grounds stays complete; what goes is the detail behind it: each stay and each season on its own,
# assistants, and the log of disagreements. A table that is left out isn't there at all, so a question that needs it fails instead of getting half an answer. Of the rest only these
# rows stay: first teams, countries and universities ("who played college soccer" is a question about them), and the leagues of the first four levels.
DETAIL = ("player_spells", "player_seasons", "staff_spells", "data_issues")
SENIOR = "team_id IN (SELECT team_id FROM teams WHERE team_type IN ('club', 'national', 'college'))"
PART = {"player_teams": SENIOR, "player_shirt_numbers": SENIOR, "player_youth_spells": "is_college = 1", "player_leagues": "coalesce(level, 1) <= 4",
        "team_seasons": "NOT EXISTS (SELECT 1 FROM competition_levels v WHERE v.competition_id = team_seasons.league_id AND v.level > 4 AND team_seasons.start_year BETWEEN coalesce(v.first_season, 0) AND coalesce(v.last_season, 9999))"}
# Long tables whose key would take nearly as much room as the facts: in the small edition they get a short index instead (football.db has already made sure that each row occurs once).
SHORT = {"player_shirt_numbers": "player_id", "player_leagues": "player_id", "player_positions": "player_id", "player_nationalities": "player_id", "team_seasons": "team_id",
         "player_names": None}                              # has one already


def packed(s, small=False):
    """The same statement with index pages filled to the brim: nothing is added between two loads. In the small edition page titles, Transfermarkt numbers and the SHORT tables
    go without the index that keeps them unique (football.db has already made sure that each occurs once)."""
    if s.startswith("CREATE TABLE"):
        if small:
            if s.split()[2] in SHORT:
                s = re.sub(r",\s*PRIMARY KEY \([^()]*\)", "", s)
            s = re.sub(r"(?m)^(\s*(?:wikipedia_title|transfermarkt_id)\s+(?:TEXT|INTEGER)) UNIQUE\b", r"\1", s)
        return re.sub(r"\b((?:PRIMARY KEY|UNIQUE)(?: \([^()]*\))?)", r"\1 WITH (fillfactor = 100)", s)
    return s + " WITH (fillfactor = 100)" if s.startswith("CREATE INDEX") else s


def main():
    import psycopg
    from psycopg import sql
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--schema", default="football")
    ap.add_argument("--small", action="store_true", help="leave out " + ", ".join(DETAIL) + ", youth and second teams and leagues below the fourth level to save space")
    ap.add_argument("--drop-old", action="store_true", help="remove the old edition before loading the new one")
    a = ap.parse_args()
    if not os.environ.get("DATABASE_URL"):
        sys.exit("Set DATABASE_URL first (see the top of this file).")
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", a.schema) or a.schema in ("public", "auth", "storage"):
        sys.exit("Choose another schema name.")
    src, new = db.read_only(a.file), a.schema + "_new"
    skip = DETAIL if a.small else ()
    types, t0 = db.types(), time.time()
    statements = [s.strip() for s in re.sub(r"--[^\n]*", "", db.schema_text()).split(";") if s.strip()]
    if skip:
        statements = [s for s in statements if not re.search(rf"\b(?:{'|'.join(skip)})\b", s)]
    if a.small:
        statements += [f"CREATE INDEX ix_{t}_{c[:-3]} ON {t} ({c})" for t, c in SHORT.items() if c]
    statements = [packed(s, a.small) for s in statements]
    tables = [(t, cols) for t, cols in db.tables() if t not in skip]
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=False) as con:
        cur = con.cursor()
        cur.execute("SET statement_timeout = 0")
        if a.drop_old:
            cur.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(a.schema)))
            con.commit()
        cur.execute(sql.SQL("DROP SCHEMA IF EXISTS {0} CASCADE").format(sql.Identifier(new)))
        cur.execute(sql.SQL("CREATE SCHEMA {0}").format(sql.Identifier(new)))
        cur.execute(sql.SQL("SET search_path TO {0}").format(sql.Identifier(new)))
        for s in statements:
            if s.startswith("CREATE TABLE"):
                cur.execute(s)
        for t, cols in tables:
            truth = [types[t][c] == "BOOLEAN" for c in cols]
            key = ", ".join(f'"{r[1]}"' for r in sorted(src.execute(f"PRAGMA table_info({t})"), key=lambda r: r[5]) if r[5])           # in order of the key, so that its index stays small
            n = 0
            with cur.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(sql.Identifier(t), sql.SQL(", ").join(map(sql.Identifier, cols)))) as copy:
                for row in src.execute(f"SELECT {', '.join(cols)} FROM {t}" + (f" WHERE {PART[t]}" if a.small and t in PART else "") + (f" ORDER BY {key}" if key else "")):
                    copy.write_row([bool(v) if is_bool and v is not None else v for v, is_bool in zip(row, truth)])
                    n += 1
            got = cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t))).fetchone()[0]
            if got != n:
                raise RuntimeError(f"{t}: {n} rows sent, {got} arrived")
            print(f"{t:22} {n:>10,}", flush=True)
        for s in statements:
            if s.startswith("CREATE INDEX"):
                cur.execute(s)
            elif s.startswith("CREATE VIEW"):         # a view must not open a locked table to somebody who can't read it
                cur.execute(re.sub(r"^(CREATE VIEW \w+) AS", r"\1 WITH (security_invoker = true) AS", s))
        roles = {r for (r,) in cur.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")}
        for t, _ in tables:
            cur.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(sql.Identifier(t)))
        for r in ["PUBLIC", *sorted(roles)]:
            who = sql.SQL(r) if r == "PUBLIC" else sql.Identifier(r)
            cur.execute(sql.SQL("REVOKE ALL ON SCHEMA {} FROM {}").format(sql.Identifier(new), who))
            cur.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA {} FROM {}").format(sql.Identifier(new), who))
        cur.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(a.schema)))
        cur.execute(sql.SQL("ALTER SCHEMA {} RENAME TO {}").format(sql.Identifier(new), sql.Identifier(a.schema)))
        con.commit()
        size = cur.execute("SELECT sum(pg_total_relation_size(c.oid)) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = %s AND c.relkind = 'r'", (a.schema,)).fetchone()[0]
        size = float(size)
        for t, _ in tables:
            cur.execute(sql.SQL("ANALYZE {}.{}").format(sql.Identifier(a.schema), sql.Identifier(t)))
        con.commit()
    print(f"loaded into schema {a.schema} in {time.time() - t0:.0f}s, {size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
