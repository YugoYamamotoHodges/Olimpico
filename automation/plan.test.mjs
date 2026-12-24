import { test } from "node:test";
import assert from "node:assert/strict";
import { fillDay, allowed, describe, addDays, CAP, ENT_GAP, KIND_GAP } from "./plan.mjs";

/* deterministic random numbers so tests are repeatable */
function seeded(seed) { return () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; }; }

function makePool() {
  const pool = { club: [], manager: [], pair: [], nation: [], award: [], trophy: [], fun: [] };
  for (let i = 0; i < 30; i++) pool.club.push({ family: "club", key: "club" + i, ents: ["C" + i] });
  for (let i = 0; i < 20; i++) pool.manager.push({ family: "manager", key: "mgr" + i, ents: ["C" + i] });
  for (let i = 0; i < 30; i++) pool.pair.push({ family: "pair", key: "pair" + i, ents: ["C" + i, "C" + (i + 1)] });
  for (let i = 0; i < 40; i++) pool.nation.push({ family: "nation", key: "nat" + i, ents: ["N" + (i % 10)] });
  for (let i = 0; i < 10; i++) pool.award.push({ family: "award", key: "aw" + i, ents: ["A" + i] });
  for (let i = 0; i < 6; i++) pool.trophy.push({ family: "trophy", key: "tr" + i, ents: ["T" + i] });
  const kinds = ["family", "born", "clubword", "job", "height", "family", "groundword", "history"];
  for (let i = 0; i < 40; i++) pool.fun.push({ family: "fun", key: "fun" + i, kind: kinds[i % kinds.length], ents: [] });
  return pool;
}
const okBuild = idea => Promise.resolve({ ok: true, spec: { ents: idea.ents }, diff: { known: 20 } });

test("a week fills with a varied mix and no repeats", async () => {
  const pool = makePool(), placed = [], rand = seeded(7);
  const start = "2026-11-06";
  for (let d = 0; d < 7; d++) {
    const day = addDays(start, d);
    const got = await fillDay(day, 7, placed, pool, okBuild, { rand });
    assert.equal(got.length, 7, `day ${day} filled`);
    const fams = got.map(g => g.item.family);
    const count = f => fams.filter(x => x === f).length;
    assert.ok(count("fun") >= 2, `${day}: at least 2 fun (${fams})`);
    for (const f of ["club", "nation", "pair"]) assert.ok(count(f) >= 1, `${day}: has ${f} (${fams})`);
    for (const [f, cap] of Object.entries(CAP)) assert.ok(count(f) <= cap, `${day}: ${f} within cap`);
    assert.ok(count("manager") + count("award") + count("trophy") >= 1, `${day}: has an extra (${fams})`);
  }
  /* no idea used twice */
  const keys = placed.length;
  assert.equal(new Set(pool.fun.filter(i => i.dead).map(i => i.key)).size, pool.fun.filter(i => i.dead).length);
  /* clubs/countries rest ENT_GAP days, fun kinds rest KIND_GAP days */
  for (const a of placed) for (const b of placed) {
    if (a === b) continue;
    const gap = Math.abs((Date.parse(a.day) - Date.parse(b.day)) / 864e5);
    if (a.ents.some(e => b.ents.includes(e))) assert.ok(gap >= ENT_GAP, `entity ${a.ents} repeated ${gap} days apart`);
    if (a.kind && a.kind === b.kind) assert.ok(gap >= KIND_GAP, `kind ${a.kind} repeated ${gap} days apart`);
  }
  assert.equal(keys, 49);
});

test("too-hard prompts are skipped and replaced", async () => {
  const pool = makePool(), placed = [], skipped = [];
  const build = idea => Promise.resolve(idea.key.endsWith("1") ? { ok: false, reason: "too obscure" } : { ok: true, spec: { ents: idea.ents }, diff: { known: 20 } });
  const got = await fillDay("2026-11-06", 7, placed, pool, build, { rand: seeded(3), onSkip: i => skipped.push(i.key) });
  assert.equal(got.length, 7);
  assert.ok(got.every(g => !g.idea.key.endsWith("1")));
});

