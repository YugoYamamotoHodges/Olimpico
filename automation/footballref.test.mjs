import { test } from "node:test";
import assert from "node:assert/strict";
import { writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const YEAR = 2027;
/* [qid, name, sources, games, league goals, first, last, current, played, confirmed] as the database sends them */
const raw = { built: "2026-12-01", leagues: { GB1: { Q1: [50, 1995, 2001] } }, born: { Q1: 1975, Q2: 1980, Q3: 1999 }, positions: { Q1: "MF", Q2: "D", Q5: "F", Q6: "F" },
  managers: { Q9617: [["Q70", "Sure Boss", 1996, 2018, true], ["Q71", "Doubtful Boss", 1950, 1951, false]] },
  teams: { Q9617: [
    ["Q1", "Anna Quick", "WSCD", 120, 12, 1995, 2001, false, true, true],
    ["Q2", "Bo Bench", "WCD", 0, 0, 1999, 2000, false, false, true],
    ["Q3", "Cy Current", "WSC", null, null, 2026, null, true, false, true],
    ["Q4", "Di Maybe", "D", null, null, 2001, 2002, false, null, false],
    ["Q5", "El Lone", "D", 3, 0, 2003, 2004, false, true, false],
    ["Q6", "Fay Quill", "WSLD", 60, 20, 2004, null, true, true, true]],
  Q21: [["Q1", "Anna Quick", "WSCD", 20, 1, 1996, 2000, false, true, true], ["Q6", "Fay Quill", "WSD", 30, 9, 2012, null, true, true, true]] } };
const weekly = { built: "2026-12-28", teams: { Q9617: [
  ["Q2", "Bo Bench", "wd", null, null, null, 1999, 2000, 1], ["Q3", "Cy Current", "wd,tm", null, null, 2, 2026, null, 1], ["Q4", "Di Maybe", "wd", null, null, null, 2001, 2002, 0],
  ["Q8", "New Signing", "wd,tm", null, null, 1, 2026, null, 1], ["Q9", "Old Guess", "wd", null, null, null, 1988, 1990, 1]] },
  scored: { X: [] }, leagues: { GB1: { name: "Premier League", players: { Q1: [3, "2012", "2013"], Q8: [1, "2026", "2026"] } } }, born: { Q8: 2005 } };

const { merge, query, complete } = await import("./footballref.mjs");
const file = join(mkdtempSync(join(tmpdir(), "ref-")), "refdb.json");
const all = merge(weekly, raw, YEAR);
writeFileSync(file, JSON.stringify(all));
process.env.REFDB_FILE = file;
const { refdbTeam, playsAt, starCandidates } = await import("./engine.mjs");
const { recheck, fillEstimates } = await import("./recheck.mjs");
const state = q => all.teams.Q9617.find(r => r[0] === q)[8];

test("the football database replaces the weekly list and keeps its news", () => {
  assert.equal(state("Q1"), 1);
  assert.equal(state("Q2"), 0);          /* never played, whatever the weekly list says */
  assert.equal(state("Q3"), null);       /* may have played since the database was made */
  assert.equal(state("Q4"), 0);          /* nobody says he played, and the weekly list flags him */
  assert.equal(state("Q8"), 1);          /* signed since */
  assert.equal(state("Q9"), null);       /* unknown to the database: neither added nor removed */
  assert.deepEqual(all.teams.Q9617.find(r => r[0] === "Q6"), ["Q6", "Fay Quill", "W,S,L,D", 60, 20, null, 2004, YEAR, 1, 1]);
  assert.equal(all.teams.Q9617.find(r => r[0] === "Q5")[9], 0);
  assert.deepEqual(all.leagues.GB1.players, { Q1: [50, 1995, 2013], Q8: [1, "2026", "2026"] });
  assert.equal(all.leagues.GB1.name, "Premier League");
  assert.deepEqual(all.scored, { X: [] });
  const t = refdbTeam("Q9617");
  assert.deepEqual([...t.ready.keys()].sort(), ["Q1", "Q5", "Q6", "Q8"]);
  assert.deepEqual([...t.flagged].sort(), ["Q2", "Q4"]);
  assert.equal(playsAt("Q1", "Q280658"), true); assert.equal(playsAt("Q2", "Q280658"), false); assert.equal(playsAt("Q9", "Q280658"), null);
});

test("only ids get into the query, and an incomplete reply is refused", () => {
  assert.throws(() => query([{ id: "Q1); DROP" }]));
  assert.throws(() => query(undefined, undefined, ["GB1'"]));
  assert.equal(complete(raw), false);
  assert.equal(complete({ built: "2026-12-01", teams: { Q9617: Array.from({ length: 50 }, () => [0, 0, 0, 0, 0, 0, 0, 0, true]) } }, ["Q9617"]), true);
});

const stored = (names, extra = {}) => ({ id: "x", q: "?", hint: "", status: "draft", answers: names.map(([n, , t]) => [n, t || 1]), ...extra,
  meta: { rows: names.map(([n, q, t], i) => ({ n, q, pv: 1e5 / (i + 1), sl: 20, a: "", v: true, l: 10 / (i + 1), s: t === 5 })), plan: { day: "2027-01-09", slot: 1 }, starCheck: { name: (names.find(x => x[2] === 5) || [])[0], v: 2 }, auto: { family: "club" }, ...extra.meta } });
const asked = [];
const fake = { build: async cond => { const qs = cond.match(/Q\d+/g); asked.push(qs); return qs.map(q => ({ name: { Q1: "Anna Quick", Q5: "El Lone", Q6: "Fay Quill", Q8: "New Signing", Q70: "Sure Boss" }[q], qid: q, sl: 20, article: "", al: [], pv: null, v: true, apps: null, born: null })); }, views: async rows => { for (const r of rows) r.pv = 9e4; } };

test("a draft loses who never played and gains who is missing", async () => {
  const row = stored([["Anna Quick", "Q1"], ["Bo Bench", "Q2"], ["Di Maybe", "Q4", 5], ["Old Guess", "Q9"]], { template: "club_players", params: { a: { id: "Q9617" }, era: 1990 } });
  const r = await recheck(row, fake);
  assert.deepEqual(r, { used: true, added: ["El Lone", "Fay Quill", "New Signing"], removed: ["Bo Bench", "Di Maybe"] });
  assert.deepEqual(row.answers.map(a => a[0]), ["Anna Quick", "Old Guess", "El Lone", "Fay Quill", "New Signing"]);
  assert.equal(row.meta.plan.slot, 1);
  /* only players with sure records can be the Olímpico */
  assert.deepEqual(starCandidates(row).filter(n => !["Anna Quick", "Fay Quill"].includes(n)), []);
});

test("pairs, positions, letters, decades and managers each ask for their own players", async () => {
  const run = async (template, params, names) => { const row = stored(names, { template, params }); const r = await recheck(row, fake); return [r.added, r.removed]; };
  assert.deepEqual(await run("two_clubs", { a: { id: "Q9617" }, b: { id: "Q21" }, era: 2010 }, [["Anna Quick", "Q1"]]), [["Fay Quill"], ["Anna Quick"]]);
  assert.deepEqual(await run("nation_position", { a: { id: "Q21" }, pos: "Q193592" }, [["Old Guess", "Q9"]]), [["Anna Quick"], []]);
  assert.deepEqual(await run("fun", { fun: "letter-q9617-q", era: 1990 }, [["Old Guess", "Q9"]]), [["Anna Quick", "Fay Quill"], []]);
  assert.deepEqual(await run("fun", { fun: "joined-q9617-2000" }, [["Anna Quick", "Q1"], ["Old Guess", "Q9"]]), [["El Lone", "Fay Quill"], ["Anna Quick"]]);
  assert.deepEqual(await run("managers", { a: { id: "Q9617" } }, [["Old Guess", "Q9"], ["Doubtful Boss", "Q71"]]), [["Sure Boss"], []]);
});

test("reviewed prompts, bank prompts and unknown kinds are left alone", async () => {
  for (const extra of [{ template: "club_players", params: { a: { id: "Q9617" } }, meta: { auto: { reviewed: true } } }, { template: "bank", params: {}, meta: { auto: { family: "bank" } } },
    { template: "award", params: {} }, { template: "fun", params: { fun: "honours-lionel-messi" } }]) {
    const row = stored([["Bo Bench", "Q2"]], extra), was = JSON.stringify(row);
    assert.deepEqual(await recheck(row, fake), { used: false });
    assert.equal(JSON.stringify(row), was);
  }
});

test("a player who comes in later gets the estimate of players as famous as he is", () => {
  const rows = [1, 2, 3, 4, 5, 6].map(i => ({ pv: 10 ** i, sl: i * 10, l: i })); rows.push({ pv: 1e6, sl: 60, l: null, fresh: true }, { pv: 1e6, sl: 60, l: null });
  fillEstimates(rows);
  assert.equal(rows[6].l, 4); assert.equal(rows[7].l, null);
});
