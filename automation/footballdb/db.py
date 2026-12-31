"""The database file: turns schema.sql (Postgres) into SQLite, and holds the list of tables in loading order."""
import os
import pathlib
import re
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(HERE, "schema.sql")


def address(path):
    """A database file as SQLite wants it for reading only. Works for Windows paths too."""
    return pathlib.Path(path).resolve().as_uri() + "?mode=ro"


def read_only(path):
    return sqlite3.connect(address(path), uri=True)


def schema_text():
    with open(SCHEMA, encoding="utf8") as f:
        return f.read()


def sqlite_schema():
    """Same tables, SQLite types. STRICT makes SQLite refuse text in a number column, as Postgres would."""
    s = schema_text()
    s = re.sub(r"--[^\n]*", "", s)
    out = []
    for stmt in s.split(";"):
        stmt = stmt.strip()
        if not stmt:
            continue
        if stmt.startswith("CREATE TABLE"):
            lines = []
            for ln in stmt.split("\n"):
                m = re.match(r"(\s+)([a-z_]+)(\s+)(BIGINT|SMALLINT|INTEGER|BOOLEAN|DATE|REAL|TEXT)\b(.*)$", ln)
                if m:
                    ind, name, gap, typ, rest = m.groups()
                    comma = "," if rest.rstrip().endswith(",") else ""
                    rest = rest.rstrip().rstrip(",")
                    if typ == "BOOLEAN":
                        rest = rest.replace("DEFAULT FALSE", "DEFAULT 0").replace("DEFAULT TRUE", "DEFAULT 1") + f" CHECK ({name} IN (0, 1))"
                    if typ == "DATE":
                        rest += f" CHECK ({name} IS NULL OR {name} GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')"
                    ln = f"{ind}{name}{gap}{ {'BIGINT': 'INTEGER', 'SMALLINT': 'INTEGER', 'BOOLEAN': 'INTEGER', 'DATE': 'TEXT'}.get(typ, typ) }{rest}{comma}"
                lines.append(ln)
            stmt = "\n".join(lines) + " STRICT"
            if "PRIMARY KEY (" in stmt:               # two-part keys: store the rows in key order, no hidden row number
                stmt += ", WITHOUT ROWID"
        out.append(stmt.replace("string_agg(", "group_concat("))
    return out


def tables():
    """[(table, [columns])] in an order that respects every link."""
    found = []
    s = re.sub(r"--[^\n]*", "", schema_text())
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", s, re.S):
        cols = re.findall(r"^\s{2}([a-z_]+)\s+(?:BIGINT|SMALLINT|INTEGER|BOOLEAN|DATE|REAL|TEXT)\b", m.group(2), re.M)
        found.append((m.group(1), cols))
    return found


def types():
    """{table: {column: Postgres type}}"""
    out = {}
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", re.sub(r"--[^\n]*", "", schema_text()), re.S):
        out[m.group(1)] = dict(re.findall(r"^\s{2}([a-z_]+)\s+(BIGINT|SMALLINT|INTEGER|BOOLEAN|DATE|REAL|TEXT)\b", m.group(2), re.M))
    return out


def keys():
    """{table: [the columns of its primary key]}"""
    out = {}
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", re.sub(r"--[^\n]*", "", schema_text()), re.S):
        many = re.search(r"^\s*PRIMARY KEY \(([^)]*)\)", m.group(2), re.M)
        out[m.group(1)] = [c.strip() for c in many.group(1).split(",")] if many else [re.search(r"^\s*([a-z_]+)\s.*PRIMARY KEY", m.group(2), re.M).group(1)]
    return out


def create(path):
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(pathlib.Path(path).resolve().as_uri(), uri=True)
    con.executescript("PRAGMA page_size=8192; PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA foreign_keys=OFF;")
    for stmt in sqlite_schema():
        if not stmt.startswith("CREATE INDEX"):       # indexes go on after loading: much faster
            con.execute(stmt)
    return con


def finish(con):
    """Indexes, then a check of every link between tables. Returns the broken links: there must be none."""
    for stmt in sqlite_schema():
        if stmt.startswith("CREATE INDEX"):
            con.execute(stmt)
    con.commit()
    bad = con.execute("PRAGMA foreign_key_check").fetchall()
    con.execute("ANALYZE")
    con.commit()
    return bad