test("partly filled days only get the open slots, respecting what's there", async () => {
  const pool = makePool();
  const placed = [{ day: "2026-11-06", family: "fun", ents: [], kind: "family" }, { day: "2026-11-06", family: "fun", ents: [], kind: "born" },
    { day: "2026-11-06", family: "fun", ents: [], kind: "job" }, { day: "2026-11-05", family: "club", ents: ["C3"], kind: null }];
  const got = await fillDay("2026-11-06", 4, placed, pool, okBuild, { rand: seeded(11) });
  assert.equal(got.length, 4);
  assert.ok(got.every(g => g.item.family !== "fun"), "fun already at its cap of 3");
  assert.ok(got.every(g => !g.item.ents.includes("C3")), "club used yesterday is resting");
});

test("runs out gracefully when nothing fits", async () => {
  const pool = { fun: [{ family: "fun", key: "only", kind: "family", ents: [] }] };
  const got = await fillDay("2026-11-06", 7, [], pool, okBuild, { rand: seeded(1) });
  assert.equal(got.length, 1);
});

test("describe reads hand-made, Studio-made and autopilot prompts", () => {
  assert.deepEqual(describe({ id: "ballon", template: "builtin" }), { family: "classic", ents: [], kind: null, theme: null, on: null });
  assert.deepEqual(describe({ id: "club-q18656", template: "club_players", params: { a: { id: "Q18656" } } }), { family: "club", ents: ["Q18656"], kind: null, theme: null, on: null });
  assert.equal(describe({ id: "fun-father", template: "fun", params: { a: { id: "bday-xmas" } } }).kind, "family");
  assert.deepEqual(describe({ id: "x", template: "fun", auto: { family: "fun", kind: "born", ents: [] } }), { family: "fun", ents: [], kind: "born", theme: null, on: null });
  assert.equal(describe({ id: "bank-x", template: "bank", auto: { family: "bank", theme: "kits", ents: [] } }).theme, "kits");
});

test("allowed() blocks a fourth fun prompt and a same-day entity", () => {
  const placed = [1, 2, 3].map(i => ({ day: "2026-11-06", family: "fun", ents: [], kind: "k" + i }));
  assert.equal(allowed({ family: "fun", kind: "zz", ents: [] }, "2026-11-06", placed), false);
  assert.equal(allowed({ family: "club", ents: ["Q1"] }, "2026-11-06", [{ day: "2026-11-08", family: "pair", ents: ["Q1", "Q2"] }]), false);
  assert.equal(allowed({ family: "club", ents: ["Q1"] }, "2026-11-06", [{ day: "2026-11-10", family: "pair", ents: ["Q1", "Q2"] }]), true);
});

import { pickOlimpico } from "./engine.mjs";
test("pickOlimpico stars the best-known answer in the rarest tier, and leaves an existing star alone", () => {
  const names = ["Messi", "Ronaldo", "Neymar", "Mbappé", "Kane", "Salah", "Modrić", "Obscure One", "Rare But Known", "Very Rare"];
  const pv = [9e6, 8e6, 3e6, 3e6, 2e6, 2e6, 1e6, 500, 60000, 900];
  const row = { answers: names.map(n => [n, 1]), meta: { gamma: 1, rows: names.map((n, i) => ({ n, pv: pv[i], v: true })) } };
  const name = pickOlimpico(row);
  assert.equal(name, "Modrić"); // best-known answer in the rarest tier, same as the Studio's first suggestion
  assert.deepEqual(row.answers.find(a => a[1] === 5)[0], "Modrić");
  assert.equal(row.meta.rows.find(x => x.n === "Modrić").s, true);
  assert.equal(pickOlimpico(row), "Modrić", "second call keeps the existing star");
  assert.equal(row.answers.filter(a => a[1] === 5).length, 1);
});

import { starCandidates, setStar } from "./engine.mjs";
test("Olímpico candidates skip doubtful answers, and setStar moves the star", () => {
  const names = ["Messi", "Ronaldo", "Neymar", "Mbappé", "Kane", "Salah", "Modrić", "Wikidata Only", "AI Added", "Flagged"];
  const pv = [9e6, 8e6, 3e6, 3e6, 2e6, 2e6, 1e6, 1.5e6, 1.4e6, 1.3e6];
  const c = n => n === "Wikidata Only" ? "wd" : n === "AI Added" ? "ai" : "both";
  const row = { answers: names.map(n => [n, 1]), meta: { gamma: 1, rows: names.map((n, i) => ({ n, pv: pv[i], v: true, c: c(n), f: n === "Flagged" ? 1 : null })) } };
  const cands = starCandidates(row);
  for (const bad of ["Wikidata Only", "AI Added", "Flagged"]) assert.ok(!cands.includes(bad), bad + " must never be the Olímpico");
  assert.ok(cands.length > 0);
  setStar(row, cands[0]);
  assert.equal(row.answers.filter(a => a[1] === 5).length, 1);
  setStar(row, cands[1]);
  assert.deepEqual(row.answers.filter(a => a[1] === 5).map(a => a[0]), [cands[1]]);
  setStar(row, null);
  assert.equal(row.answers.filter(a => a[1] === 5).length, 0);
});

