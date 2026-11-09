/* dev test of the rework: full reference database build (dev code), then sample ideas through the real build step */
import { execSync } from "node:child_process";
import fs from "node:fs";
execSync("python3 -m pip install --quiet duckdb", { stdio: "inherit" });
if (!fs.existsSync("/tmp/devref/answers.json")) execSync("python3 refdb/build.py --out /tmp/devref > probes/out/refdb-log.txt 2>&1 || tail -30 probes/out/refdb-log.txt", { stdio: "inherit" });
process.env.REFDB_FILE = "/tmp/devref/answers.json";
const db = JSON.parse(fs.readFileSync(process.env.REFDB_FILE, "utf8"));
console.log("leagues:", Object.entries(db.leagues || {}).map(([k, v]) => `${k} ${Object.keys(v.players).length}`).join(", "), "· born:", Object.keys(db.born || {}).length);
const { allIdeas } = await import("../catalog.mjs");
const { buildIdea } = await import("../buildidea.mjs");
const { toDbRow, pickOlimpico } = await import("../engine.mjs");
const want = (process.env.ONLY || "club:Q9617,club:Q19593,pair:Q18656|Q50602,nat:Q142:Q336286,nat:Q30:Q193592,fun:father,fun:tall,fun:league-pl-laliga,fun:league-seriea-mls,fun:letter-q9617-z,fun:caps50-q21,fun:college-usmnt,award:Q1588911,trophy:Q483794,fun:awards,fun:debut-q21-1990").split(",");
for (const idea of allIdeas().filter(i => want.includes(i.key))) {
  try {
    const s = await idea.make();
    const r = await buildIdea(s, () => {});
    if (!r.ok) { console.log(`✗ ${idea.key}: ${r.reason}`); continue; }
    const row = toDbRow({ id: s.id, q: s.q, rows: r.answers, people: s.people !== false, template: s.tpl, params: s.params });
    const star = pickOlimpico(row);
    console.log(`✓ ${idea.key} "${s.q}" · ${r.answers.length} answers · known ${r.diff.known} · tiers ${[1, 2, 3, 4].map(k => row.answers.filter(a => a[1] === k).length).join("/")} · ★ ${star}`);
    console.log("    e.g. " + row.answers.filter(a => a[1] === 1).slice(0, 8).map(a => a[0]).join(", ") + " … " + row.answers.filter(a => a[1] >= 3).sort(() => .5 - Math.random()).slice(0, 6).map(a => a[0]).join(", "));
  } catch (e) { console.log(`✗ ${idea.key}: ERROR ${e.message}`); }
}