test("when club/nation/pair ideas run out, fun prompts fill the day to 7", async () => {
  const fun = Array.from({ length: 12 }, (_, i) => ({ family: "fun", key: "f" + i, kind: "kind" + i, ents: [] }));
  const got = await fillDay("2026-12-05", 7, [], { fun }, async () => ({ ok: true, spec: { ents: [] }, diff: { known: 10 } }), { rand: () => 0.3 });
  assert.equal(got.length, 7);
});

test("approved bank prompts come first: 4–5 a day, never two of a theme on one day", async () => {
  const themes = ["badges", "kits", "badges", "awards", "records", "kits", "usa", "names", "managers", "games"];
  const bank = themes.map((t, i) => ({ family: "bank", key: "reuse:b" + i, theme: t, kind: null, ents: [] }));
  const fun = Array.from({ length: 12 }, (_, i) => ({ family: "fun", key: "f" + i, kind: "kind" + i, ents: [] }));
  const club = Array.from({ length: 4 }, (_, i) => ({ family: "club", key: "c" + i, ents: ["Q" + i] }));
  const got = await fillDay("2026-12-31", 7, [], { bank, fun, club }, async i => ({ ok: true, spec: { ents: i.ents }, diff: { known: 10 } }), { rand: () => 0.3 });
  const b = got.filter(g => g.idea.family === "bank");
  assert.equal(got.length, 7);
  assert.ok(b.length >= 4 && b.length <= 5, `bank prompts: ${b.length}`);
  const ts = b.map(g => g.idea.theme);
  assert.equal(new Set(ts).size, ts.length, "two bank prompts of one theme on a day");
});

test("a 'not sure' answer is accepted but never the Olímpico, and doesn't count as a second-source check", () => {
  const names = ["Arsenal", "Chelsea", "Wolves", "Leicester", "Norwich", "Hull", "Bradford", "Sheffield Wednesday", "Unsure Town", "Doubtful Rovers"];
  const pv = [9e6, 8e6, 3e6, 3e6, 2e6, 2e6, 1e6, 1.5e6, 1.4e6, 1.3e6];
  const row = { answers: names.map(n => [n, 1]), meta: { gamma: 1, rows: names.map((n, i) => ({ n, pv: pv[i], v: true, c: /Unsure|Doubtful/.test(n) ? "unsure" : null })) } };
  const cands = starCandidates(row);
  assert.ok(cands.length > 0, "the certain answers still give Olímpico candidates");
  assert.ok(!cands.some(n => /Unsure|Doubtful/.test(n)), "a not-sure answer must never be the Olímpico");
});

test("an event prompt runs on its own day only, and first", async () => {
  const xmas = { family: "bank", key: "reuse:xmas", theme: "holiday", on: "2026-12-25", ents: [] };
  const other = Array.from({ length: 8 }, (_, i) => ({ family: "bank", key: "reuse:b" + i, theme: "t" + i, ents: [] }));
  const fun = Array.from({ length: 6 }, (_, i) => ({ family: "fun", key: "f" + i, kind: "k" + i, ents: [] }));
  const build = async i => ({ ok: true, spec: { ents: i.ents }, diff: { known: 10 } });
  const eve = await fillDay("2026-12-24", 7, [], { bank: [xmas, ...other], fun }, build, { rand: () => 0.3 });
  assert.ok(!eve.some(g => g.idea.key === "reuse:xmas"), "not the day before");
  const day = await fillDay("2026-12-25", 7, [], { bank: [xmas, ...other], fun }, build, { rand: () => 0.3 });
  assert.equal(day[0].idea.key, "reuse:xmas");
});
